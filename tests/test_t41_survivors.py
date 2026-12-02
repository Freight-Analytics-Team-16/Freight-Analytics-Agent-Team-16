"""Task 41 mutation round: tests for the mutations of the task-41 code that the suite let through (ids T41-02, 04,
06, 07, 08, 10, 12, 15, 17, 18, 20, 26, 40, 51, 53, 61, 62, 65 of the report's mutation table; guards N-01, R03 /
N-06, N-07, R04, R01, N-03). Synthetic data and fake clients only; no model call, no ledger written."""

import threading

import anthropic
import pytest

from freight_lineitems import pipeline

SONNET = "claude-sonnet-5-5"


class Book:
    """A stand-in for budget.UsageBook: the measured cost is set by the test."""

    def __init__(self, cost=0.0):
        self.c = cost

    def cost(self):
        return self.c


def _resp(input_tokens, output_tokens, model=SONNET):
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": model, "stop_reason": "end_turn",
        "stop_sequence": None, "content": [{"type": "text", "text": "ok"}],
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens, "cache_read_input_tokens": 0,
                  "cache_creation_input_tokens": 0}})


class Client:
    """Answers each create() with the next of the given responses."""

    def __init__(self, resps):
        self.resps, self.messages = list(resps), self

    def create(self, **kw):
        return self.resps.pop(0)


# ------------------------------------------------------------------------------------------------ _CapGuard
def test_t41_a_call_starts_while_measured_plus_margin_equals_the_room():
    """The documented rule: a new call starts only while measured + margin <= room (equality still starts)."""
    g = pipeline._CapGuard(Book(0.5), room=1.0, in_flight=2)
    g.largest = 0.25
    assert g.margin() == 0.5 and g.spent() is False
    g.largest = 0.26
    assert g.spent() is True


def test_t41_the_margin_is_the_largest_call_not_the_last():
    """Two calls, the second cheaper: the margin stays at the first (largest) call."""
    g = pipeline._CapGuard(Book(0.0), room=100.0, in_flight=1)
    cl = g.wrap(Client([_resp(1000, 1000), _resp(10, 5)]))
    g.begin("c1")
    cl.messages.create(model=SONNET)
    big = g.largest
    cl.messages.create(model=SONNET)
    assert big > 0 and g.largest == big and g.calls_here() == 2


def test_t41_in_flight_is_at_least_one():
    g = pipeline._CapGuard(Book(0.0), room=1.0, in_flight=0)
    g.largest = 2.0
    assert g.in_flight == 1 and g.margin() == 2.0 and g.spent() is True


def test_t41_begin_resets_the_count_and_the_stop_for_each_claim():
    g = pipeline._CapGuard(Book(0.0), room=100.0, in_flight=1)
    cl = g.wrap(Client([_resp(10, 5)]))
    g.begin("c1")
    cl.messages.create(model=SONNET)
    g.stop()
    assert (g.calls_here(), g.stopped_here()) == (1, True)
    g.begin("c2")
    assert (g.calls_here(), g.stopped_here()) == (0, False)


def test_t41_a_claim_stopped_twice_is_listed_once_and_each_stop_is_counted():
    g = pipeline._CapGuard(Book(5.0), room=1.0, in_flight=1)
    cl = g.wrap(Client([]))
    g.begin("c1")
    for _ in range(2):
        with pytest.raises(pipeline.BudgetCapReached):
            cl.messages.create(model=SONNET)
    f = g.facts()
    assert f["claims_stopped"] == ["c1"] and f["calls_stopped"] == 2 and f["reached"] is True


def test_t41_the_per_thread_counts_are_per_thread():
    g = pipeline._CapGuard(Book(0.0), room=100.0, in_flight=2)
    cl = g.wrap(Client([_resp(10, 5)]))
    g.begin("c1")
    cl.messages.create(model=SONNET)
    seen = {}

    def other():
        g.begin("c2")
        seen["calls"] = g.calls_here()
    t = threading.Thread(target=other)
    t.start()
    t.join()
    assert seen["calls"] == 0 and g.calls_here() == 1


