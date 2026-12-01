"""Task 38 (audit T-18): the two attention codes that no test ever raised, each raised once through the real path
and checked in the output with its review type.

- RUN.AGENT.UNCERTAINTY_OVER_LIMIT (agent.py, Session.outcome_diagnostics): the model reports more doubts than
  rules.yaml agent.max_uncertainty_reports. It is also one of the hybrid group's reasons to send a claim on to Sonnet.
- REC.TEXT.REDACTION_ALTERED_DIGITS (pipeline.prepare): redaction changed a digit of the text. The default redaction
  engine never masks digits (redaction_variants.clip), so the test stands in a faulty redactor for
  `pipeline.redact`; the digit comparison, the finding, the flag and its review type are the real code.

The whole batch (`pipeline.run_batch`) runs on synthetic explanations with a fake model: no API call, no data/, the
budget ledger untouched."""

import json
import threading
from dataclasses import replace
from datetime import datetime

import anthropic
import pytest

from freight_lineitems import budget, llm_client, pipeline, screen, textprep
from freight_lineitems.config import RULES

from helpers import L, N, S, record

LIFT, FUEL = "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE"
BAD, OK = "syn#r1", "syn#r2"
READINGS = {BAD: S([N("#1", codes=[LIFT], ev="LIFTGATE")], [L("#1", label="LIFTGATE")]),
            OK: S([N("#1", codes=[FUEL], ev="FUEL SURCHARGE")], [L("#1", label="FUEL SURCHARGE")])}
MARK = {"15.37": BAD, "22.41": OK}
LIMIT = RULES["agent"]["max_uncertainty_reports"]


def _msg(content, stop):
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "content": content,
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}})


class Model:
    """A fake model routed by the amount in the claim's text. With `doubts`, the BAD claim's first turn reports
    that many doubts (report_uncertainty) before its reading is submitted."""

    def __init__(self, doubts: int = 0):
        self.doubts, self.messages, self.lock, self.turn = doubts, self, threading.Lock(), {}

    def create(self, **kw):
        blob = json.dumps(kw.get("messages"), default=str)
        did = next(d for m, d in MARK.items() if m in blob)
        with self.lock:
            t = self.turn[did] = self.turn.get(did, -1) + 1
        if did == BAD and self.doubts and t == 0:
            return _msg([{"type": "tool_use", "id": f"tu_d{k}", "name": "report_uncertainty",
                          "input": {"target_path": "numbers/#1", "reason_type": "other", "note": f"doubt {k}"}}
                         for k in range(self.doubts)], "tool_use")
        if t <= (1 if did == BAD and self.doubts else 0):
            return _msg([{"type": "tool_use", "id": f"tu{t}", "name": "submit_line_items", "input": READINGS[did]}],
                        "tool_use")
        return _msg([{"type": "text", "text": "Done."}], "end_turn")


