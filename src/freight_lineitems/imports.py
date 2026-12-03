"""Task 42: step 0 of the pipeline, importing an OTM AutoPay dispute export. Code only; the model never sees the file.

What happens to a file, in order:
1. `check_file`: the file-level check. Any problem refuses the whole file and names the column and the Excel row:
   not an .xlsx workbook, a required column missing, an amount that is not a number, a date that is not a date, a
   row with no shipment. Cells are read as the text they store (xlsx_text.py): IDs as text, amounts as Decimals,
   never through a float. Column names come from config/import.yaml (a renamed column is a change of that file).
2. The confirmation summary (`Precheck.summary`): rows, claims after merging order copies, shipments, the model that
   will read the text, and the estimated time. A file whose SHA-256 is already in the registry is not imported again:
   the summary names the batch it is in and when it was imported.
3. `Imports.start`: the file is kept byte for byte (its hash is checked again after the move and after the run) as
   the batch's source, and the batch is read in a background thread through `pipeline.run_batch`, the production
   runner, with a checkpoint (one row per explanation, primary key = record id, so an explanation can never have two
   results) and a progress counter. Record ids follow the existing rule `<prefix>#r<row>` with the batch id as the
   prefix (records._from_frame).
4. After an interruption, `Imports.resume` runs the same batch again: explanations already in the checkpoint are not
   read again. The model calls of an interrupted part are booked in the budget ledger from the usage stored with each
   saved explanation (calls in flight at the interruption are not stored and cannot be booked).
5. `summary_of_run`: processed, passed, flagged, and no reading (processing failed, sent to Review), from the run
   database the review page opens.

Every export is processed as a complete batch on its own: nothing is compared with earlier imports (task 36, U47).
Everything lives under the git-ignored workspace (config/import.yaml `workspace`). The API key is never read here
beyond whether it is set; it is never shown, logged or written.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import statistics
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
import yaml

from freight_lineitems.config import CONFIG_DIR, ROOT
from freight_lineitems import xlsx_text

CFG = yaml.safe_load((CONFIG_DIR / "import.yaml").read_text())
WORKSPACE = ROOT / CFG["workspace"]
SCOPE_SENTENCE = "This export is processed as one complete batch on its own."


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def batch_id_of(file_sha: str) -> str:
    """The batch id (and record-id prefix) of a file: from its content hash, so one file has one batch."""
    return "imp-" + file_sha[:10]


# ------------------------------------------------------------------------------------------------ 1. the file check
@dataclass
class Problem:
    """One reason the file is refused. `row` is the Excel row number (header = row 1)."""
    message: str
    column: str | None = None
    row: int | None = None
    value: str | None = None

    def as_dict(self) -> dict:
        return {"message": self.message, "column": self.column, "row": self.row, "value": self.value}


@dataclass
class Precheck:
    ok: bool
    file_name: str
    file_sha256: str
    file_bytes: int
    problems: list[Problem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    frame: pd.DataFrame | None = None
    records: list = field(default_factory=list)
    summary: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "file_name": self.file_name, "file_sha256": self.file_sha256,
                "file_bytes": self.file_bytes, "problems": [p.as_dict() for p in self.problems], "notes": self.notes,
                "summary": self.summary}


def columns_config() -> dict[str, dict]:
    return CFG["columns"]


def required_columns() -> list[str]:
    """The columns a run reads (config/import.yaml `required: true`), under the export's header names."""
    return [c["header"] for c in columns_config().values() if c.get("required")]


def _clip(v: str | None, n: int = 60) -> str | None:
    return None if v is None else (v if len(v) <= n else v[: n - 1] + "…")


def _cell_text(cell: xlsx_text.Cell, kind: str, is_date_cell: bool, epoch_1904: bool) -> str | None:
    """A cell as the text the loader reads (records._from_frame): the same text pandas gives for the 2022 export
    (numbers without a trailing '.0', dates as 'YYYY-MM-DD HH:MM:SS'), taken from the stored digits."""
    if cell.type == "empty" or cell.value is None or cell.value == "":
        return None
    if cell.type == "n":
        if kind == "date" or is_date_cell:
            return xlsx_text.serial_to_datetime(cell.value, epoch_1904).strftime("%Y-%m-%d %H:%M:%S")
        return xlsx_text.number_text(cell.value)
    if cell.type == "b":
        return "True" if cell.value == "1" else "False"
    return cell.value