# ------------------------------------------------------------------------------------------------ one(), run level
from test_run_groups import SONNET as GROUP_SONNET, Fake  # noqa: E402
from test_t41_budget import R, budget_diag, go, model, order  # noqa: E402,F401  (go: the fixture)


class EntryPasses(pipeline._CapGuard):
    """The entry check of each claim passes, every model call is then stopped (deterministic, one thread)."""

    def begin(self, claim_id):
        super().begin(claim_id)
        self._tl.checks = 0

    def spent(self):
        n = getattr(self._tl, "checks", None)
        if n is None:                         # facts(), from the main thread
            return super().spent()
        self._tl.checks = n + 1
        return n >= 1                         # the entry check passes, every call is stopped


def test_t41_a_claim_that_passed_the_entry_check_and_whose_first_call_is_stopped_called_no_model(go, monkeypatch):
    """Screening off. Each claim passes the entry check, then its first (reading) call is stopped by the client
    guard: no call was made, so each records stage budget, model_calls 0 and no reading model, and counts as stopped
    before any call (one()'s check `stopped_here() and calls_here() == 0`)."""
    monkeypatch.setattr(pipeline, "_CapGuard", EntryPasses)
    sonnet = Fake(GROUP_SONNET)
    recs, info, results = go(sonnet, room=1.0)
    assert sonnet.requests == {}
    for d in order():
        (bd,) = budget_diag(recs[d])
        assert bd["evidence"]["model_calls"] == 0 and model(recs[d]) is None
    assert sorted(info["budget_stop"]["claims_stopped"]) == sorted(order())
    c = R.claim_counts(results)
    assert (c["claims_stopped_by_budget"], c["claims_stopped_by_budget_before_any_call"],
            c["claims_stopped_by_budget_part_way"]) == (3, 3, 0)


def test_t41_a_screening_call_stopped_by_the_budget_ends_the_claim_there(go, monkeypatch):
    """Screening on: each claim's screening call is stopped. The claim is a budget stop at once (no reading call is
    tried, so one stopped call per claim) and never a screening failure."""
    from test_t41_budget import ScreenAware
    monkeypatch.setattr(pipeline, "_CapGuard", EntryPasses)
    sonnet = ScreenAware(GROUP_SONNET)
    recs, info, results = go(sonnet, room=1.0, screening=True)
    assert sonnet.screened == [] and sonnet.requests == {}
    assert info["budget_stop"]["calls_stopped"] == 3
    for d in order():
        (bd,) = budget_diag(recs[d])
        assert bd["evidence"]["model_calls"] == 0 and model(recs[d]) is None
        assert not any(f["code"] == "RUN.SCREEN.FAILED" for f in recs[d]["judgment"]["flags"])
    c = R.claim_counts(results)
    assert (c["claims_with_screening_failed"], c["claims_stopped_by_budget_before_any_call"]) == (0, 3)


def test_t41_the_hybrid_margin_counts_the_sonnet_workers(monkeypatch, tmp_path):
    """Hybrid: the local reader has 1 slot, Sonnet 4 workers. Claims sent on to Sonnet run 4 at once, so in_flight
    is max(local slots, Sonnet workers) = 4."""
    from freight_lineitems import budget, run_groups, screen
    from freight_lineitems.run_groups import Reader
    from test_failures_e2e import _records
    from test_run_groups import LOCAL
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: None)
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "room_usd", lambda run_id: 1.0)
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setattr(run_groups, "local_entry", lambda: {"parallel": 1})
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    for k in pipeline.BEHAVIOUR_ENV[4:]:
        monkeypatch.delenv(k, raising=False)
    kw = {"model": GROUP_SONNET, "max_tokens": 200}
    run_id, _ = pipeline.run_batch(_records(), "t41hybrid", 0.03, workers=4, group="hybrid",
                                   make_local=lambda: Fake(LOCAL),
                                   make_sonnet=lambda w: Reader("sonnet", Fake(GROUP_SONNET), kw, w, {"model": GROUP_SONNET}),
                                   stop_at_cap=True)
    import json
    info = json.loads((tmp_path / run_id / "run_info.json").read_text())
    assert info["budget_stop"]["in_flight"] == 4


