"""Task 42: the Excel import entry (imports.py, xlsx_text.py, the import routes of review_app.py). Synthetic files only:
made-up shipments, carriers and texts, written with openpyxl in the layout of the OTM export. A fake model reads the
text, so no API call is made, no key is needed and the budget ledger is not touched.

Covered: a good file (ids as text, amounts as Decimals from the stored digits, dates), a missing required column, the
optional and baseline columns, an amount that cannot be read, a date that is not a date, the wrong file type, a second
import of the same file, a run interrupted half way and resumed (no explanation read twice, the same outputs as a run
never interrupted, the interrupted part booked), and the server routes from upload to Start review."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import sqlite3
import threading
import zipfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import anthropic
import pytest
from openpyxl import Workbook

from freight_lineitems import budget, imports, llm_client, pipeline, records, screen, xlsx_text

from helpers import L, N, S

HEADERS = ["SHIPMENT_GID", "Shipment Indicator", "PK", "Invoice/Bill ID", "SAP BOL", "Shipment Number", "Carrier Invoice",
           "US/CAN", "Dispute Status", "Reason Code", "Descritipion", "Invoice Amount", "Invoice Dups Removed",
           "Shipment Amount", "Delta", "Carrier", "Source Address", "Source City", "Source State",
           "Destination Address", "Destination City", "Destination State", "Event Date"]
LIFT = "ACCESSORIAL.LIFTGATE"


def _row(gid, text, amount, when, pk="PKX.20220301-0001", inv="INV0001", carrier="CARR.ONE"):
    return {"SHIPMENT_GID": gid, "Shipment Indicator": None, "PK": pk, "Invoice/Bill ID": "20220301-0001",
            "SAP BOL": "80000000000000001", "Shipment Number": 1234567, "Carrier Invoice": inv, "US/CAN": "CA",
            "Dispute Status": "STAT.OPEN", "Reason Code": "RC.ADJUSTMENT", "Descritipion": text, "Invoice Amount": 0,
            "Invoice Dups Removed": 0, "Shipment Amount": amount, "Delta": 0, "Carrier": carrier,
            "Source Address": "1 Test Road", "Source City": "TESTVILLE", "Source State": "ON",
            "Destination Address": "2 Sample Street", "Destination City": "SAMPLETON", "Destination State": "ON",
            "Event Date": when}


def rows_basic(n_ship: int = 4) -> list[dict]:
    out = []
    for k in range(n_ship):
        gid = f"SYN.{90000000 + k}"
        out.append(_row(gid, f"LIFTGATE ${15 + k}.{37 + k}", 100 + k, datetime(2022, 3, 1 + k, 10, 0)))
    # an order copy of the first explanation: same shipment, text and Event Date, another order
    out.append(_row("SYN.90000000", "LIFTGATE $15.37", 100, datetime(2022, 3, 1, 10, 0), pk="PKX.20220301-0002"))
    return out


def write_xlsx(path: Path, rows: list[dict], headers: list[str] = HEADERS, extra_sheet: bool = False) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(headers)
    for r in rows:
        ws.append([r.get(h) for h in headers])
    col = headers.index("Event Date") + 1 if "Event Date" in headers else None
    if col:
        for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            for c in row:
                if isinstance(c.value, datetime):
                    c.number_format = "yyyy-mm-dd hh:mm:ss"
    if extra_sheet:
        wb.create_sheet("Notes").append(["anything"])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ------------------------------------------------------------------------------------------------ the file check
def test_good_file_is_read_as_stored(tmp_path):
    rows = rows_basic()
    rows[1]["Shipment Amount"] = 67.20999999999999  # stored with these digits; read from them, as a Decimal
    rows[2]["Carrier Invoice"] = "0012345"          # leading zeros in a text cell stay
    rows[3]["Carrier Invoice"] = 9876543210         # a number cell in an ID column becomes its digits
    p = write_xlsx(tmp_path / "export.xlsx", rows, extra_sheet=True)
    pc = imports.check_file(p, "export.xlsx")
    assert pc.ok, pc.problems
    bid = imports.batch_id_of(pc.file_sha256)
    assert [r.record_id for r in pc.records] == [f"{bid}#r{i}" for i in range(5)]    # the existing rule: prefix + row
    assert pc.summary["n_rows"] == 5 and pc.summary["n_claims"] == 4 and pc.summary["n_order_copies"] == 1
    assert pc.summary["n_shipments"] == 4
    r1, r2, r3 = pc.records[1], pc.records[2], pc.records[3]
    assert r1.shipment_amount == Decimal("67.21") and r1.raw["Shipment Amount"] == "67.20999999999999"
    assert r2.carrier_invoice == "0012345" and r3.carrier_invoice == "9876543210"
    assert pc.records[0].event_date == datetime(2022, 3, 1, 10, 0)
    assert r1.raw["Shipment Number"] == "1234567"
    assert any("first sheet" in n for n in pc.notes)
    assert any("evaluation only" in n for n in pc.notes)


def test_matches_the_existing_loader_on_the_same_file(tmp_path):
    """Same file through records.load_excel (the existing path, pandas) and through the import: same records, ids
    and merging; only the raw text of a float artefact may differ (the import keeps the stored digits)."""
    p = write_xlsx(tmp_path / "e.xlsx", rows_basic())
    pc = imports.check_file(p, "e.xlsx", prefix="cmp")
    old = records.load_excel(p, prefix="cmp")
    fields = [f for f in records.InputRecord.__dataclass_fields__ if f not in ("raw", "source")]
    assert [[getattr(r, f) for f in fields] for r in old] == [[getattr(r, f) for f in fields] for r in pc.records]
    assert [[x.record_id for x in g] for g in records.group_explanations(old)] == \
        [[x.record_id for x in g] for g in records.group_explanations(pc.records)]


def test_baseline_and_display_columns_are_not_required(tmp_path):
    keep = [h for h in HEADERS if h not in ("Delta", "Invoice Amount", "Invoice Dups Removed", "SAP BOL",
                                             "Invoice/Bill ID", "Source City", "Destination City")]
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows_basic(), keep), "e.xlsx")
    assert pc.ok, pc.problems
    assert all(r.delta is None and r.invoice_amount is None for r in pc.records)
    assert any("SAP BOL" in n for n in pc.notes)
    assert imports.required_columns() == ["SHIPMENT_GID", "PK", "Carrier Invoice", "Descritipion", "Shipment Amount",
                                          "Carrier", "Source State", "Destination State", "Event Date", "Reason Code"]
    assert sorted(imports.required_columns()) == sorted(records.EXPECTED_COLUMNS)


@pytest.mark.parametrize("col", ["Descritipion", "Shipment Amount", "SHIPMENT_GID"])
def test_missing_required_column_refuses_the_file(tmp_path, col):
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows_basic(), [h for h in HEADERS if h != col]), "e.xlsx")
    assert not pc.ok and not pc.records
    assert [(x.column, x.message) for x in pc.problems] == [(col, f"Required column '{col}' is missing from row 1.")]


def test_renamed_column_is_a_config_change(tmp_path, monkeypatch):
    cfg = json.loads(json.dumps(imports.CFG))
    cfg["columns"]["Descritipion"]["header"] = "Description"
    monkeypatch.setattr(imports, "CFG", cfg)
    hdr = ["Description" if h == "Descritipion" else h for h in HEADERS]
    rows = [{("Description" if k == "Descritipion" else k): v for k, v in r.items()} for r in rows_basic()]
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows, hdr), "e.xlsx")
    assert pc.ok and pc.records[0].text_raw == "LIFTGATE $15.37"


def test_unreadable_amount_names_column_and_row(tmp_path):
    rows = rows_basic()
    rows[2]["Shipment Amount"] = "12,5O"
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows), "e.xlsx")
    assert not pc.ok
    assert [(x.column, x.row, x.value) for x in pc.problems] == [("Shipment Amount", 4, "12,5O")]   # header row 1, data from 2
    assert "is not an amount" in pc.problems[0].message


def test_unreadable_baseline_amount_is_refused_with_a_hint(tmp_path):
    rows = rows_basic()
    rows[0]["Delta"] = "n/a"
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows), "e.xlsx")
    assert not pc.ok and pc.problems[0].column == "Delta" and "used only for evaluation" in pc.problems[0].message


def test_date_that_is_not_a_date(tmp_path):
    rows = rows_basic()
    rows[1]["Event Date"] = "sometime in March"
    rows[2]["Event Date"] = "2022-03-03 10:00:00"          # a text date in a known form is fine
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows), "e.xlsx")
    assert [(x.column, x.row) for x in pc.problems] == [("Event Date", 3)]


def test_row_without_shipment(tmp_path):
    rows = rows_basic()
    rows[3]["SHIPMENT_GID"] = None
    pc = imports.check_file(write_xlsx(tmp_path / "e.xlsx", rows), "e.xlsx")
    assert [(x.column, x.row) for x in pc.problems] == [("SHIPMENT_GID", 5)]


@pytest.mark.parametrize("name,data,expect", [
    ("export.csv", b"SHIPMENT_GID,PK\nSYN.1,P1\n", "text file"),
    ("export.xlsx", b"SHIPMENT_GID,PK\nSYN.1,P1\n", "text file"),          # a CSV renamed to .xlsx
    ("export.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, ".xls"),
    ("export.pdf", b"%PDF-1.4 \x00\x01\x02\xff", "must be an Excel workbook"),
    ("empty.xlsx", b"", "empty"),
])
def test_wrong_file_type(tmp_path, name, data, expect):
    p = tmp_path / name
    p.write_bytes(data)
    pc = imports.check_file(p, name)
    assert not pc.ok and expect in pc.problems[0].message


def test_zip_that_is_not_a_workbook(tmp_path):
    p = tmp_path / "export.xlsx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("word/document.xml", "<w/>")
    pc = imports.check_file(p, "export.xlsx")
    assert not pc.ok and "cannot be read as an Excel workbook" in pc.problems[0].message


def test_macro_workbook_extension_is_refused(tmp_path):
    p = write_xlsx(tmp_path / "e.xlsx", rows_basic())
    q = tmp_path / "e.xlsm"
    q.write_bytes(p.read_bytes())
    assert "this one is .xlsm" in imports.check_file(q, "e.xlsm").problems[0].message


def test_serial_dates_and_number_text():
    assert xlsx_text.serial_to_datetime("44621.4166666667") == datetime(2022, 3, 1, 10, 0)
    assert xlsx_text.serial_to_datetime("0", epoch_1904=True) == datetime(1904, 1, 1)
    assert xlsx_text.number_text("1.2345E+6") == "1234500" and xlsx_text.number_text("1234567.0") == "1234567"
    assert xlsx_text.number_text("12.5") == "12.5"


# ------------------------------------------------------------------------------------------------ fake model run
def _msg(content, stop):
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "content": content,
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}})


class FakeModel:
    """Reads every 'LIFTGATE $x' text the same way and counts how often each amount (= explanation) is read."""

    def __init__(self):
        self.messages, self.lock, self.reads = self, threading.Lock(), {}

    def create(self, **kw):
        blob = json.dumps(kw.get("messages"), default=str)
        if '"tool_result"' in blob:
            return _msg([{"type": "text", "text": "Done."}], "end_turn")
        amt = re.search(r"\$(\d+\.\d\d)", blob).group(1)
        with self.lock:
            self.reads[amt] = self.reads.get(amt, 0) + 1
        return _msg([{"type": "tool_use", "id": "tu1", "name": "submit_line_items",
                      "input": S([N("#1", codes=[LIFT], ev="LIFTGATE")], [L("#1", label="LIFTGATE")])}], "tool_use")


@pytest.fixture
def ws(monkeypatch, tmp_path):
    runs = tmp_path / "runs"
    monkeypatch.setattr(pipeline, "RUNS_DIR", runs)
    booked = []
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: booked.append((a, k)) or {"run": a[0]})
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "read_ledger", lambda: [])
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-not-a-key")
    monkeypatch.delenv("FL_LLM_BACKEND", raising=False)
    monkeypatch.setattr(llm_client, "request_kwargs", lambda: {"model": "claude-sonnet-5-5", "max_tokens": 200})
    model = FakeModel()
    monkeypatch.setattr(llm_client, "client", lambda: model)
    w = imports.Imports(tmp_path / "ws")
    w.model, w.booked = model, booked
    return w


def _upload(w, path: Path) -> dict:
    return w.check(w.stage(path.read_bytes()), path.name)


def _outputs(runs: Path, run_id: str) -> list[dict]:
    """records.jsonl without what differs between two runs of the same input (times, run ids, call seconds)."""
    out = []
    for line in (runs / run_id / "records.jsonl").read_text().splitlines():
        r = json.loads(line)
        out.append({"record_id": r["record_id"], "facts": r["facts"], "judgment": r["judgment"]})
    return out


def test_import_runs_and_summarises(ws, tmp_path):
    p = write_xlsx(tmp_path / "in" / "export.xlsx", rows_basic())
    before = p.read_bytes()
    res = _upload(ws, p)
    assert res["ok"] and res["summary"]["n_claims"] == 4 and res["model"]["ready"]
    assert res["model"]["label"] == "claude-sonnet-5-5 (Anthropic API)" and res["model"]["key"] == "set in the environment"
    assert "synthetic-not-a-key" not in json.dumps(res)
    b = ws.start(res["upload_id"])["batch"]
    done = ws.wait(b["batch_id"], 60)
    assert done["state"] == "DONE", done["error"]
    s = done["summary"]
    assert (s["n_claims"], s["n_passed"] + s["n_flagged"] + s["n_no_reading"]) == (4, 4)
    assert s["source_unchanged"] and s["info"]["ok"]
    src = ws.source(b["batch_id"])
    assert src.read_bytes() == before and hashlib.sha256(before).hexdigest() == b["file_sha256"]
    assert not os.access(src, os.W_OK)
    assert sorted(ws.model.reads.values()) == [1, 1, 1, 1]       # one reading per explanation (order copy merged)


def test_second_import_of_the_same_file(ws, tmp_path):
    p = write_xlsx(tmp_path / "in" / "export.xlsx", rows_basic())
    first = ws.start(_upload(ws, p)["upload_id"])["batch"]
    ws.wait(first["batch_id"], 60)
    copy = tmp_path / "in" / "renamed copy.xlsx"
    copy.write_bytes(p.read_bytes())
    again = _upload(ws, copy)
    assert again["duplicate"]["batch_id"] == first["batch_id"]
    assert again["duplicate"]["imported_at"] == first["imported_at"]
    assert ws.start(again["file_sha256"]) == {"duplicate": ws.get(first["batch_id"])}
    assert len(ws.batches()) == 1


def test_same_rows_in_a_new_file_are_noticed(ws, tmp_path):
    p = write_xlsx(tmp_path / "in" / "a.xlsx", rows_basic())
    first = ws.start(_upload(ws, p)["upload_id"])["batch"]
    ws.wait(first["batch_id"], 60)
    q = write_xlsx(tmp_path / "in" / "b.xlsx", rows_basic(), extra_sheet=True)    # other bytes, same rows
    res = _upload(ws, q)
    assert res["ok"] and res["same_rows"]["batch_id"] == first["batch_id"]


class Interrupt(BaseException):
    """Stands for the process ending (Ctrl-C, a closed laptop) half way through a batch."""


def test_interrupted_run_resumes_without_reading_anything_twice(ws, tmp_path, monkeypatch):
    rows = [_row(f"SYN.{91000000 + k}", f"LIFTGATE ${20 + k}.{11 + k}", 100, datetime(2022, 4, 1 + k, 9)) for k in range(8)]
    p = write_xlsx(tmp_path / "in" / "export.xlsx", rows)
    # reference: the same file, never interrupted, in another workspace
    ref_ws = imports.Imports(tmp_path / "ws_ref")
    ref = ref_ws.start(_upload(ref_ws, p)["upload_id"])["batch"]
    assert ref_ws.wait(ref["batch_id"], 60)["state"] == "DONE"
    ws.model.reads.clear()
    ws.booked.clear()
    real_save, saved, dead, gate = imports.Checkpoint.save, [], [], threading.Lock()

    def save_until_the_process_ends(self, result):
        """The process 'ends' after the third saved explanation: nothing more is stored (as after a kill)."""
        with gate:
            if dead:
                raise Interrupt()
            real_save(self, result)
            saved.append(result["record_id"])
            if len(saved) == 3:
                dead.append(1)
                raise Interrupt()
    monkeypatch.setattr(imports.Checkpoint, "save", save_until_the_process_ends)
    b = ws.start(_upload(ws, p)["upload_id"])["batch"]
    stopped = ws.wait(b["batch_id"], 60)
    assert stopped["state"] == "FAILED" and "Interrupt" in stopped["error"]
    assert ws.status(b["batch_id"])["n_done"] == 3
    amount_of = {f"{b['batch_id']}#r{k}": f"{20 + k}.{11 + k}" for k in range(8)}
    saved_amounts = {amount_of[r] for r in saved}
    monkeypatch.setattr(imports.Checkpoint, "save", real_save)
    ws.model.reads.clear()
    # a new process: a batch left RUNNING is interrupted
    with sqlite3.connect(ws.root / "batches.sqlite") as con:
        con.execute("UPDATE batch SET state = 'RUNNING'")
    ws2 = imports.Imports(ws.root)
    assert ws2.get(b["batch_id"])["state"] == "INTERRUPTED"
    ws2.resume(b["batch_id"])
    done = ws2.wait(b["batch_id"], 60)
    assert done["state"] == "DONE", done["error"]
    # the resumed part reads exactly the explanations not stored before, each once
    assert set(ws.model.reads) == set(amount_of.values()) - saved_amounts and set(ws.model.reads.values()) == {1}
    cp = imports.Checkpoint(ws.folder(b["batch_id"]) / "checkpoint.sqlite")
    ids = [r for (r,) in cp.con.execute("SELECT record_id FROM explanation")]
    segs = [tuple(x) for x in cp.con.execute("SELECT segment, booked, outcome FROM segment ORDER BY segment")]
    cp.close()
    assert len(ids) == len(set(ids)) == 8
    assert segs == [(1, 1, "failed"), (2, 1, "done")]     # a killed process leaves no outcome: then "interrupted"
    # the interrupted part is booked from the usage stored with its 3 explanations; the resumed part by run_batch
    assert [a[0] for a, _ in ws.booked] == [done["run_id"] + "#segment-1", done["run_id"]]
    assert ws.booked[0][1]["n_records"] == 3 and ws.booked[1][1]["n_records"] == 5
    assert sum(u.n_calls for u in ws.booked[0][0][1]) == 3       # the fake model's one call per explanation
    # the same outputs as the run never interrupted (record ids carry the same batch prefix: same file)
    assert _outputs(pipeline.RUNS_DIR, done["run_id"]) == _outputs(pipeline.RUNS_DIR, ref_ws.get(ref["batch_id"])["run_id"])
    info = json.loads((pipeline.RUNS_DIR / done["run_id"] / "run_info.json").read_text())
    assert info["resumed"] == {"read_before": 3, "read_now": 5} and info["counts"]["ok"]


def test_checkpoint_refuses_a_second_result_for_one_explanation(tmp_path):
    cp = imports.Checkpoint(tmp_path / "c.sqlite")
    cp.begin_segment()
    cp.save({"record_id": "x#r0", "v": 1})
    with pytest.raises(sqlite3.IntegrityError):
        cp.save({"record_id": "x#r0", "v": 2})
    assert cp.done() == {"x#r0": {"record_id": "x#r0", "v": 1}}


def test_run_batch_without_the_new_arguments_is_unchanged(ws, tmp_path):
    """run_id, checkpoint and progress are optional; without them run_batch writes what it wrote before."""
    p = write_xlsx(tmp_path / "in" / "e.xlsx", rows_basic())
    recs = imports.check_file(p, "e.xlsx", prefix="plain").records
    run_id, results = pipeline.run_batch(recs, "plain", 0.0, workers=2)
    info = json.loads((pipeline.RUNS_DIR / run_id / "run_info.json").read_text())
    assert "resumed" not in info and info["n_explanations"] == 4 and len(results) == 4
    # the same records with a checkpoint (every result through the JSON round trip): the same outputs
    cp = imports.Checkpoint(tmp_path / "cp.sqlite")
    cp.begin_segment()
    run2, _ = pipeline.run_batch(recs, "plain", 0.0, workers=2, checkpoint=cp)
    assert _outputs(pipeline.RUNS_DIR, run2) == _outputs(pipeline.RUNS_DIR, run_id)
    ships = [(pipeline.RUNS_DIR / r / "shipments.jsonl").read_text() for r in (run_id, run2)]
    assert ships[0] == ships[1]


def test_missing_key_blocks_the_start(ws, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.setattr(llm_client, "dotenv_names", lambda path=None: [])
    res = _upload(ws, write_xlsx(tmp_path / "in" / "e.xlsx", rows_basic()))
    assert res["ok"] and not res["model"]["ready"] and "ANTHROPIC_API_KEY" in res["model"]["problem"]
    with pytest.raises(ValueError, match="No API key"):
        ws.start(res["upload_id"])
    assert ws.batches() == []


def test_local_model_on_this_laptop_is_refused(ws, monkeypatch):
    monkeypatch.setenv("FL_LLM_BACKEND", "ollama")
    monkeypatch.setenv("FL_LOCAL_URL", "http://127.0.0.1:11434")
    m = imports.model_description()
    assert not m["ready"] and "refused" in m["problem"]


# ------------------------------------------------------------------------------------------------ server routes
def _req(port, method, path, body=None, ctype="application/json", headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    c.request(method, path, body=data, headers={"Content-Type": ctype, "Host": f"127.0.0.1:{port}", **(headers or {})})
    r = c.getresponse()
    out = (r.status, json.loads(r.read() or b"null"))
    c.close()
    return out


def test_server_from_upload_to_start_review(ws, tmp_path):
    from urllib.parse import quote
    from freight_lineitems.review_app import ReviewServer
    srv = ReviewServer(None, 0, imports=ws)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    port = srv.server_address[1]
    try:
        st, meta = _req(port, "GET", "/api/meta")
        assert st == 200 and meta["no_batch"] and meta["workspace"]["batches"] == []
        assert _req(port, "GET", "/api/review")[0] == 409
        data = write_xlsx(tmp_path / "in" / "e.xlsx", rows_basic()).read_bytes()
        assert _req(port, "POST", "/api/import/upload", data, "application/json")[0] == 415    # not a form-sendable type
        assert _req(port, "POST", "/api/import/upload", data, "text/plain")[0] == 415
        hdr = {"X-File-Name": quote("AutoPay export.xlsx")}
        st, res = _req(port, "POST", "/api/import/upload", data, "application/octet-stream", hdr)
        assert st == 200 and res["ok"] and res["summary"]["n_claims"] == 4 and res["file_name"] == "AutoPay export.xlsx"
        st, bad = _req(port, "POST", "/api/import/upload", b"a,b\n1,2\n", "application/octet-stream", {"X-File-Name": "x.csv"})
        assert st == 200 and not bad["ok"] and "text file" in bad["problems"][0]["message"]
        st, started = _req(port, "POST", "/api/import/start", {"upload_id": res["upload_id"]})
        bid = started["batch"]["batch_id"]
        ws.wait(bid, 60)
        st, s = _req(port, "GET", f"/api/import/status?batch={bid}")
        assert s["state"] == "DONE" and s["n_done"] == 4 and "run_db" not in s
        st, dup = _req(port, "POST", "/api/import/upload", data, "application/octet-stream", hdr)
        assert dup["duplicate"]["batch_id"] == bid
        assert _req(port, "POST", "/api/batches/open", {"batch_id": bid}) == (200, {"ok": True, "batch_id": bid})
        st, meta = _req(port, "GET", "/api/meta")
        assert meta["run_id"] == s["run_id"] and meta["workspace"]["open"] == bid and meta["overview"]["n_claims"] == 4
        st, rv = _req(port, "POST", "/api/review/start", {"rate": 10})
        assert st == 200 and rv["started"]
        assert (ws.folder(bid) / "review.sqlite").exists()
    finally:
        srv.shutdown()
        srv.server_close()


def test_a_second_app_on_the_same_workspace_is_refused(tmp_path):
    first = imports.Imports(tmp_path / "ws", lock=True)
    with pytest.raises(imports.WorkspaceBusy):
        imports.Imports(tmp_path / "ws", lock=True)
    first._lock_file.close()
    imports.Imports(tmp_path / "ws", lock=True)._lock_file.close()


def test_a_claim_whose_processing_fails_is_counted_and_reaches_review(ws, tmp_path, monkeypatch):
    """The model fails on one claim: the summary counts it as processing failed, and Start review puts it in the
    queue (reason No reading)."""
    import httpx
    from freight_lineitems.review_app import App
    real = FakeModel.create

    def create(self, **kw):
        if "16.38" in json.dumps(kw.get("messages"), default=str):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid/v1/messages"))
        return real(self, **kw)
    monkeypatch.setattr(FakeModel, "create", create)
    b = ws.start(_upload(ws, write_xlsx(tmp_path / "in" / "e.xlsx", rows_basic()))["upload_id"])["batch"]
    s = ws.wait(b["batch_id"], 60)["summary"]
    assert (s["n_claims"], s["n_failed"]) == (4, 1)
    app = App(ws.run_db(b["batch_id"]), ws.review_db(b["batch_id"]))
    app.start(10)
    failed = f"{b['batch_id']}#r1"
    assert {x["dispute_id"]: x["reason"] for x in app.store.queue()}[failed] == "NO_READING"