def _amount_ok(text: str) -> bool:
    try:
        d = Decimal(text.strip())
    except InvalidOperation:
        return False
    return d.is_finite()


def _date_text(text: str) -> str | None:
    """A date cell's text in the loader's form, or None when it is no date of `date_formats`."""
    for fmt in CFG["date_formats"]:
        try:
            return datetime.strptime(text.strip(), fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None


def check_file(path: Path | str, file_name: str, prefix: str | None = None) -> Precheck:
    """The file-level check of an export at `path` (`file_name`: the name the user gave it). Never modifies the file.
    Any problem refuses the whole file (`ok` False, `problems` names column and row). When the file passes, `frame`
    holds the cells as text under the pipeline's column names, `records` the InputRecords (record ids
    `<prefix>#r<row>`, prefix = the batch id by default) and `summary` the counts of the confirmation screen."""
    from freight_lineitems.records import group_explanations, load_frame

    path = Path(path)
    size = path.stat().st_size
    sha = sha256_file(path)
    pc = Precheck(ok=False, file_name=file_name, file_sha256=sha, file_bytes=size)
    fcfg, limit = CFG["file"], CFG["max_problems_listed"]

    def refuse(msg, **kw):
        pc.problems.append(Problem(msg, **kw))
        return pc

    ext = Path(file_name).suffix.lower()
    with open(path, "rb") as f:
        kind = xlsx_text.sniff(f.read(4096))
    if size == 0:
        return refuse("The file is empty.")
    if size > fcfg["max_bytes"]:
        return refuse(f"The file is larger than {fcfg['max_bytes'] // 1_000_000} MB.")
    if kind == "ole":
        return refuse("The file is an Excel 97-2003 workbook (.xls) or a password-protected workbook. Save it as an "
                      "Excel workbook (.xlsx) without a password and import it again.")
    if kind == "text":
        return refuse("The file is a text file (for example CSV), not an Excel workbook. Import the .xlsx export.")
    if kind != "zip" or ext not in fcfg["extensions"]:
        return refuse(f"The file must be an Excel workbook (.xlsx); this one is {ext or 'a file with no extension'}.")
    try:
        sheet = xlsx_text.read_sheet(path, 0)
    except xlsx_text.NotAWorkbook as e:
        return refuse(f"The file cannot be read as an Excel workbook: {e}.")
    if len(sheet.sheet_names) > 1:
        pc.notes.append(f"Data read from the first sheet, '{sheet.name}'. Other sheets are ignored: "
                        + ", ".join(f"'{n}'" for n in sheet.sheet_names[1:]) + ".")

    hdr_row = fcfg["header_row"] - 1
    if len(sheet.rows) <= hdr_row:
        return refuse("The first sheet is empty: no column names in row 1.")
    headers = [(c.value or "").strip() if c.type != "n" else xlsx_text.number_text(c.value) for c in sheet.rows[hdr_row]]
    by_header = {c["header"]: (name, c) for name, c in columns_config().items()}
    seen: dict[str, int] = {}
    for j, hname in enumerate(headers):
        if not hname:
            continue
        if hname in seen:
            pc.problems.append(Problem(f"The column name '{hname}' appears twice (columns {seen[hname] + 1} and {j + 1}).",
                                       column=hname, row=fcfg["header_row"]))
        seen.setdefault(hname, j)
    missing = [h for h in required_columns() if h not in seen]
    for hname in missing:
        pc.problems.append(Problem(f"Required column '{hname}' is missing from row {fcfg['header_row']}.", column=hname))
    if pc.problems:
        return pc
    data = [r for r in sheet.rows[hdr_row + 1:] if any(c.type != "empty" and c.value not in (None, "") for c in r)]
    if not data:
        return refuse("The sheet has column names but no data rows.")
    # every kept column: the pipeline's name for a known header, the header itself for any other column
    cols = [(j, hname, by_header.get(hname)) for j, hname in enumerate(headers) if hname]
    table: list[dict] = []
    excel_rows: list[int] = []
    for i, row in enumerate(sheet.rows[hdr_row + 1:], start=hdr_row + 1):
        if not any(c.type != "empty" and c.value not in (None, "") for c in row):
            continue                                       # a blank row inside the sheet is not data
        out = {}
        for j, hname, known in cols:
            cell = row[j] if j < len(row) else xlsx_text.Cell(None, "empty")
            kindc = known[1]["kind"] if known else "text"
            name = known[0] if known else hname
            if cell.type == "e":
                pc.problems.append(Problem(f"Cell holds the Excel error {cell.value}.", column=hname, row=i + 1,
                                           value=cell.value))
                out[name] = None
                continue
            text = _cell_text(cell, kindc, (i, j) in sheet.date_cells, sheet.epoch_1904)
            if text is not None and kindc == "amount" and not _amount_ok(text):
                what = " (an optional column, used only for evaluation; correct the value or remove the column)" \
                    if known and known[1].get("baseline") else ""
                pc.problems.append(Problem(f"'{_clip(text)}' is not an amount{what}.", column=hname, row=i + 1,
                                           value=_clip(text)))
            if text is not None and kindc == "date" and cell.type != "n":
                dt = _date_text(text)
                if dt is None:
                    pc.problems.append(Problem(f"'{_clip(text)}' is not a date.", column=hname, row=i + 1,
                                               value=_clip(text)))
                text = dt
            if text is not None and kindc == "date" and cell.type == "n" and (i, j) not in sheet.date_cells:
                pc.problems.append(Problem(f"'{_clip(cell.value)}' is a number, not a date.", column=hname, row=i + 1,
                                           value=_clip(cell.value)))
            out[name] = text
        if not out.get("SHIPMENT_GID"):
            pc.problems.append(Problem("The row has no shipment (SHIPMENT_GID is empty).",
                                       column=columns_config()["SHIPMENT_GID"]["header"], row=i + 1))
        table.append(out)
        excel_rows.append(i + 1)
        if len(pc.problems) >= limit:
            break
    if pc.problems:
        if len(pc.problems) >= limit:
            pc.notes.append(f"Only the first {limit} problems are listed.")
        return pc
    names = [known[0] if known else hname for _, hname, known in cols]
    df = pd.DataFrame(table, columns=names)
    df = df.astype(object).where(df.notna(), None)
    prefix = prefix or batch_id_of(sha)
    recs = load_frame(df, prefix)
    groups = group_explanations(recs)
    optional_missing = [c["header"] for c in columns_config().values()
                        if not c.get("required") and not c.get("baseline") and c["header"] not in seen
                        and c["header"] in ("SAP BOL", "Invoice/Bill ID", "Source City", "Destination City")]
    if optional_missing:
        pc.notes.append("Not in the file (the review page shows these as empty): " + ", ".join(optional_missing) + ".")
    baseline = [c["header"] for c in columns_config().values() if c.get("baseline") and c["header"] in seen]
    if baseline:
        pc.notes.append("Kept as read, for evaluation only, never used by the run: " + ", ".join(baseline) + ".")
    unknown = [h for h in seen if h not in by_header]
    if unknown:
        pc.notes.append("Columns this version does not read, kept as read with each row: " + ", ".join(unknown) + ".")
    dates = sorted(r.event_date for r in recs if r.event_date)
    pc.ok, pc.frame, pc.records = True, df, recs
    pc.summary = {"n_rows": len(recs), "n_claims": len(groups), "n_order_copies": len(recs) - len(groups),
                  "n_shipments": len({r.shipment_key for r in recs}), "n_carriers": len({r.carrier for r in recs}),
                  "sheet": sheet.name, "first_event": dates[0].strftime("%Y-%m-%d") if dates else None,
                  "last_event": dates[-1].strftime("%Y-%m-%d") if dates else None,
                  "rows_sha256": rows_sha(df), "excel_rows": [excel_rows[0], excel_rows[-1]]}
    return pc


def rows_sha(df: pd.DataFrame) -> str:
    """A hash of the cells as read (column names and values), to notice the same rows saved in a new file."""
    return hashlib.sha256(json.dumps([list(df.columns)] + df.values.tolist(), default=str).encode()).hexdigest()


# --------------------------------------------------------------------------------------- model and estimate
def model_description() -> dict:
    """What will read the text, for the confirmation screen, without building a client or calling anything: the
    backend and model from the environment and config/model.yaml, and whether a key is set (never the key)."""
    from freight_lineitems import llm_client, screen, skilltext
    from freight_lineitems.config import examples_file

    be = llm_client.backend()
    kw = llm_client.request_kwargs()
    s = llm_client.model_settings()
    out = {"backend": be, "model": kw["model"], "effort": s.get("effort"), "layout": skilltext.layout(),
           "screening": screen.enabled(), "examples": examples_file()[1], "ready": True, "problem": None}
    if be == "anthropic":
        if os.environ.get("ANTHROPIC_API_KEY"):
            out["key"] = "set in the environment"
        elif "ANTHROPIC_API_KEY" in llm_client.dotenv_names():
            out["key"] = "set in .env"
        else:
            out |= {"key": "not set", "ready": False,
                    "problem": "No API key is set. Put ANTHROPIC_API_KEY in a file named .env in the repository root "
                               "(see README, Configure the model) and restart."}
        out["label"] = f"{kw['model']} (Anthropic API)"
    elif be == "gemini":
        has_key = bool(os.environ.get("GEMINI_API_KEY"))
        out |= {"label": f"{kw['model']} (Gemini Developer API)", "effort": None,
                "key": "set in the environment" if has_key else "not set", "ready": has_key,
                "problem": None if has_key else "Set GEMINI_API_KEY in the service environment and restart."}
    elif be == "ollama":
        from urllib.parse import urlparse
        from freight_lineitems import local_backend
        url = os.environ.get("FL_LOCAL_URL", local_backend.DEFAULT_URL)
        try:
            local_backend.check_url(url)
        except SystemExit as e:
            out |= {"ready": False, "problem": str(e)}
        out["label"] = f"{kw['model']} (local model on {urlparse(url).hostname}, the GPU machine)"
        out["key"] = "not needed"
    else:
        out |= {"ready": False, "problem": f"Unknown FL_LLM_BACKEND {be!r}; use anthropic, gemini, or ollama.", "label": be,
                "key": "unknown"}
    return out


def estimate(n_claims: int, model: str) -> dict:
    """Estimated wall time and cost for `n_claims` claims with `model`: the median seconds and cost per claim of the
    budget ledger's earlier runs of that model (runs of at least `min_claims_for_history` claims), else the values in
    config/import.yaml. The cost is an API list-price proxy, not an invoice."""
    from freight_lineitems import budget

    e = CFG["estimate"]
    secs, usd = [], []
    for x in budget.read_ledger():
        models = {u["model"] for u in x.get("usage") or []}
        n = x.get("n_records") or 0
        if models != {model} or n < e["min_claims_for_history"] or not x.get("started_at") or not x.get("finished_at"):
            continue
        dt = (datetime.fromisoformat(x["finished_at"]) - datetime.fromisoformat(x["started_at"])).total_seconds()
        secs.append(dt / n)
        usd.append(x["cost_usd"] / n)
    basis = f"median of {len(secs)} earlier runs of this model" if secs else "default in config/import.yaml"
    sp = statistics.median(secs) if secs else e["seconds_per_claim"]
    up = statistics.median(usd) if usd else (0.0 if model.startswith(budget.LOCAL_PREFIX) else e["usd_per_claim"])
    minutes = max(1, round(sp * n_claims / 60))
    return {"seconds_per_claim": round(sp, 2), "usd_per_claim": round(up, 5), "minutes": minutes,
            "usd": round(up * n_claims, 2), "basis": basis}


# ------------------------------------------------------------------------------------------- 3. registry and runs
SCHEMA = """
CREATE TABLE IF NOT EXISTS batch (
  batch_id TEXT PRIMARY KEY, file_sha256 TEXT NOT NULL UNIQUE, file_name TEXT NOT NULL, file_bytes INTEGER NOT NULL,
  rows_sha256 TEXT, imported_at TEXT NOT NULL, n_rows INTEGER, n_claims INTEGER, n_shipments INTEGER, model TEXT,
  run_id TEXT NOT NULL, state TEXT NOT NULL, n_done INTEGER NOT NULL DEFAULT 0, error TEXT, finished_at TEXT,
  summary TEXT, archived INTEGER NOT NULL DEFAULT 0);
"""
CHECKPOINT_SCHEMA = """
CREATE TABLE IF NOT EXISTS explanation (record_id TEXT PRIMARY KEY, segment INTEGER NOT NULL, saved_at TEXT NOT NULL,
  result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS segment (segment INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT,
  booked INTEGER NOT NULL DEFAULT 0, outcome TEXT);
"""
STATES = ("RUNNING", "DONE", "FAILED", "INTERRUPTED")


class Checkpoint:
    """The explanations of one batch already read (task 42). One row per record id (primary key): saving a second
    result for the same explanation is an error, never a second version. Thread-safe (the runner saves from its
    worker threads). Each call of the runner is a segment, so the usage of an interrupted segment can be booked."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.con.executescript(CHECKPOINT_SCHEMA)
        self.segment: int | None = None

    def begin_segment(self) -> int:
        with self.lock:
            n = (self.con.execute("SELECT COALESCE(MAX(segment), 0) FROM segment").fetchone()[0]) + 1
            self.con.execute("INSERT INTO segment (segment, started_at) VALUES (?, ?)", (n, _now()))
            self.segment = n
            return n

    def end_segment(self, outcome: str, booked: bool) -> None:
        with self.lock:
            self.con.execute("UPDATE segment SET ended_at = ?, outcome = ?, booked = ? WHERE segment = ?",
                             (_now(), outcome, int(booked), self.segment))

    def done(self) -> dict[str, dict]:
        with self.lock:
            return {rid: json.loads(res) for rid, res in self.con.execute("SELECT record_id, result FROM explanation")}

    def count(self) -> int:
        with self.lock:
            return self.con.execute("SELECT COUNT(*) FROM explanation").fetchone()[0]

    def save(self, result: dict) -> None:
        blob = json.dumps(result, default=str, ensure_ascii=False)
        with self.lock:
            self.con.execute("INSERT INTO explanation VALUES (?, ?, ?, ?)",
                             (result["record_id"], self.segment or 0, _now(), blob))

    def unbooked(self) -> list[tuple[int, list[dict]]]:
        """Segments that ended without a ledger entry (interrupted), with the results they saved."""
        with self.lock:
            segs = [s for (s,) in self.con.execute("SELECT segment FROM segment WHERE booked = 0 AND segment != ?",
                                                   (self.segment or -1,))]
            return [(s, [json.loads(r) for (r,) in self.con.execute(
                "SELECT result FROM explanation WHERE segment = ?", (s,))]) for s in segs]

    def mark_booked(self, seg: int, outcome: str) -> None:
        with self.lock:
            self.con.execute("UPDATE segment SET booked = 1, outcome = COALESCE(outcome, ?) WHERE segment = ?",
                             (outcome, seg))

    def close(self) -> None:
        self.con.close()


def usage_of(results: list[dict], model: str):
    """The token usage stored with saved explanations (every reading and screening call keeps its `usage`), as
    budget.Usage per model. A screening call stores no model name; it ran on the batch's model (`model`)."""
    from types import SimpleNamespace
    from freight_lineitems import budget

    book = budget.UsageBook()

    def add(model, u):
        cc = u.get("cache_creation") or {}
        book.add(model, SimpleNamespace(
            input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
            cache_read_input_tokens=u.get("cache_read_input_tokens"),
            cache_creation_input_tokens=u.get("cache_creation_input_tokens"),
            cache_creation=SimpleNamespace(**cc) if cc else None))
    for r in results:
        p = r.get("process") or {}
        for c in (p.get("transcript") or {}).get("calls") or []:
            if c.get("usage"):
                add(c["model"], c["usage"])
        sc = p.get("screening") or {}
        for u in sc.get("usage") or []:
            add(model, u)
    return book


class WorkspaceBusy(RuntimeError):
    """Another running app holds the import workspace."""


class Imports:
    """The import workspace: the batch registry, the batch folders and the background runner. One per server."""

    def __init__(self, root: Path = WORKSPACE, lock: bool = False):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock_file = None
        if lock:      # the app holds the workspace: a second app on it would take a running batch for interrupted
            import fcntl
            self._lock_file = open(self.root / "app.lock", "w")
            try:
                fcntl.flock(self._lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                self._lock_file.close()
                raise WorkspaceBusy(f"another app is already using the import workspace {self.root}; use that one "
                                    "(or stop it first)") from None
        (self.root / "_staging").mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(self.root / "batches.sqlite", check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        columns = {column["name"] for column in self.con.execute("PRAGMA table_info(batch)")}
        if "archived" not in columns:
            self.con.execute("ALTER TABLE batch ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
        self.threads: dict[str, threading.Thread] = {}
        self.progress: dict[str, tuple[int, int]] = {}
        self.started: dict[str, float] = {}
        # a batch left RUNNING by a process that ended is interrupted
        with self.lock:
            self.con.execute("UPDATE batch SET state = 'INTERRUPTED' WHERE state = 'RUNNING'")

    # ------------------------------------------------------------------ registry
    def folder(self, batch_id: str) -> Path:
        return self.root / batch_id

    def batches(self) -> list[dict]:
        with self.lock:
            rows = [dict(r) for r in self.con.execute("SELECT * FROM batch ORDER BY imported_at, batch_id")]
        for r in rows:
            r["summary"] = json.loads(r["summary"]) if r["summary"] else None
            if r["batch_id"] in self.progress and r["state"] == "RUNNING":
                r["n_done"] = self.progress[r["batch_id"]][0]
        return rows

    def get(self, batch_id: str) -> dict:
        b = next((x for x in self.batches() if x["batch_id"] == batch_id), None)
        if b is None:
            raise LookupError(f"no batch {batch_id}")
        return b

    def set_archived(self, batch_id: str, archived: bool) -> None:
        with self.lock:
            batch = self.con.execute(
                "SELECT state FROM batch WHERE batch_id = ?", (batch_id,)
            ).fetchone()
            if batch is None:
                raise LookupError(f"no batch {batch_id}")
            if archived and batch["state"] == "RUNNING":
                raise ValueError("Wait for processing to finish before archiving this batch.")
            self.con.execute("UPDATE batch SET archived = ? WHERE batch_id = ?", (archived, batch_id))

    def by_sha(self, sha: str) -> dict | None:
        return next((x for x in self.batches() if x["file_sha256"] == sha), None)

    def by_rows(self, rows_sha: str) -> dict | None:
        return next((x for x in self.batches() if x["rows_sha256"] == rows_sha), None)

    def _set(self, batch_id: str, **kw) -> None:
        cols = ", ".join(f"{k} = ?" for k in kw)
        with self.lock:
            self.con.execute(f"UPDATE batch SET {cols} WHERE batch_id = ?", (*kw.values(), batch_id))

    # ------------------------------------------------------------------ upload and check
    def stage(self, data: bytes) -> Path:
        """Keep uploaded bytes in the staging folder under their hash (unchanged); old staged files are removed."""
        cutoff = time.time() - 86400
        for p in (self.root / "_staging").iterdir():
            if p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)
        sha = hashlib.sha256(data).hexdigest()
        p = self.root / "_staging" / sha
        if not p.exists():
            tmp = p.with_suffix(".part")
            tmp.write_bytes(data)
            os.replace(tmp, p)
        return p

    def check(self, staged: Path, file_name: str) -> dict:
        """The answer to an upload: the duplicate batch, the problems, or the confirmation summary."""
        sha = staged.name
        dup = self.by_sha(sha)
        if dup is not None:
            staged.unlink(missing_ok=True)
            return {"duplicate": dup, "file_name": file_name, "file_sha256": sha}
        pc = check_file(staged, file_name)
        out = pc.as_dict() | {"upload_id": sha}
        if not pc.ok:
            staged.unlink(missing_ok=True)
            return out
        m = model_description()
        out |= {"model": m, "estimate": estimate(pc.summary["n_claims"], m["model"]), "scope": scope_text(),
                "same_rows": self.by_rows(pc.summary["rows_sha256"])}
        (staged.parent / (sha + ".json")).write_text(json.dumps({"file_name": file_name}))
        return out

    # ------------------------------------------------------------------ start, resume, run
    def start(self, upload_id: str) -> dict:
        """Create the batch of a checked upload and start reading it in the background. A file already imported is
        not imported again: the answer names its batch."""
        if not (len(upload_id) == 64 and all(c in "0123456789abcdef" for c in upload_id)):
            raise ValueError("unknown upload")
        staged = self.root / "_staging" / upload_id
        meta = self.root / "_staging" / (upload_id + ".json")
        dup = self.by_sha(upload_id)
        if dup is not None:
            return {"duplicate": dup}
        if not staged.exists() or not meta.exists():
            raise LookupError("this upload is no longer staged; choose the file again")
        file_name = json.loads(meta.read_text())["file_name"]
        pc = check_file(staged, file_name)                 # checked again: the file the batch is built from
        if not pc.ok:
            raise ValueError("the file no longer passes the check: " + pc.problems[0].message)
        m = model_description()
        if not m["ready"]:
            raise ValueError(m["problem"])
        bid = batch_id_of(upload_id)
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-import-" + upload_id[:10]
        try:
            with self.lock:
                self.con.execute("INSERT INTO batch (batch_id, file_sha256, file_name, file_bytes, rows_sha256, imported_at,"
                                 " n_rows, n_claims, n_shipments, model, run_id, state) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                 (bid, upload_id, file_name, pc.file_bytes, pc.summary["rows_sha256"], _now(),
                                  pc.summary["n_rows"], pc.summary["n_claims"], pc.summary["n_shipments"], m["model"],
                                  run_id, "RUNNING"))
        except sqlite3.IntegrityError:
            return {"duplicate": self.by_sha(upload_id)}
        folder = self.folder(bid)
        folder.mkdir(parents=True, exist_ok=True)
        src = folder / ("source" + Path(file_name).suffix.lower())
        os.replace(staged, src)
        meta.unlink(missing_ok=True)
        os.chmod(src, 0o444)
        if sha256_file(src) != upload_id:
            self._set(bid, state="FAILED", error="the stored file does not match its hash")
            raise RuntimeError("the stored file does not match its hash")
        (folder / "precheck.json").write_text(json.dumps(pc.as_dict() | {"model": m}, indent=1, default=str))
        self._launch(bid)
        return {"batch": self.get(bid)}

    def source(self, batch_id: str) -> Path:
        return next(self.folder(batch_id).glob("source.*"))

    def resume(self, batch_id: str) -> dict:
        b = self.get(batch_id)
        if b["archived"]:
            raise ValueError("Restore this batch before resuming it.")
        if b["state"] not in ("INTERRUPTED", "FAILED"):
            raise ValueError(f"batch {batch_id} is {b['state'].lower()}; only an interrupted or failed batch is resumed")
        m = model_description()
        if not m["ready"]:
            raise ValueError(m["problem"])
        self._set(batch_id, state="RUNNING", error=None)
        self._launch(batch_id)
        return {"batch": self.get(batch_id)}

    def _launch(self, batch_id: str) -> None:
        if batch_id in self.threads and self.threads[batch_id].is_alive():
            raise ValueError("this batch is already running")
        t = threading.Thread(target=self._run, args=(batch_id,), name="import-" + batch_id, daemon=True)
        self.threads[batch_id] = t
        self.started[batch_id] = time.time()
        t.start()

    def wait(self, batch_id: str, timeout: float | None = None) -> dict:
        t = self.threads.get(batch_id)
        if t is not None:
            t.join(timeout)
        return self.get(batch_id)

    def _run(self, batch_id: str) -> None:
        from freight_lineitems import budget, pipeline

        b = self.get(batch_id)
        cp = Checkpoint(self.folder(batch_id) / "checkpoint.sqlite")
        seg = cp.begin_segment()
        try:
            src = self.source(batch_id)
            if sha256_file(src) != b["file_sha256"]:
                raise RuntimeError("the stored source file no longer matches its hash")
            pc = check_file(src, b["file_name"], prefix=batch_id)
            if not pc.ok:
                raise RuntimeError("the stored source file no longer passes the check")
            for s, results in cp.unbooked():               # book what an interrupted segment spent
                book = usage_of(results, b["model"])
                if book.usages():
                    budget.append_entry(f"{b['run_id']}#segment-{s}", book.usages(),
                                        note=f"interrupted part of import {batch_id}: usage stored with the "
                                             f"{len(results)} explanations it saved (calls in flight not included)",
                                        n_records=len(results), estimate_usd=None)
                cp.mark_booked(s, "interrupted")
            e = CFG["estimate"]
            est = estimate(1, b["model"])["usd_per_claim"] * e["reserve_factor"]

            def progress(k, n):
                self.progress[batch_id] = (k, n)

            run_id, _ = pipeline.run_batch(pc.records, b["file_name"], est, workers=e["workers"], run_id=b["run_id"],
                                           checkpoint=cp, progress=progress,
                                           note=f"import {batch_id} ({b['file_name']})")
            cp.end_segment("done", True)
            summ = summary_of_run(pipeline.RUNS_DIR / run_id / "run.sqlite") | {
                "source_unchanged": sha256_file(src) == b["file_sha256"],
                "info": json.loads((pipeline.RUNS_DIR / run_id / "run_info.json").read_text()).get("counts")}
            self._set(batch_id, state="DONE", n_done=summ["n_claims"], finished_at=_now(), summary=json.dumps(summ),
                      error=None)
        except BaseException as err:  # noqa: BLE001 - the batch records why it stopped; the checkpoint keeps the rest
            cp.end_segment("failed", False)
            msg = f"{type(err).__name__}: {err}"[:500]
            traceback.print_exc()
            self._set(batch_id, state="FAILED", error=msg, n_done=cp.count())
        finally:
            cp.close()
            self.progress.pop(batch_id, None)

    # ------------------------------------------------------------------ status
    def status(self, batch_id: str) -> dict:
        b = self.get(batch_id)
        k, n = self.progress.get(batch_id, (b["n_done"], b["n_claims"]))
        if b["state"] in ("INTERRUPTED", "FAILED"):
            cpp = self.folder(batch_id) / "checkpoint.sqlite"
            if cpp.exists():
                cp = Checkpoint(cpp)
                k = cp.count()
                cp.close()
        b["n_done"], b["n_total"] = k, n
        b["run_db"] = str(self.run_db(batch_id)) if b["state"] == "DONE" else None
        return b

    def run_db(self, batch_id: str) -> Path:
        from freight_lineitems import pipeline
        return pipeline.RUNS_DIR / self.get(batch_id)["run_id"] / "run.sqlite"

    def review_db(self, batch_id: str) -> Path:
        return self.folder(batch_id) / "review.sqlite"


def scope_text() -> dict:
    """The boundary of an import, in the words of the Excel export's Notes sheet (review_terms.yaml export_scope)."""
    from freight_lineitems.terms import TERMS
    return {"sentence": SCOPE_SENTENCE, "note": TERMS["export_scope"]["note"]}


def summary_of_run(run_db: Path) -> dict:
    """The result summary of a finished batch, from the run database the review page opens: claims processed,
    passed (Parsed), flagged (Parsed, flagged), no reading split into processing failed (the system has no usable
    reading) and empty text; every claim with no reading is always in the review queue."""
    from freight_lineitems.review_data import RunData, open_run_db

    con = open_run_db(run_db)
    try:
        data = RunData(con)
    finally:
        con.close()
    st = [c.status for c in data.claims.values()]
    nr = [c.no_reading for c in data.claims.values() if c.status == "none"]
    return {"run_id": data.run_id, "n_claims": len(st), "n_shipments": len(data.shipments),
            "n_passed": st.count("ok"), "n_flagged": st.count("flag"), "n_no_reading": st.count("none"),
            "n_failed": nr.count("system"), "n_empty": nr.count("empty")}