def test_t41_a_claim_stopped_in_its_second_screening_call_records_the_call_it_made(go, monkeypatch):
    """Screening on; the first screening call answers without the tool (the screening asks again), the second is
    stopped. One call was made: model_calls 1, so the claim has a reading model and counts as stopped part-way."""
    from test_run_groups import _msg
    from test_t41_budget import ScreenAware

    class SecondCallStopped(EntryPasses):
        def spent(self):
            n = getattr(self._tl, "checks", None)
            if n is None:
                return pipeline._CapGuard.spent(self)
            self._tl.checks = n + 1
            return n >= 2                         # the entry check and the first call pass

    class NoToolFirst(ScreenAware):
        def create(self, **kw):
            if any(t.get("name") == "submit_screen_result" for t in kw.get("tools") or []):
                return _msg([{"type": "text", "text": "thinking"}], "end_turn", self.model)
            return super().create(**kw)
    monkeypatch.setattr(pipeline, "_CapGuard", SecondCallStopped)
    recs, info, results = go(NoToolFirst(GROUP_SONNET), room=1.0, screening=True)
    for d in order():
        (bd,) = budget_diag(recs[d])
        assert bd["evidence"]["model_calls"] == 1 and model(recs[d]) == GROUP_SONNET
    c = R.claim_counts(results)
    assert (c["claims_stopped_by_budget_before_any_call"], c["claims_stopped_by_budget_part_way"]) == (0, 3)


def test_t41_a_budget_stop_raised_out_of_the_reading_is_a_budget_stop(go, monkeypatch):
    """Defensive path of one(): run_agent catches its own errors today, but a BudgetCapReached that reaches one()
    from run_model is still recorded as a budget stop (stage budget), not as a plain model error."""
    def stopped(*a, **k):
        raise pipeline.BudgetCapReached("synthetic")
    monkeypatch.setattr(pipeline, "run_model", stopped)
    recs, info, results = go(Fake(GROUP_SONNET), room=1.0)
    for d in order():
        (bd,) = budget_diag(recs[d])
        assert bd["evidence"]["error"] == "BudgetCapReached" and bd["evidence"]["model_calls"] == 0
    assert R.claim_counts(results)["claims_stopped_by_budget"] == 3


# ------------------------------------------------------------------------------------------------ llm_client N-07
def test_t41_a_name_that_starts_with_export_is_not_cut(tmp_path, monkeypatch):
    """`export NAME=` names NAME; a name that merely begins with the letters `export` (lower case, as the prefix
    check compares) keeps its full name."""
    from freight_lineitems import llm_client
    env = tmp_path / ".env"
    env.write_text("exporter_url=1\nexport\tFL_X=2\nexport=3\n")
    monkeypatch.setattr(llm_client, "DOTENV", env)
    assert [k for k, _ in llm_client._dotenv_items()] == ["exporter_url", "FL_X", "export"]


# ------------------------------------------------------------------------------------------------ manifests R04
def _manifest(**kw):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scratch" / "final"))
    import manifests as MF
    m = {"run_id": "run-syn", "frozen_commit": "a" * 40, "head": "b" * 40, "rules_version": "rules-syn",
         "sha256": {f: "c" * 64 for f in MF.SHA_FIELDS}, "n_claims": 3, "n_claims_in_half": 3, "n_shipments": 2,
         "budget": {"cap_usd": 180.0}}
    return MF, {**m, **kw}


@pytest.mark.parametrize("field", ["frozen_commit", "head"])
def test_t41_a_commit_id_longer_than_40_digits_is_refused(field):
    MF, m = _manifest()
    assert MF.identity_problems(m) == []
    MF, m = _manifest(**{field: "a" * 41})
    assert MF.identity_problems(m) == [f"{field} is not a 40-digit commit id ({'a' * 41!r})"]


