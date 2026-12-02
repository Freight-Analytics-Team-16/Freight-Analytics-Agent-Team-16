"""Task 41: the budget stop of the test-split run (pipeline.run_batch(stop_at_cap=True), pipeline._CapGuard) and what a
claim stopped by it records. Synthetic claims and fake models only; no API call, no ledger written.

Guards (audit ids):
- N-01: the run is no longer stopped at its reservation (--est x claims), only when the cumulative spending would
  pass the cap (room = cap - ledgers - other reservations; a call starts only while measured + largest call x
  in-flight <= room); the sonnet and hybrid groups refuse an --est below 0.01; the default --est is 0.03.
- R03 / N-06, entry path: a claim the guard stops before it starts records no model, stage budget, model_calls 0.
- R03 / N-06, client path: a claim whose call is stopped part-way keeps its calls, records stage budget and the model
  it called (also when its only call was the screening call); a claim whose first call (the screening call) is
  stopped records no model and is not a screening failure (the two-thread case below). Both count in claims_stopped_by_budget, apart from the screening failures.
- R03, two threads, deterministic: the Codex probe (claim 3 passes the entry check, claim 2's call then takes the
  spending over the line, claim 3's screening call is stopped by the client guard).
"""

import json
import sys
import threading
from pathlib import Path

import pytest

from freight_lineitems import budget, pipeline, screen
from freight_lineitems.run_groups import Reader

from test_failures_e2e import MARK, _records
from test_run_groups import SONNET, Fake, _msg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import run_test_once as R  # noqa: E402

CALL = 0.00007          # one fake call: 10 input + 5 output tokens at Sonnet prices


class ScreenAware(Fake):
    """Fake answering the screening call too ("not addressed to a system"), with an optional hook per claim."""

    def __init__(self, model, fail=None, hook=None):
        super().__init__(model, fail)
        self.hook, self.screened = hook, []

    def create(self, **kw):
        did = next(d for m, d in MARK.items() if m in json.dumps(kw.get("messages"), default=str))
        if self.hook:
            self.hook(did, kw)
        if any(t.get("name") == "submit_screen_result" for t in kw.get("tools") or []):
            with self.lock:
                self.screened.append(did)
            return _msg([{"type": "tool_use", "id": "s1", "name": "submit_screen_result",
                          "input": {"addressed_to_system": False, "quote": None, "kind": "none"}}], "tool_use", self.model)
        return super().create(**kw)


