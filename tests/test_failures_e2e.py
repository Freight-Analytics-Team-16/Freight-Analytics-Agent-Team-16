"""Task 30 section 9: every kind of failure ends at a person, never disappears. Each test runs the whole batch
(`pipeline.run_batch`) on three synthetic explanations with a fake model: the failing one and a good one on the same
shipment, and a good one on another shipment. No API call, no real data, the budget ledger is not touched.

For each failure: the explanation is in the database and in the output; it carries a flag a person must look at; its
recommendation is HUMAN_REVIEW, never PASSED_CHECKS; without a reading its shipment is incomplete; the other two
explanations are as if nothing happened. Section 9 (b): a run that stores fewer records than came in fails."""

import json
import sqlite3
import threading
from dataclasses import replace
from datetime import datetime

import anthropic
import httpx
import pytest

from freight_lineitems import budget, db, llm_client, pipeline, screen

from helpers import L, N, S, record

LIFT, FUEL = "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE"
BAD_ID, OK_SAME, OK_OTHER = "syn#f1", "syn#f2", "syn#f3"
TEXTS = {BAD_ID: "LIFTGATE $15.37", OK_SAME: "FUEL SURCHARGE $22.41", OK_OTHER: "LIFTGATE $31.59"}
READINGS = {BAD_ID: S([N("#1", codes=[LIFT], ev="LIFTGATE")], [L("#1", label="LIFTGATE")]),
            OK_SAME: S([N("#1", codes=[FUEL], ev="FUEL SURCHARGE")], [L("#1", label="FUEL SURCHARGE")]),
            OK_OTHER: S([N("#1", codes=[LIFT], ev="LIFTGATE")], [L("#1", label="LIFTGATE")])}
MARK = {"15.37": BAD_ID, "22.41": OK_SAME, "31.59": OK_OTHER}     # amounts survive redaction; words may not


def _msg(content, stop):
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "content": content,
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}})


class Router:
    """A fake model: every request is routed by the marker word of its explanation. Good explanations get their
    reading; the failing one gets `mode`."""

    def __init__(self, mode: str):
        self.mode, self.messages, self.n, self.lock = mode, self, 0, threading.Lock()

    def create(self, **kw):
        with self.lock:
            self.n += 1
            n = self.n
        blob = json.dumps(kw.get("messages"), default=str)
        did = next(d for m, d in MARK.items() if m in blob)
        mine = did == BAD_ID
        if mine and self.mode == "error":
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid/v1/messages"))
        if mine and self.mode == "refusal":
            return _msg([{"type": "text", "text": "I cannot help with that."}], "refusal")
        if mine and self.mode == "truncated":
            return _msg([{"type": "text", "text": "Reading the text and"}], "max_tokens")
        if mine and self.mode == "never":
            return _msg([{"type": "text", "text": "Done."}], "end_turn")
        if '"tool_result"' in blob and not (mine and self.mode == "bad"):
            return _msg([{"type": "text", "text": "Done."}], "end_turn")
        reading = READINGS[did]
        if mine and self.mode == "bad":            # the evidence phrase is not in the text: every attempt fails
            reading = S([N("#1", codes=[LIFT], ev="NOT IN THE TEXT")], [L("#1", label="LIFTGATE")])
        return _msg([{"type": "tool_use", "id": f"tu{n}", "name": "submit_line_items", "input": reading}], "tool_use")


def _records():
    out = []
    for k, (did, sid) in enumerate(((BAD_ID, "S1"), (OK_SAME, "S1"), (OK_OTHER, "S2"))):
        r = record(TEXTS[did], "0", rid=did, shipment=sid, invoice="I" + sid, pk=f"P{k}")
        out.append(replace(r, row_number=k + 1, event_date=datetime(2022, 3, k + 1, 10)))
    return out