# ------------------------------------------------------------------------------------------------ manifests check 7
def _six_runs(tmp_path, monkeypatch):
    """Six synthetic runs (three groups x two halves: half 1 = claims c1, c2 in shipments s1, s2; half 2 = claim c3
    in s3), their manifests, the key and the pack; manifests.check passes on them."""
    import hashlib
    import json
    import freight_lineitems.config as cfg
    MF, base = _manifest()
    import run_test_once as RT
    monkeypatch.setattr(cfg, "RUNS_DIR", tmp_path)
    halves = {1: [("c1", "s1"), ("c2", "s2")], 2: [("c3", "s3")]}
    out = {g: {} for g in MF.GROUPS}
    for g in MF.GROUPS:
        for h, claims in halves.items():
            rd = tmp_path / f"run-{g}-{h}"
            rd.mkdir()
            (rd / "records.jsonl").write_text("".join(json.dumps(
                {"record_id": c, "facts": {"source": {"shipment_key": s}, "number_table": {"numbers": [], "unrecognized": []}},
                 "process": {"model_route": {"group": g}}})
                + "\n" for c, s in claims))
            (rd / "shipments.jsonl").write_text("".join(json.dumps({"shipment_key": s}) + "\n" for _, s in claims))
            sha = {f: hashlib.sha256((rd / f).read_bytes()).hexdigest() for f in ("records.jsonl", "shipments.jsonl")}
            out[g][h] = {**base, "group": g, "half": h, "run_id": rd.name, "n_claims": len(claims),
                         "n_claims_in_half": len(claims), "n_shipments": len(claims),
                         "sha256": {**base["sha256"], **sha, "half_shipment_ids": RT.half_ids_sha(s for _, s in claims)}}
    key = {f"I{c}": {"explanation": c, "rows": []} for c in ("c1", "c2", "c3")}
    pack = [{"item_id": i, "numbers": []} for i in key]
    assert MF.check(out, key, pack) == []
    return MF, out, key, pack


def test_t41_check_7_n_claims_in_half_is_compared_with_the_run(tmp_path, monkeypatch):
    """All three groups of half 1 state n_claims_in_half 3 (so check 5 passes); each run of half 1 has 2 claims."""
    MF, out, key, pack = _six_runs(tmp_path, monkeypatch)
    for g in MF.GROUPS:
        out[g][1]["n_claims_in_half"] = 3
    p = MF.check(out, key, pack)
    assert len(p) == 3 and all("the manifest states n_claims_in_half 3, the run has 2 claims" in x for x in p), p


def test_t41_check_7_the_rows_of_shipments_jsonl_are_compared(tmp_path, monkeypatch):
    """shipments.jsonl of one run holds one row more than the shipments of its claims (its SHA-256 recorded)."""
    import hashlib
    MF, out, key, pack = _six_runs(tmp_path, monkeypatch)
    m = out["local"][2]
    f = tmp_path / m["run_id"] / "shipments.jsonl"
    f.write_text(f.read_text() + '{"shipment_key": "s9"}\n')
    m["sha256"]["shipments.jsonl"] = hashlib.sha256(f.read_bytes()).hexdigest()
    p = MF.check(out, key, pack)
    assert p == [f"run {m['run_id']} (local half 2): the manifest states n_shipments 1, the run has 1 shipments in its "
                 "claims and 2 in shipments.jsonl"], p


def test_t41_verify_checks_the_pack_it_is_given(tmp_path, monkeypatch):
    """verify(key, pack): a pack one item short of the key is refused (check 10 runs on the pack verify was given)."""
    import run_test_once as RT
    from freight_lineitems.config import RULES
    MF, out, key, pack = _six_runs(tmp_path, monkeypatch)
    for g in MF.GROUPS:
        for h in MF.HALVES:
            out[g][h]["rules_version"] = RULES["version"]
    monkeypatch.setattr(MF, "load", lambda: out)
    monkeypatch.setattr(RT, "frozen_commit", lambda: "a" * 40)
    assert MF.verify(key, pack) is out
    with pytest.raises(MF.ManifestError, match="the annotation pack and the key differ: 0 items only in the pack"):
        MF.verify(key, pack[1:])


def _bound(tmp_path, monkeypatch):
    """The six synthetic runs as the committed six (load, the frozen commit and the run-id lookup patched)."""
    import run_test_once as RT
    from freight_lineitems.config import RULES
    MF, out, key, pack = _six_runs(tmp_path, monkeypatch)
    for g in MF.GROUPS:
        for h in MF.HALVES:
            out[g][h]["rules_version"] = RULES["version"]
    monkeypatch.setattr(MF, "load", lambda: out)
    monkeypatch.setattr(MF, "_ids", lambda runs: list(runs))
    monkeypatch.setattr(RT, "frozen_commit", lambda: "a" * 40)
    return MF, out, key, pack


