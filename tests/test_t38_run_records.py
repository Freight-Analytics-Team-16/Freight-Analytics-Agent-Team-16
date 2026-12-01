"""Task 38: what a group run records per claim, in the JSON output and in SQLite, and the budget stop during a run.
Synthetic claims and fake models only (tests/test_run_groups.py, tests/test_failures_e2e.py); no API call.

Guards (audit ids): A08 (the SQLite attempt of a claim sent on to Sonnet records Sonnet, joined through
final_attempt_id), F-11 b (a claim whose preparation crashed records no reading model, not Sonnet), A09 / F-14 (once the
measured cost exceeds the reservation no new model call is made; the claims left are sent to a person; the run
records the stop), the reservation refuses a negative or non-finite estimate. Task 41: the budget stop is now the
cumulative cap (tests/test_t41_budget.py); this file keeps the A08, F-11 and estimate tests."""

import json
import math
import sqlite3

import pytest

from freight_lineitems import budget, pipeline, run_groups, screen
from freight_lineitems.run_groups import Reader

from test_failures_e2e import BAD_ID, OK_OTHER, OK_SAME, _records
from test_run_groups import LOCAL, SONNET, Fake


@pytest.fixture
def go(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: {"run": "x", "cost_usd": 0})
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    for k in pipeline.BEHAVIOUR_ENV[4:]:
        monkeypatch.delenv(k, raising=False)
    kw = {"model": SONNET, "max_tokens": 200}

    def run(group, local=None, sonnet=None, est=0.0, stop=False, workers=1, room=1.0):
        monkeypatch.setattr(budget, "room_usd", lambda run_id: room)
        local, sonnet = local or Fake(LOCAL), sonnet or Fake(SONNET)
        run_id, _ = pipeline.run_batch(_records(), "t38rec", est, workers=workers, group=group,
                                       make_local=lambda: local,
                                       make_sonnet=lambda w: Reader("sonnet", sonnet, kw, w, {"model": SONNET}),
                                       stop_at_cap=stop)
        out = tmp_path / run_id
        recs = {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
        con = sqlite3.connect(out / "run.sqlite")
        models = dict(con.execute("""SELECT pr.dispute_id, pa.model_id FROM parse_run pr
                                     JOIN parse_attempt pa ON pa.attempt_id = pr.final_attempt_id"""))
        con.close()
        return recs, models, json.loads((out / "run_info.json").read_text())
    return run


def test_a08_sqlite_records_the_model_of_the_final_reading(go):
    recs, models, _ = go("hybrid", local=Fake(LOCAL, {BAD_ID: "unsure"}))
    assert recs[BAD_ID]["process"]["model_route"]["reading_model"] == SONNET
    assert models[BAD_ID] == SONNET                                   # before task 38: the local model
    assert models[OK_SAME] == models[OK_OTHER] == LOCAL


def test_f11_a_claim_whose_preparation_crashed_records_no_model(go, monkeypatch):
    real = pipeline.prepare

    def crash(rec):
        if rec.record_id == BAD_ID:
            raise ValueError("synthetic crash")
        return real(rec)
    monkeypatch.setattr(pipeline, "prepare", crash)
    recs, _, _ = go("hybrid")
    route = recs[BAD_ID]["process"]["model_route"]
    assert route["reading_model"] is None and route["sent_to_sonnet"] is True     # sent on by the rule, never read
    assert recs[OK_SAME]["process"]["model_route"]["reading_model"] == LOCAL
    recs, _, _ = go("sonnet")
    assert recs[BAD_ID]["process"]["model_route"]["reading_model"] is None


@pytest.mark.parametrize("bad", [-0.01, math.inf, math.nan])
def test_a09_the_reservation_refuses_a_negative_or_non_finite_estimate(bad):
    with pytest.raises(ValueError, match="finite number >= 0"):
        budget.reserve("t38-x", bad)
