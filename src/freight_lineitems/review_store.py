"""Task 29: the reviewer's own data, kept in its own SQLite file next to the run database (decision record, item 3).

What it holds: per claim the current review state (Accepted / Corrected / On hold, the saved correction and note), the
review batch (spot-check rate and the queue), and the review log. The run database is opened read-only elsewhere, so
no pipeline table can change; deleting this file removes every review and leaves the run's results as they were.

The log is append-only (SQLite triggers refuse UPDATE and DELETE on `review_log`). Every action of the page writes one
log entry in the same transaction as the state change. The file records which run it belongs to (`review_meta`):
opening it against another run is refused.

Queue (task 29 section 4): every claim with a flag or with no reading, ordered by the amount it puts into the total
under the parser's reading (largest first), then a spot-check sample of the other claims. The sample order is fixed
per run (sha256 of run id and claim id), so the same run and rate give the same sample, and a higher rate only adds
claims at the end. The rate can only go up once the review has started.

Task 40: the shipment ledger of the claim page writes here too. `review_shipment` holds, per shipment, a reviewer's
override of the original amount, the state of each suggestion (CONFIRMED or DISMISSED by suggestion key; absent = open)
and, per line taken out in the ledger, the reason edit it had before (so Restore puts it back). A line taken out or an
amount changed in the ledger is part of the correction of the claim that owns the line (`review_claim.correction`): the
ledger and the reading table share that one state. `ledger_change` writes one ledger action, the claim statuses that
follow from it and its log entry in one transaction.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from freight_lineitems.review_data import TERMS, RunData

SCHEMA = """
CREATE TABLE IF NOT EXISTS review_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review_batch (
    batch_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, started_at TEXT NOT NULL, reviewer_id TEXT NOT NULL,
    rate_pct INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS review_queue (
    batch_id TEXT NOT NULL, position INTEGER NOT NULL, dispute_id TEXT NOT NULL, reason TEXT NOT NULL,
    added_at TEXT NOT NULL, PRIMARY KEY (batch_id, dispute_id), UNIQUE (batch_id, position));
CREATE TABLE IF NOT EXISTS review_claim (
    dispute_id TEXT PRIMARY KEY, status TEXT, correction TEXT, note TEXT, reviewer_id TEXT NOT NULL,
    updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review_shipment (
    shipment_gid TEXT PRIMARY KEY, original TEXT, suggestions TEXT, removed TEXT, reviewer_id TEXT NOT NULL,
    updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, reviewer_id TEXT NOT NULL, action TEXT NOT NULL,
    dispute_id TEXT, mode TEXT NOT NULL, detail TEXT NOT NULL, payload TEXT);
CREATE TRIGGER IF NOT EXISTS review_log_no_update BEFORE UPDATE ON review_log
    BEGIN SELECT RAISE(ABORT, 'review_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS review_log_no_delete BEFORE DELETE ON review_log
    BEGIN SELECT RAISE(ABORT, 'review_log is append-only'); END;
"""
STATUSES = ("ACCEPTED", "CORRECTED", "ON_HOLD")
# task 38 (audit U-03): a saved correction counts while its claim is Corrected or On hold (a hold keeps it)
COUNTING_STATUSES = ("CORRECTED", "ON_HOLD")
MODES = ("batch", "single")
# task 40e: the reviewer's name as typed on the page: letters, digits, space, '.', '_', '-'
REVIEWER_ID_RE = re.compile(r"[A-Za-z0-9 ._-]{1,40}")


def reviewer_name(name) -> str:
    """The reviewer name of a request, stripped; ValueError when it is not 1 to 40 letters, digits, spaces, '.', '_'
    or '-'."""
    if not isinstance(name, str) or not REVIEWER_ID_RE.fullmatch(name.strip()):
        raise ValueError("reviewer: 1 to 40 characters; letters, digits, space, '.', '_' or '-' only")
    return name.strip()


def status_words(status: str | None) -> str:
    """A review status in the log's words, lower case ('no decision' when there is none)."""
    return TERMS["review_status"][status].lower() if status else "no decision"


def n_changes_words(n: int) -> str:
    return f"the {n} change{'s' if n != 1 else ''} on this claim"
MAX_NOTE_CHARS = 2000
RATES = tuple(TERMS["spot_check_rates"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_path(run_db: Path) -> Path:
    """Where the review file of a run database lives by default: next to it, `<name>.review.sqlite`."""
    run_db = Path(run_db)
    return run_db.with_name(run_db.stem + ".review.sqlite")


class ReviewStore:
    """The review file of one run. Methods raise ValueError with a readable message on invalid input."""

    def __init__(self, path: Path, data: RunData, reviewer_id: str = "reviewer-1"):
        if not REVIEWER_ID_RE.fullmatch(reviewer_id):
            raise ValueError("reviewer id: 1 to 40 characters; letters, digits, space, '.', '_' or '-' only")
        self.path, self.data, self.reviewer_id = Path(path), data, reviewer_id
        self.con = sqlite3.connect(self.path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        row = self.con.execute("SELECT value FROM review_meta WHERE key = 'run_id'").fetchone()
        if row is None:
            with self.con:
                self.con.execute("INSERT INTO review_meta VALUES ('run_id', ?)", (data.run_id,))
                self.con.execute("INSERT INTO review_meta VALUES ('created_at', ?)", (_now(),))
        elif row[0] != data.run_id:
            raise ValueError(f"{self.path} belongs to run {row[0]!r}, not {data.run_id!r}")

    def close(self) -> None:
        self.con.close()

    @contextmanager
    def as_reviewer(self, name: str | None):
        """Task 40e: for the duration of one request, every record is written under `name` (the reviewer name the
        request carries); None keeps the store's default. The server does one request at a time, so two requests
        cannot mix names; the default is restored afterwards."""
        if name is None:
            yield
            return
        name = reviewer_name(name)
        before, self.reviewer_id = self.reviewer_id, name
        try:
            yield
        finally:
            self.reviewer_id = before

    # ------------------------------------------------------------------ reading state
    def batch(self) -> dict | None:
        r = self.con.execute("SELECT * FROM review_batch WHERE run_id = ? ORDER BY started_at LIMIT 1",
                             (self.data.run_id,)).fetchone()
        return dict(r) if r else None

    def queue(self) -> list[dict]:
        """The queue in review order (empty before Start review)."""
        b = self.batch()
        if not b:
            return []
        return [dict(r) for r in self.con.execute(
            "SELECT position, dispute_id, reason FROM review_queue WHERE batch_id = ? ORDER BY position", (b["batch_id"],))]

    def claim_state(self, did: str) -> dict:
        r = self.con.execute("SELECT * FROM review_claim WHERE dispute_id = ?", (did,)).fetchone()
        st = dict(r) if r else {"dispute_id": did, "status": None, "correction": None, "note": None}
        st["correction"] = json.loads(st["correction"]) if st.get("correction") else None
        return st

    def states(self) -> dict[str, dict]:
        out = {}
        for r in self.con.execute("SELECT * FROM review_claim"):
            d = dict(r)
            d["correction"] = json.loads(d["correction"]) if d["correction"] else None
            out[d["dispute_id"]] = d
        return out

    def opened(self) -> set[str]:
        return {r[0] for r in self.con.execute("SELECT DISTINCT dispute_id FROM review_log WHERE action = 'OPENED'")}

    def review_status(self, did: str, states: dict | None = None, opened: set | None = None) -> str:
        """One of review_terms.yaml `review_status`: NOT_REVIEWED, OPENED, ACCEPTED, CORRECTED, ON_HOLD."""
        st = (states if states is not None else self.states()).get(did) or {}
        if st.get("status"):
            return st["status"]
        return "OPENED" if did in (opened if opened is not None else self.opened()) else "NOT_REVIEWED"

    def corrections(self) -> dict[str, dict]:
        """Saved corrections that count: those of claims whose status is Corrected, and (task 38, audit U-03) of
        claims put on hold after a correction, which keep it in force while on hold."""
        return {d: s["correction"] for d, s in self.states().items()
                if s["status"] in COUNTING_STATUSES and s["correction"]}

    def log(self) -> list[dict]:
        return [dict(r) for r in self.con.execute("SELECT * FROM review_log ORDER BY seq")]

    # ------------------------------------------------------------------ task 40: shipment-level state
    def shipment_states(self) -> dict[str, dict]:
        """Per shipment with any shipment-level state: {"original": Decimal or None (the reviewer's override of the
        original amount), "suggestions": {suggestion key: {"state": "CONFIRMED" | "DISMISSED", "took_out": [line
        ids the confirmation took out], "snap": the suggestion as it was shown}}, "removed": {line id: the reason
        edit the line had before it was taken out in the ledger, or None}}."""
        out = {}
        for r in self.con.execute("SELECT * FROM review_shipment"):
            out[r["shipment_gid"]] = {"original": Decimal(r["original"]) if r["original"] is not None else None,
                                      "suggestions": json.loads(r["suggestions"]) if r["suggestions"] else {},
                                      "removed": json.loads(r["removed"]) if r["removed"] else {}}
        return out

    def ledger_change(self, gid: str, action: str, mode: str, detail: str, payload: dict, did: str | None = None,
                      corrections: dict[str, dict] | None = None, shipment: dict | None = None) -> list[str]:
        """One action of the shipment ledger, in one transaction: the new correction of every claim it changes
        (`corrections`: claim id -> validated correction, empty = nothing left), the shipment-level state
        (`shipment`: the whole new state as `shipment_states` gives it, or None when unchanged) and one log entry.

        Status rule (the same states as the buttons of the claim page): a claim that gets a non-empty correction
        becomes CORRECTED, shown as Changed (as Make changes then a saved change; a No changes needed decision is replaced);
        a claim on hold stays on hold and its correction counts (task 38, U-03); a claim whose correction becomes
        empty returns to no decision (as Undo; it is not accepted for the reviewer). Returns the sentences about
        the status changes, which are also appended to the log entry's detail."""
        if gid not in self.data.shipments:
            raise ValueError(f"shipment {gid!r} is not in this run")
        if mode not in MODES:
            raise ValueError("mode must be batch or single")
        notes, statuses = [], {}
        with self.con:
            for d, corr in (corrections or {}).items():
                self._claim(d)
                st = self.claim_state(d)
                was = st["status"]
                new = "ON_HOLD" if was == "ON_HOLD" else ("CORRECTED" if corr else None)
                self._set(d, new, corr or None, st.get("note"))
                n = self.data.claims[d].position
                if was == "ON_HOLD":
                    notes.append(f"Claim {n} stays on hold; " + ("its changes count." if corr else
                                                                  "no change of it is left."))
                elif new == "CORRECTED" and was == "ACCEPTED":
                    notes.append(f"Claim {n}: no changes needed replaced by changed.")
                elif new == "CORRECTED" and was != "CORRECTED":
                    notes.append(f"Claim {n} is now changed.")
                elif new is None and was is not None:
                    notes.append(f"Claim {n} is back to no decision: no change of it is left.")
                statuses[d] = {"before": was, "after": new}
            if shipment is not None:
                orig = shipment.get("original")
                self.con.execute(
                    """INSERT INTO review_shipment VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(shipment_gid) DO UPDATE SET original = excluded.original,
                       suggestions = excluded.suggestions, removed = excluded.removed,
                       reviewer_id = excluded.reviewer_id, updated_at = excluded.updated_at""",
                    (gid, str(orig) if orig is not None else None,
                     json.dumps(shipment.get("suggestions") or {}, sort_keys=True),
                     json.dumps(shipment.get("removed") or {}, sort_keys=True), self.reviewer_id, _now()))
            self._log(action, did, mode, " ".join([detail] + notes), payload | {"gid": gid, "status": statuses})
        return notes

    # ------------------------------------------------------------------ queue
    def mandatory(self) -> list[str]:
        """Claims always in the queue: a flag or no reading; largest parser amount into the total first."""
        ds = [c for c in self.data.claims.values() if c.status in ("flag", "none")]
        ds.sort(key=lambda c: (-abs(self.data.queue_amount(c.did)), c.row_number, c.did))
        return [c.did for c in ds]

    def sample_order(self) -> list[str]:
        """Claims open to the spot check (parsed, no flag) in their fixed sample order for this run."""
        ds = [c.did for c in self.data.claims.values() if c.status == "ok"]
        return sorted(ds, key=lambda d: hashlib.sha256(f"{self.data.run_id}:{d}".encode()).hexdigest())

    def sample_size(self, rate_pct: int) -> int:
        return math.ceil(rate_pct * len(self.sample_order()) / 100)

    def plan(self, rate_pct: int) -> dict:
        """What Start review would create at this rate: counts per part of the queue."""
        self._rate(rate_pct)
        m = self.mandatory()
        n_none = sum(1 for d in m if self.data.claims[d].status == "none")
        return {"rate_pct": rate_pct, "n_flagged": len(m) - n_none, "n_no_reading": n_none,
                "n_sample": self.sample_size(rate_pct), "n_parsed": len(self.sample_order()),
                "n_queue": len(m) + self.sample_size(rate_pct)}

    @staticmethod
    def _rate(rate_pct) -> int:
        if rate_pct not in RATES:
            raise ValueError(f"spot-check rate must be one of {', '.join(map(str, RATES))} percent")
        return rate_pct

    def start(self, rate_pct: int) -> dict:
        """Start review: create the batch, the queue and the log's first entry. Only once per run."""
        self._rate(rate_pct)
        if self.batch():
            raise ValueError("the review of this batch has already started")
        bid = "B-" + hashlib.sha256(f"{self.data.run_id}:{_now()}".encode()).hexdigest()[:10]
        m = self.mandatory()
        sample = self.sample_order()[: self.sample_size(rate_pct)]
        p = self.plan(rate_pct)
        now = _now()
        with self.con:
            self.con.execute("INSERT INTO review_batch VALUES (?, ?, ?, ?, ?)",
                             (bid, self.data.run_id, now, self.reviewer_id, rate_pct))
            for k, d in enumerate(m + sample):
                reason = ("SPOT_CHECK" if k >= len(m) else
                          "NO_READING" if self.data.claims[d].status == "none" else "FLAGGED")
                self.con.execute("INSERT INTO review_queue VALUES (?, ?, ?, ?, ?)", (bid, k + 1, d, reason, now))
            self._log("REVIEW_STARTED", None, "batch",
                      f"Spot-check rate {rate_pct}%. Queue generated: {p['n_queue']} claims ({p['n_flagged']} flagged, "
                      f"{p['n_no_reading']} with no reading, {p['n_sample']} spot check of {p['n_parsed']} parsed).",
                      {"batch_id": bid} | p)
        return self.batch()

    def raise_rate(self, rate_pct: int) -> int:
        """Raise the spot-check rate after the start; the new sample claims go to the end of the queue. Returns how
        many were added. A lower or equal rate is refused."""
        self._rate(rate_pct)
        b = self.batch()
        if not b:
            raise ValueError("start the review first")
        if rate_pct <= b["rate_pct"]:
            raise ValueError("once the review has started the spot-check rate can only go up")
        have = {q["dispute_id"] for q in self.queue()}
        new = [d for d in self.sample_order()[: self.sample_size(rate_pct)] if d not in have]
        pos = max((q["position"] for q in self.queue()), default=0)
        now = _now()
        with self.con:
            self.con.execute("UPDATE review_batch SET rate_pct = ? WHERE batch_id = ?", (rate_pct, b["batch_id"]))
            for k, d in enumerate(new):
                self.con.execute("INSERT INTO review_queue VALUES (?, ?, ?, 'SPOT_CHECK', ?)",
                                 (b["batch_id"], pos + k + 1, d, now))
            self._log("RATE_RAISED", None, "batch",
                      f"Spot-check rate raised from {b['rate_pct']}% to {rate_pct}%. Claims added to the queue: {len(new)}.",
                      {"from": b["rate_pct"], "to": rate_pct, "added": new})
        return len(new)

    # ------------------------------------------------------------------ actions on one claim
    def _log(self, action: str, did: str | None, mode: str, detail: str, payload=None) -> None:
        if mode not in MODES:
            raise ValueError("mode must be batch or single")
        self.con.execute("INSERT INTO review_log (at, reviewer_id, action, dispute_id, mode, detail, payload) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (_now(), self.reviewer_id, action, did, mode, detail,
                          json.dumps(payload, default=str) if payload is not None else None))

    def _claim(self, did: str) -> None:
        if did not in self.data.claims:
            raise ValueError(f"claim {did!r} is not in this run")

    def _set(self, did: str, status: str | None, correction: dict | None, note: str | None) -> None:
        self.con.execute("""INSERT INTO review_claim VALUES (?, ?, ?, ?, ?, ?)
                            ON CONFLICT(dispute_id) DO UPDATE SET status = excluded.status,
                            correction = excluded.correction, note = excluded.note,
                            reviewer_id = excluded.reviewer_id, updated_at = excluded.updated_at""",
                         (did, status, json.dumps(correction, sort_keys=True) if correction else None, note,
                          self.reviewer_id, _now()))

    @staticmethod
    def _note(note) -> str | None:
        if note is not None and not isinstance(note, str):
            raise ValueError("note must be text")
        note = (note or "").strip() or None
        if note and len(note) > MAX_NOTE_CHARS:
            raise ValueError(f"note is longer than {MAX_NOTE_CHARS} characters")
        return note

    def open(self, did: str, mode: str) -> bool:
        """Log the first opening of a claim. Returns True when this was the first time."""
        self._claim(did)
        if did in self.opened():
            return False
        with self.con:
            self._log("OPENED", did, mode, "")
        return True

    def accept(self, did: str, mode: str, note=None, undone: list[str] | None = None) -> None:
        """No changes needed (status ACCEPTED). A saved correction of this claim is dropped (the parser's reading
        stands) and the log entry says so: `undone` is the readable list of the changes that this undoes (task 40e;
        the page asks the reviewer to confirm first, see App.decide)."""
        self._claim(did)
        note = self._note(note)
        st = self.claim_state(did)
        if st["status"] == "ACCEPTED":
            raise ValueError("No changes needed is already chosen; undo it first")
        nr = self.data.claims[did].no_reading
        detail = {"empty": "No reading confirmed: the text has nothing to read.",
                  "system": "Kept without a reading."}.get(nr, "No changes needed.")
        if undone:
            n = len(undone)
            detail += f" {n_changes_words(n).capitalize()} {'were' if n != 1 else 'was'} undone."
        elif st["correction"]:
            detail += " The saved changes of this claim were undone."
        with self.con:
            self._set(did, "ACCEPTED", None, note)
            self._log("ACCEPTED", did, mode, detail + (f" Note: {note}" if note else ""),
                      {"note": note, "was": st["status"], "now": "ACCEPTED", "undone": list(undone or [])})

    def correct(self, did: str, mode: str, correction: dict, changes: list[str], note=None,
                before: list[str] | None = None) -> None:
        """Save changes (status CORRECTED), with the validated correction (see review_data.validate_correction).
        `changes`: the readable sentences of this correction; `before`: those of the correction saved before (task
        40e). The log entry keeps both lists (`changes_before`, `changes_after`); its detail lists only what is new
        in this save, and for a sentence that is gone "back to the parser's value: <sentence>"."""
        self._claim(did)
        note = self._note(note)
        if not correction:
            raise ValueError("nothing was changed; use No changes needed instead")
        before = list(before or [])
        head = lambda x: x.split(": ", 1)[0]  # noqa: E731  (which number or line a sentence is about)
        new = [c for c in changes if c not in before]
        replaced = {head(c) for c in new}
        gone = [f"back to the parser's value: {c}" for c in before if c not in changes and head(c) not in replaced]
        detail = "; ".join(new + gone) or "No new change"
        st = self.claim_state(did)
        with self.con:
            self._set(did, "CORRECTED", correction, note)
            self._log("CORRECTED", did, mode, detail + (f". Note: {note}" if note else ""),
                      {"correction": correction, "note": note, "changes_before": before,
                       "changes_after": list(changes), "was": st["status"], "now": "CORRECTED"})

    def hold(self, did: str, mode: str, note=None) -> None:
        """Hold for later: On hold. A saved correction is kept and stays in force while the claim is on hold (task
        38, audit U-03). The state before the hold is written to the log entry's payload (`was`), so undoing the
        hold can restore it (audit U-02)."""
        self._claim(did)
        note = self._note(note)
        st = self.claim_state(did)
        if st["status"] == "ON_HOLD":
            raise ValueError("already on hold; undo it first")
        with self.con:
            self._set(did, "ON_HOLD", st["correction"], note)
            self._log("PUT_ON_HOLD", did, mode, note or "", {"note": note, "was": st["status"], "now": "ON_HOLD"})

    def _before_hold(self, did: str, st: dict) -> str | None:
        """The status a claim had before its current hold: the `was` of its last PUT_ON_HOLD log entry. A log
        written before task 38 has no `was`; then a kept correction means it was Corrected, else no decision."""
        r = self.con.execute("SELECT payload FROM review_log WHERE dispute_id = ? AND action = 'PUT_ON_HOLD' "
                             "ORDER BY seq DESC LIMIT 1", (did,)).fetchone()
        payload = json.loads(r[0]) if r and r[0] else {}
        was = payload.get("was") if "was" in payload else ("CORRECTED" if st["correction"] else None)
        if st["correction"]:                   # task 40: a correction made in the ledger during the hold counts
            was = "CORRECTED"
        if was == "CORRECTED" and not st["correction"]:
            was = None
        return was if was in ("ACCEPTED", "CORRECTED") else None

    def undo(self, did: str, mode: str, undone: list[str] | None = None) -> None:
        """Click the chosen button again. Undoing No changes needed or Changed removes the decision: the claim is
        back to no decision (a saved correction is dropped with it; task 40e: the log entry lists what was dropped,
        `undone`). Undoing On hold (task 38, audit U-02) restores the state before the hold: Changed with its saved
        correction, No changes needed, or no decision; the log says which."""
        self._claim(did)
        st = self.claim_state(did)
        if not st["status"]:
            raise ValueError("there is no decision to undo")
        label = status_words(st["status"])
        with self.con:
            if st["status"] == "ON_HOLD":
                back = self._before_hold(did, st)
                self._set(did, back, st["correction"] if back == "CORRECTED" else None, st.get("note"))
                extra = " The saved changes count as before." if back == "CORRECTED" else ""
                self._log("DECISION_UNDONE", did, mode, f"Was: {label}. Restored to: {status_words(back)}.{extra}",
                          {"was": st["status"], "restored": back, "now": back})
            else:
                extra = ""
                if st["correction"]:
                    extra = " The saved changes of this claim were undone" + (
                        ": " + "; ".join(undone) + "." if undone else ".")
                self._set(did, None, None, st.get("note"))
                self._log("DECISION_UNDONE", did, mode, f"Was: {label}.{extra}",
                          {"was": st["status"], "now": None, "undone": list(undone or [])})

    def reopen(self, did: str, mode: str) -> None:
        """Make changes (task 40e): allowed in any status; it changes nothing and writes one log record, so the log
        shows every time a reviewer unlocked the claim. A saved correction stays in force."""
        self._claim(did)
        was = self.claim_state(did)["status"]
        with self.con:
            self._log("MAKE_CHANGES", did, mode, f"Make changes chosen. Was: {status_words(was)}.",
                      {"was": was, "now": was})

    # ------------------------------------------------------------------ navigation
    def next_in_queue(self, did: str) -> str | None:
        """The next claim without a decision after `did` in queue order (wrapping round), or None."""
        q = [x["dispute_id"] for x in self.queue()]
        if not q:
            return None
        states = self.states()
        i = q.index(did) if did in q else -1
        for d in q[i + 1:] + q[: max(i, 0)]:
            if not (states.get(d) or {}).get("status"):
                return d
        return None