def _work(tmp_path, key, pack):
    import json
    w = tmp_path / "work"
    (w / "pack").mkdir(parents=True)
    (w / "key.json").write_text(json.dumps({"split": "test", "items": key}))
    (w / "pack" / "items.jsonl").write_text("".join(json.dumps(it) + "\n" for it in pack))
    return w


def test_t41_bind_refuses_a_pack_that_is_not_the_key(tmp_path, monkeypatch):
    """disagreements.bind passes the work folder's pack to manifests.verify: a pack one item short is refused."""
    import argparse
    import disagreements as D
    MF, out, key, pack = _bound(tmp_path, monkeypatch)
    ns = lambda w: argparse.Namespace(work=w, cmd="group", run="run-sonnet-1,run-sonnet-2", group_run=None)  # noqa: E731
    D.bind(ns(_work(tmp_path / "full", key, pack)))
    with pytest.raises(MF.ManifestError, match="the annotation pack and the key differ: 0 items only in the pack"):
        D.bind(ns(_work(tmp_path / "short", key, pack[1:])))


def test_t41_manifest_committed_names_a_pack_that_is_not_the_key(tmp_path, monkeypatch):
    import import_reference as IR
    MF, out, key, pack = _bound(tmp_path, monkeypatch)
    assert IR.manifest_committed(key, pack) is None
    why = IR.manifest_committed(key, pack[1:])
    assert why and "the annotation pack and the key differ: 0 items only in the pack (e.g. []), 1 only in the key" in why


# ------------------------------------------------------------------------------------------------ task 49
@pytest.mark.parametrize("cap", [None, 0, -1.0, float("inf"), "180", True])
def test_t49_a_manifest_without_a_valid_budget_cap_is_refused(cap):
    """E-05: the cap of each run is an identity field (present, a number above 0)."""
    MF, m = _manifest(budget={"cap_usd": cap})
    assert MF.identity_problems(m) == [f"budget.cap_usd is not a number above 0 ({cap!r})"]


def test_t49_six_manifests_with_different_caps_are_refused(tmp_path, monkeypatch):
    """E-05: one half run in a new terminal without FL_BUDGET_CAP_USD (default cap 140); the six caps must be one."""
    MF, out, key, pack = _six_runs(tmp_path, monkeypatch)
    out["sonnet"][2]["budget"] = {"cap_usd": 140.0}
    assert MF.check(out, key, pack) == ["the six manifests differ in budget.cap_usd: [140.0, 180.0]"]


@pytest.mark.parametrize("field", ["frozen_commit", "rules_version"])
def test_t49_verify_passes_the_frozen_commit_and_the_rules_version_to_check(tmp_path, monkeypatch, field):
    """S-02: verify() compares the six manifests with the tag's commit and the frozen rules version. The six agree with
    each other here, so only that comparison can refuse them: a verify() that called check() without the two values
    would pass them."""
    import run_test_once as RT
    from freight_lineitems.config import RULES
    MF, out, key, pack = _six_runs(tmp_path, monkeypatch)
    for g in MF.GROUPS:
        for h in MF.HALVES:
            out[g][h]["rules_version"] = RULES["version"] if field == "frozen_commit" else "rules-syn"
    monkeypatch.setattr(MF, "load", lambda: out)
    monkeypatch.setattr(RT, "frozen_commit", lambda: "d" * 40 if field == "frozen_commit" else "a" * 40)
    want = (f"the manifests' frozen_commit {'a' * 40} is not the frozen one ({'d' * 40})" if field == "frozen_commit"
            else f"the manifests' rules_version rules-syn is not the frozen one ({RULES['version']})")
    with pytest.raises(MF.ManifestError) as e:
        MF.verify(key, pack)
    assert want in str(e.value)
    assert MF.check(out, key, pack) == []          # the same six, without the two values, pass