def _records(bad_text="LIFTGATE $15.37"):
    texts = {BAD: bad_text, OK: "FUEL SURCHARGE $22.41"}
    return [replace(record(texts[d], "0", rid=d, shipment=f"S{k}", invoice=f"I{k}", pk=f"P{k}"), row_number=k + 1,
                    event_date=datetime(2022, 3, k + 1, 10)) for k, d in enumerate((BAD, OK))]


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: None)
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "read_ledger", lambda: [])
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    monkeypatch.delenv("FL_LLM_BACKEND", raising=False)
    monkeypatch.setattr(llm_client, "request_kwargs", lambda: {"model": "claude-sonnet-5-5", "max_tokens": 200})

    def go(model, records):
        monkeypatch.setattr(llm_client, "client", lambda: model)
        run_id, _ = pipeline.run_batch(records, "t38rare", 0.0, workers=1)
        out = tmp_path / run_id
        return {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
    return go


def _flag(rec, code):
    return next((f for f in rec["judgment"]["flags"] if f["code"] == code), None)


def test_t18_uncertainty_over_limit_is_raised_with_its_review_type(run):
    """T-18: the model reports one doubt more than agent.max_uncertainty_reports; the extra one is refused by the
    session, and the claim carries RUN.AGENT.UNCERTAINTY_OVER_LIMIT (attention, review type Model unsure) with the
    refused doubt listed, and goes to a person. The other claim is untouched."""
    recs = run(Model(doubts=LIMIT + 1), _records())
    f = _flag(recs[BAD], "RUN.AGENT.UNCERTAINTY_OVER_LIMIT")
    assert f is not None, [x["code"] for x in recs[BAD]["judgment"]["flags"]]
    assert f["severity"] == "attention" and f["review_type"] == "MODEL_UNSURE"
    assert f"doubt {LIMIT}" in json.dumps(f)            # the refused (last) doubt is shown
    assert recs[BAD]["facts"]["parse_status"] == "PASSED_CHECKS"
    assert recs[BAD]["judgment"]["recommendation"] == "HUMAN_REVIEW"
    assert _flag(recs[OK], "RUN.AGENT.UNCERTAINTY_OVER_LIMIT") is None


def test_t18_uncertainty_at_the_limit_raises_no_over_limit_flag(run):
    """T-18 control: exactly max_uncertainty_reports doubts are all recorded; no over-limit flag."""
    recs = run(Model(doubts=LIMIT), _records())
    assert _flag(recs[BAD], "RUN.AGENT.UNCERTAINTY_OVER_LIMIT") is None
    assert _flag(recs[BAD], "RUN.AGENT.UNCERTAINTY_REPORTED") is not None


def _faulty_redactor(real):
    def redact(t):                 # a name span that swallowed a digit group: 'X7' masked as a person
        red, n_p, n_e = real(t)
        return (red.replace("X7", "[PERSON_9]"), n_p + 1, n_e) if "X7" in red else (red, n_p, n_e)
    return redact


def test_t18_redaction_altered_digits_is_raised_in_prepare(monkeypatch):
    """T-18: pipeline.prepare compares the digits before and after redaction and adds
    REC.TEXT.REDACTION_ALTERED_DIGITS when they differ; with a redaction that keeps every digit it adds nothing."""
    rec = _records("LIFTGATE $15.37 CALL UNIT X7")[0]
    assert "REC.TEXT.REDACTION_ALTERED_DIGITS" not in [d.code for d in pipeline.prepare(rec)["pre_diags"]]
    monkeypatch.setattr(pipeline, "redact", _faulty_redactor(textprep.redact))
    prep = pipeline.prepare(rec)
    assert "X7" not in prep["redacted"]
    assert "REC.TEXT.REDACTION_ALTERED_DIGITS" in [d.code for d in prep["pre_diags"]]


def test_t18_redaction_altered_digits_reaches_the_output_with_its_review_type(run, monkeypatch):
    """T-18: through the whole batch, the claim whose redaction lost a digit carries REC.TEXT.REDACTION_ALTERED_DIGITS
    (attention, review type Inconsistent) and goes to a person, though its reading passes the checks."""
    monkeypatch.setattr(pipeline, "redact", _faulty_redactor(textprep.redact))
    recs = run(Model(), _records("LIFTGATE $15.37 CALL UNIT X7"))
    f = _flag(recs[BAD], "REC.TEXT.REDACTION_ALTERED_DIGITS")
    assert f is not None, [x["code"] for x in recs[BAD]["judgment"]["flags"]]
    assert f["severity"] == "attention" and f["review_type"] == "INCONSISTENT"
    assert recs[BAD]["facts"]["parse_status"] == "PASSED_CHECKS"
    assert recs[BAD]["judgment"]["recommendation"] == "HUMAN_REVIEW"
    assert _flag(recs[OK], "REC.TEXT.REDACTION_ALTERED_DIGITS") is None