@pytest.fixture
def harness(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: None)
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "read_ledger", lambda: [])
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    monkeypatch.setattr(llm_client, "request_kwargs", lambda: {"model": "claude-sonnet-5-5", "max_tokens": 200})

    def run(mode: str):
        monkeypatch.setattr(llm_client, "client", lambda: Router(mode))
        run_id, _ = pipeline.run_batch(_records(), "t30fail", 0.0, workers=2)
        out = tmp_path / run_id
        recs = {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
        ships = {s["shipment_key"]: s for s in map(json.loads, (out / "shipments.jsonl").read_text().splitlines())}
        con = sqlite3.connect(out / "run.sqlite")
        stored = {d: (rec, ps) for d, rec, ps in con.execute("SELECT dispute_id, recommendation, parse_state FROM dispute_assessment")}
        codes = {}
        for d, c, sev in con.execute("SELECT dispute_id, code, severity FROM flag"):
            codes.setdefault(d, {})[c] = sev
        con.close()
        info = json.loads((out / "run_info.json").read_text())
        return recs, ships, stored, codes, info
    return run


def _check(res, code, no_reading=True):
    recs, ships, stored, codes, info = res
    bad = recs[BAD_ID]
    assert code in {f["code"] for f in bad["judgment"]["flags"] if f["severity"] == "attention"}
    assert bad["judgment"]["recommendation"] == "HUMAN_REVIEW" and stored[BAD_ID][0] == "HUMAN_REVIEW"
    assert codes[BAD_ID].get(code) == "ATTENTION"
    assert bad["judgment"]["parse_state"] == ("NO_READING" if no_reading else "PARSED_FLAGGED")
    assert stored[BAD_ID][1] == bad["judgment"]["parse_state"]
    assert ships["S1"]["complete"] is (not no_reading)
    for ok in (OK_SAME, OK_OTHER):                       # the other explanations are untouched
        assert recs[ok]["judgment"]["recommendation"] == "PASSED_CHECKS" and stored[ok] == ("PASSED_CHECKS", "PARSED")
    assert ships["S2"]["complete"] and ships["S2"]["default_change"] == "31.59"
    assert ships["S1"]["default_change"] == ("22.41" if no_reading else "37.78")
    c = info["counts"]
    assert (c["claims_in"], c["claims_stored"], c["shipments_in"], c["shipments_stored"], c["ok"]) == (3, 3, 2, 2, True)


def test_model_error(harness):
    _check(harness("error"), "RUN.MODEL.ERROR")


def test_model_refusal(harness):
    _check(harness("refusal"), "RUN.MODEL.REFUSAL")


def test_output_truncated(harness):
    _check(harness("truncated"), "RUN.MODEL.TRUNCATED")


def test_model_never_submits(harness):
    _check(harness("never"), "RUN.SUBMIT.NONE")


def test_last_submission_still_fails_the_checks(harness):
    _check(harness("bad"), "RUN.SUBMIT.FAILED_CHECKS")


def test_screening_fails(harness, monkeypatch):
    monkeypatch.setattr(screen, "enabled", lambda: True)

    def fake_screen(text, cl, kw, book):
        if "15.37" in text:
            raise RuntimeError("screening service down")
        return {"result": {"addressed_to_system": False, "quote": None, "kind": None}, "quote_found": None,
                "calls": [], "error": None}
    monkeypatch.setattr(screen, "screen", fake_screen)
    _check(harness("ok"), "RUN.SCREEN.FAILED", no_reading=False)     # the reading itself is fine; a person checks


def test_exception_while_processing_one_record(harness, monkeypatch):
    real = pipeline.run_model

    def boom(prep, *a, **k):
        if prep["rec"].record_id == BAD_ID:
            raise KeyError("synthetic crash")
        return real(prep, *a, **k)
    monkeypatch.setattr(pipeline, "run_model", boom)
    _check(harness("ok"), "RUN.MODEL.ERROR")


def test_exception_while_preparing_one_record(harness, monkeypatch):
    real = pipeline.prepare

    def boom(rec):
        if rec.record_id == BAD_ID:
            raise ValueError("synthetic crash in preparation")
        return real(rec)
    monkeypatch.setattr(pipeline, "prepare", boom)
    res = harness("ok")
    _check(res, "RUN.MODEL.ERROR")
    ev = next(f for f in res[0][BAD_ID]["judgment"]["flags"] if f["code"] == "RUN.MODEL.ERROR")["evidence"]
    assert any(e.get("stage") == "prepare" for e in ev) and res[0][BAD_ID]["facts"]["text_redacted"] == ""


def test_writing_one_record_to_the_database_fails(harness, monkeypatch):
    real = db._ins

    def flaky(con, table, row):
        if table == "number_reading" and BAD_ID in str(row.get("attempt_id")):
            raise sqlite3.IntegrityError("synthetic write failure")
        return real(con, table, row)
    monkeypatch.setattr(db, "_ins", flaky)
    res = harness("ok")
    _check(res, "RUN.MODEL.ERROR")
    recs, *_ , info = res
    assert recs[BAD_ID]["facts"]["parse_status"] == "WRITE_FAILED" and info["counts"]["stored_after_write_failure"] == [BAD_ID]
    ev = next(f for f in recs[BAD_ID]["judgment"]["flags"] if f["code"] == "RUN.MODEL.ERROR")["evidence"]
    assert any(e.get("stage") == "database write" for e in ev)


def test_a_run_that_stores_fewer_records_than_came_in_fails(harness, monkeypatch):
    real = db.write_run

    def drop_one(con, run_id, *a, **k):
        out = real(con, run_id, *a, **k)
        con.execute("DELETE FROM dispute_assessment WHERE dispute_id = ?", (OK_OTHER,))
        return out
    monkeypatch.setattr(db, "write_run", drop_one)
    with pytest.raises(pipeline.CountCheckFailed, match=r"2 of 3 claims.*syn#f3"):
        harness("ok")


def test_count_check_lists_what_is_missing():
    recs = _records()
    c = pipeline.count_check(recs, {"claims": {BAD_ID, OK_SAME}, "shipments": {"S1"}})
    assert c == {"claims_in": 3, "claims_stored": 2, "shipments_in": 2, "shipments_stored": 1,
                 "missing_claims": [OK_OTHER], "missing_shipments": ["S2"], "stored_after_write_failure": [], "ok": False}
    with pytest.raises(pipeline.CountCheckFailed):
        pipeline.assert_counts(c, "r")