@pytest.fixture
def go(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: {"run": "x", "cost_usd": 0})
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    for k in pipeline.BEHAVIOUR_ENV[4:]:
        monkeypatch.delenv(k, raising=False)
    kw = {"model": SONNET, "max_tokens": 200}

    def run(sonnet, room, est=0.03, workers=1, screening=False, stop=True):
        monkeypatch.setattr(screen, "enabled", lambda: screening)
        monkeypatch.setattr(budget, "room_usd", lambda run_id: room)
        run_id, results = pipeline.run_batch(_records(), "t41budget", est, workers=workers, group="sonnet",
                                             make_sonnet=lambda w: Reader("sonnet", sonnet, kw, w, {"model": SONNET}),
                                             stop_at_cap=stop)
        out = tmp_path / run_id
        recs = {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
        return recs, json.loads((out / "run_info.json").read_text()), results
    return run


def order():
    from freight_lineitems.records import group_explanations
    return [g[0].record_id for g in group_explanations(_records())]


def budget_diag(rec):
    return [d for d in rec["judgment"]["diagnostics"] if d["code"] == "RUN.MODEL.ERROR"
            and (d.get("evidence") or {}).get("stage") == "budget"]


def model(rec):
    return rec["process"]["model_route"]["reading_model"]


# ------------------------------------------------------------------------------------------------------ N-01
def test_n01_a_reservation_far_too_small_no_longer_stops_the_run(go):
    """The task-38 rule stopped every claim after the first when --est x claims was below one call; now only the cap
    stops (room $1)."""
    sonnet = Fake(SONNET)
    recs, info, _ = go(sonnet, room=1.0, est=0.00001)
    assert set(sonnet.requests) == set(recs) and not any(budget_diag(r) for r in recs.values())
    assert info["budget_stop"]["reached"] is False and info["budget_stop"]["room_usd"] == 1.0
    assert info["budget_stop"]["rule"] == "cumulative cap (task 41)"


def test_n01_the_cap_stops_new_calls_with_a_margin_for_the_calls_in_flight(go):
    """Room $0.0001: the first claim's call ($0.00007) passes (0 + 0 <= room); then measured 0.00007 + largest 0.00007
    x 1 in flight = 0.00014 > room, so the other two are stopped before they start."""
    sonnet = Fake(SONNET)
    first, *rest = order()
    recs, info, results = go(sonnet, room=0.0001)
    assert set(sonnet.requests) == {first}
    for d in rest:
        (bd,) = budget_diag(recs[d])
        assert bd["evidence"]["model_calls"] == 0 and model(recs[d]) is None          # R03: no model
        assert recs[d]["judgment"]["recommendation"] != "PASSED_CHECKS"
    assert model(recs[first]) == SONNET
    f = info["budget_stop"]
    assert f["reached"] is True and f["largest_call_usd"] == pytest.approx(CALL) and f["in_flight"] == 1
    assert f["measured_usd"] == pytest.approx(CALL) and f["claims_stopped"] == []      # stopped at the entry check
    c = R.claim_counts(results)
    assert (c["claims_stopped_by_budget"], c["claims_stopped_by_budget_before_any_call"],
            c["claims_stopped_by_budget_part_way"], c["claims_with_screening_failed"]) == (2, 2, 0, 0)


def test_n01_the_margin_counts_every_worker(go):
    """Room $0.0002 with 3 workers: after the first claim, 0.00007 + 0.00007 x 3 = 0.00028 > room: stopped; with one
    worker 0.00014 <= room and the second claim is read."""
    recs, info, _ = go(Fake(SONNET), room=0.0002, workers=3)
    assert info["budget_stop"]["in_flight"] == 3 and sum(bool(budget_diag(r)) for r in recs.values()) == 2
    recs, _, _ = go(Fake(SONNET), room=0.0002, workers=1)
    assert sum(bool(budget_diag(r)) for r in recs.values()) == 1


def test_n01_off_nothing_is_stopped(go):
    sonnet = Fake(SONNET)
    recs, info, _ = go(sonnet, room=0.0, stop=False)
    assert set(sonnet.requests) == set(recs) and "budget_stop" not in info


@pytest.mark.parametrize("group,est,refused", [("sonnet", 0.009, True), ("hybrid", 0.0, True), ("sonnet", 0.01, False),
                                               ("hybrid", 0.03, False), ("local", 0.0, False)])
def test_n01_the_sonnet_and_hybrid_groups_refuse_an_estimate_below_one_cent(group, est, refused):
    p = R.estimate_problems(group, est)
    assert bool(p) is refused
    if refused:
        assert p[0].startswith(f"--est {est} is below 0.01")


def test_n01_the_estimate_is_refused_before_anything_is_read(monkeypatch, capsys):
    import final_check as F
    monkeypatch.setattr(R, "refusals", lambda *a: [])
    monkeypatch.setattr(F, "load_split", lambda *a: pytest.fail("the test split was read"))
    with pytest.raises(SystemExit, match="--est 0.001 is below 0.01"):
        R.main(["--owner-allows-held-out-split", "--group", "sonnet", "--half", "1", "--est", "0.001"],
               make_sonnet=lambda w: None)
    R.main(["--check", "--group", "hybrid", "--half", "2", "--est", "0"])
    assert "--est 0.0 is below 0.01" in capsys.readouterr().out


def test_n01_the_default_estimate_is_three_cents():
    import argparse
    seen = {}
    real = argparse.ArgumentParser.parse_args

    def grab(self, argv=None, ns=None):
        a = real(self, argv, ns)
        seen["est"] = a.est
        raise SystemExit(0)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(argparse.ArgumentParser, "parse_args", grab)
        with pytest.raises(SystemExit):
            R.main(["--check"])
    assert seen["est"] == 0.03 and R.EST_MIN == 0.01


def test_n01_room_is_the_cap_minus_the_ledgers_minus_other_reservations(monkeypatch):
    monkeypatch.setattr(budget, "spent_usd", lambda: 117.65)
    monkeypatch.setattr(budget, "_read_res", lambda: {"this-run": 5.7, "other-run": 1.0})
    assert budget.room_usd("this-run", cap=140.0) == pytest.approx(21.35)
    monkeypatch.setattr(budget, "CAP_USD", 145.0)
    assert budget.room_usd("this-run") == pytest.approx(26.35)


# ------------------------------------------------------------------------------------------------------ R03 / N-06
def test_r03_a_claim_stopped_part_way_keeps_its_call_and_the_model_it_called(go):
    """Client path: the first claim asks a doubt first (call 1, $0.00007), then its reading call would start with
    0.00007 + 0.00007 > room 0.0001: the client guard stops it. It made one call: stage budget, model Sonnet."""
    first, *rest = order()
    sonnet = Fake(SONNET, {first: "unsure"})
    recs, info, results = go(sonnet, room=0.0001)
    (bd,) = budget_diag(recs[first])
    assert bd["evidence"]["error"] == "BudgetCapReached" and bd["evidence"]["calls_before_error"] == 1
    assert "model_calls" not in bd["evidence"] and model(recs[first]) == SONNET
    assert len(sonnet.requests[first]) == 1 and info["budget_stop"]["claims_stopped"] == [first]
    for d in rest:
        assert model(recs[d]) is None and budget_diag(recs[d])[0]["evidence"]["model_calls"] == 0
    c = R.claim_counts(results)
    assert (c["claims_stopped_by_budget"], c["claims_stopped_by_budget_before_any_call"],
            c["claims_stopped_by_budget_part_way"]) == (3, 2, 1)


def test_r03_a_claim_whose_screening_ran_and_whose_reading_was_stopped(go):
    """Client path after the screening: room $0.0001, screening on. Claim 1's screening call passes (0 <= room); its
    reading call would start with 0.00007 + 0.00007 > room and is stopped. One call made (the screening): stage
    budget, model Sonnet, no RUN.SCREEN.FAILED (the screening answered); the other two are stopped at entry."""
    first, *rest = order()
    sonnet = ScreenAware(SONNET)
    recs, info, results = go(sonnet, room=0.0001, screening=True)
    assert sonnet.screened == [first] and sonnet.requests == {}
    (bd,) = budget_diag(recs[first])
    assert bd["evidence"]["calls_before_error"] == 0 and model(recs[first]) == SONNET
    for r in recs.values():
        assert not any(f["code"] == "RUN.SCREEN.FAILED" for f in r["judgment"]["flags"])
    for d in rest:
        assert model(recs[d]) is None
    c = R.claim_counts(results)
    assert (c["claims_with_screening_failed"], c["claims_stopped_by_budget_before_any_call"],
            c["claims_stopped_by_budget_part_way"]) == (0, 2, 1)


def test_r03_two_workers_deterministic(go, monkeypatch):
    """The Codex probe (recheck/budget_race_probe.py), with events fixing the order. Screening on, two workers, room
    $0.0003. Claim 1 alone: screening + reading = $0.00014. Then claims 2 and 3 in two threads:
    - claim 3 passes the entry check (0.00014 + 0.00007 x 2 = 0.00028 <= room) and waits;
    - claim 2's screening call (passed the guard before) returns: measured 0.00021 + 0.00014 = 0.00035 > room;
    - claim 3's screening call is stopped by the client guard (no call made); claim 2's reading call is stopped too
      (one call made: its screening).
    Before task 41: claim 3 recorded Sonnet, a screening failure and 0 claims stopped by the budget."""
    c1, c2, c3 = order()
    c3_entered, c2_booked = threading.Event(), threading.Event()

    def hook(did, kw):
        if did == c2 and any(t.get("name") == "submit_screen_result" for t in kw.get("tools") or []):
            assert c3_entered.wait(10), "claim 3 never reached its entry check"

    class Ordered(pipeline._CapGuard):
        def spent(self):
            r = super().spent()
            if getattr(self._tl, "claim", None) == c3 and not c3_entered.is_set():
                c3_entered.set()                  # the entry check of claim 3: passed, then wait for claim 2's cost
                for _ in range(1000):
                    if self.book.cost() > 0.00014 + 1e-9:
                        c2_booked.set()
                        break
                    threading.Event().wait(0.01)
            return r
    monkeypatch.setattr(pipeline, "_CapGuard", Ordered)
    sonnet = ScreenAware(SONNET, hook=hook)
    recs, info, results = go(sonnet, room=0.0003, workers=2, screening=True)
    assert c3_entered.is_set() and c2_booked.is_set()
    assert model(recs[c1]) == SONNET and not budget_diag(recs[c1])
    (b3,) = budget_diag(recs[c3])
    assert b3["evidence"]["model_calls"] == 0 and model(recs[c3]) is None and c3 not in sonnet.screened
    assert not any(f["code"] == "RUN.SCREEN.FAILED" for r in recs.values() for f in r["judgment"]["flags"])
    (b2,) = budget_diag(recs[c2])
    assert "model_calls" not in b2["evidence"] and model(recs[c2]) == SONNET and sonnet.screened.count(c2) == 1
    assert sorted(info["budget_stop"]["claims_stopped"]) == sorted([c2, c3])
    c = R.claim_counts(results)
    assert (c["claims_stopped_by_budget"], c["claims_stopped_by_budget_before_any_call"],
            c["claims_stopped_by_budget_part_way"], c["claims_with_screening_failed"]) == (2, 1, 1, 0)


def test_t50_reserve_reads_the_cap_when_it_is_called(monkeypatch, tmp_path):
    """Task 50 (audit R-09, Fable's mutant T21): budget.reserve without a cap argument uses budget.CAP_USD as it is at
    the call, not as it was when the module was imported. Synthetic ledger and reservation file under tmp_path."""
    monkeypatch.setattr(budget, "RESERVATIONS", tmp_path / "budget_reservations.json")
    monkeypatch.setattr(budget, "read_ledger", lambda: [{"cost_usd": 100.0}])
    monkeypatch.setattr(budget, "CAP_USD", 100.5)
    ok, why = budget.reserve("syn-1", 1.0)
    assert not ok and "vs cap $100.50" in why
    monkeypatch.setattr(budget, "CAP_USD", 180.0)
    ok, why = budget.reserve("syn-1", 1.0)
    assert ok and "vs cap $180.00" in why
    assert budget.room_usd("syn-2") == pytest.approx(79.0)
