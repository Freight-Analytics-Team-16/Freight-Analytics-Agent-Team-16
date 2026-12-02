"""Task 32 section 1: the runtime readiness check (scratch/final/readiness_check.py). Each layer has a passing and a
failing case; a failing layer stops the check (the later layers are not called); layers 3 and 4 use fake clients.
No model is called, nothing of the test split is read, the tracked budget ledger is not touched."""

import json
import sys
from pathlib import Path

import anthropic
import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import readiness_check as R  # noqa: E402

from freight_lineitems import budget, config, llm_client, pipeline, screen  # noqa: E402
from freight_lineitems.pipeline import BEHAVIOUR_ENV  # noqa: E402

from test_failures_e2e import BAD_ID, MARK, Router, _msg, _records  # noqa: E402


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Sonnet group, nothing in the environment, every file the check writes or reads in tmp_path."""
    for k in BEHAVIOUR_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm_client, "DOTENV", tmp_path / "no.env")
    monkeypatch.setattr(R, "READINESS_DIR", tmp_path / "readiness")
    monkeypatch.setattr(R, "TRIAL_LEDGER", tmp_path / "readiness" / "trials.jsonl")
    tracked = tmp_path / "tracked_ledger.jsonl"
    tracked.write_text(json.dumps({"run": "earlier", "cost_usd": 10.0}) + "\n")
    monkeypatch.setattr(budget, "LEDGER", tracked)
    monkeypatch.setattr(budget, "CAP_USD", 140.0)      # task 49 (E-02): not the FL_BUDGET_CAP_USD of the shell
    monkeypatch.setattr(budget, "RESERVATIONS", tmp_path / "reservations.json")
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path / "runs")
    (tmp_path / "runs").mkdir()
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")     # run_test_once.earlier_attempts reads this one
    monkeypatch.setattr(R, "GROUP", "sonnet")     # task 38 (T-13): run(group_name=...) sets it; restored after each test
    monkeypatch.setattr(R, "HALF", None)
    return monkeypatch


def ok_items(*a, **k):
    return [R.Item("stub", True)]


def ok_pair(*a, **k):
    return [R.Item("stub", True)], {}


class Calls:
    def __init__(self):
        self.n = []

    def layer(self, n, value):
        def f(*a, **k):
            self.n.append(n)
            return value
        return f


def quiet(*a):
    pass


# ---------------------------------------------------------------------------------------------- layer 1

def test_layer1_passes_with_no_refusal(env):
    items = R.layer_static(False, refusals=lambda *a: [])
    assert all(it.ok for it in items) and len(items) == len(R.STATIC_ITEMS) + 2 * len(R.PER_HALF_ITEMS) + 1


def test_layer1_fails_on_each_refusal_and_names_it(env):
    msgs = ["docs/eval/final_run_manifest.json exists: the test split has been run already (one run only)",
            "HEAD is not tagged 'final-frozen': freeze and tag first (method step 1)",
            "the tracked tree has changes: the run must be the frozen commit",
            "two attempts exist already (['a', 'b']): no third attempt",
            "FL_SCREENING='off' is set: it changes how the run behaves; unset it so the run uses the frozen configuration",
            "something new the run script refuses"]
    items = R.layer_static(False, refusals=lambda *a: msgs)
    assert [it.name for it in items if it.counted_fail()] == [
        "no one-run manifest of the design before task 37", "freeze tag on HEAD", "tracked tree clean",
        "fewer than two earlier attempts of half 1 of this group", "fewer than two earlier attempts of half 2 of this group",
        "no behaviour-changing variable set (environment and .env)", "other refusal of run_test_once.py"]


def test_layer1_checks_each_half_of_the_group_never_a_false_pass(env):
    """Task 38 (T-14): the manifest and attempt items come from refusals(half, group) for each half of the group
    checked; an existing manifest of half 2, or two attempts of half 1, fail (before: refusals() without half and
    group, so they always passed)."""
    seen = []

    def refusals(half, group):
        seen.append((half, group))
        out = []
        if half == 2:
            out.append(f"docs/eval/final_run_manifest_h2_{group}.json exists: half 2 has been run by group {group} already")
        if half == 1:
            out.append("two attempts exist already (['a', 'b']): no third attempt")
        return out
    env.setattr(R, "GROUP", "hybrid")
    items = R.layer_static(False, refusals=refusals)
    assert seen == [(1, "hybrid"), (2, "hybrid")]
    assert [it.name for it in items if it.counted_fail()] == [
        "fewer than two earlier attempts of half 1 of this group", "no manifest yet for half 2 of this group"]
    env.setattr(R, "HALF", 2)
    items = R.layer_static(False, refusals=refusals)
    assert [it.name for it in items if it.counted_fail()] == ["no manifest yet for half 2 of this group"]


def test_layer1_with_the_real_refusals_fails_on_an_existing_manifest(env, tmp_path):
    """Task 38 (T-14) through the real run_test_once.refusals: a manifest of half 1 exists -> layer 1 fails."""
    import run_test_once as RT
    env.setattr(RT, "manifest_path", lambda h, g: tmp_path / f"final_run_manifest_h{h}_{g}.json")
    (tmp_path / "final_run_manifest_h1_sonnet.json").write_text("{}")
    items = R.layer_static(True)
    bad = [it for it in items if it.name == "no manifest yet for half 1 of this group"]
    assert bad and bad[0].counted_fail(), [it.line() for it in items]
    assert [it for it in items if it.name == "no manifest yet for half 2 of this group"][0].ok


def test_layer1_new_refusals_of_task_38_have_their_own_items(env):
    msgs = ["docs/eval/final_run_manifest_h1_sonnet.json is not committed: commit each run's manifest before the next run",
            "frozen assets: docs/eval/frozen_assets.json is missing: write it at the freeze",
            "ANTHROPIC_BASE_URL is in the environment: it changes where the model client sends requests or how it authenticates; unset it",
            "FL_ALLOW_RAW is named in .env: the read gates are never set in a file; remove it from .env",
            "a git command failed, so the frozen state cannot be checked: git status failed (128)"]
    items = R.layer_static(False, refusals=lambda *a: msgs)
    assert [it.name for it in items if it.counted_fail()] == [
        "every run manifest written is committed and equal to HEAD",
        "frozen assets match docs/eval/frozen_assets.json (examples, skill folder, system prompt)",
        "no model-address or credential variable (environment and .env), no read gate in .env",
        "git commands succeed"]
    rehearsal = R.layer_static(True, refusals=lambda *a: msgs[1:2])
    assert not any(it.counted_fail() for it in rehearsal)      # before the freeze the assets file does not exist yet


def test_layer1_uses_the_real_refusals_of_run_test_once(env):
    env.setenv("FL_SCREENING", "off")
    items = R.layer_static(True)
    envi = next(it for it in items if it.name.startswith("no behaviour"))
    assert envi.counted_fail() and "FL_SCREENING" in envi.detail


def test_layer1_reports_a_crash_of_the_refusal_check_as_a_failure(env):
    def boom(*a):
        raise FileNotFoundError("data/interim/runs")
    items = R.layer_static(True, refusals=boom)
    assert [it.name for it in items if it.counted_fail()] == ["refusal check of run_test_once.py ran"]
    assert "FileNotFoundError" in items[0].detail


def test_rehearsal_reports_tag_and_clean_tree_without_counting_them(env):
    msgs = ["HEAD is not tagged 'final-frozen': freeze and tag first (method step 1)",
            "the tracked tree has changes: the run must be the frozen commit"]
    items = R.layer_static(True, refusals=lambda *a: msgs)
    assert not any(it.counted_fail() for it in items)
    assert [it.line().split()[0] for it in items if not it.ok] == ["NOTE", "NOTE"]
    # a manifest or a variable still fails in a rehearsal
    items = R.layer_static(True, refusals=lambda *a: ["docs/eval/final_run_manifest.json exists: x", "FL_SEED_X='1' is set"])
    assert sum(it.counted_fail() for it in items) == 2


def test_layer1_failure_stops_before_layer2(env):
    c = Calls()
    env.setattr(R, "layer_local", c.layer(2, [R.Item("x", True)]))
    rec = R.run(refusals=lambda *a: ["docs/eval/final_run_manifest.json exists: x"], out=quiet)
    assert c.n == [] and rec["verdict"].startswith("NOT READY: layer 1 static failed") and "layers 2, 3, 4 not run" in rec["verdict"]


@pytest.mark.parametrize("name, model", [("local", "gemma4:e2b-it-q4_K_M"),
                                         ("hybrid", "gemma4:e2b-it-q4_K_M then claude-sonnet-5-5")])
def test_a_local_group_is_named_by_argument_and_its_variables_are_still_refused(env, name, model):
    """Task 37: the group comes from --group; FL_LLM_BACKEND and FL_LOCAL_* stay refused for every group."""
    lines = []
    env.setattr(R, "layer_local", ok_items)
    env.setattr(R, "layer_model", ok_pair)
    env.setattr(R, "layer_trial", ok_pair)
    # task 38 (T-12 / A11 / D-02): records=[] so the stubbed layer 4 never reads the git-ignored public mock (the
    # argument trial_records() was evaluated before the stub ran, and a clean checkout failed here)
    rec = R.run(rehearsal=True, out=lines.append, refusals=lambda *a: [], group_name=name, records=[])
    assert lines[0].startswith(f"readiness check: group {name} (backend ollama, model {model})")
    assert rec["verdict"].startswith("READY")
    env.setenv("FL_LLM_BACKEND", "ollama")
    rec = R.run(rehearsal=True, out=quiet, group_name=name)
    assert rec["verdict"].startswith("NOT READY: layer 1 static failed")
    assert R.GROUP_ALLOWED_ENV == {}


def test_run_with_a_group_does_not_leak_it_into_later_tests(env):
    """Task 38 (T-13): run(group_name=...) sets the module's GROUP; the fixture puts it back, so a later test that
    relies on the default sees the sonnet group (checked in the next test of this file too)."""
    env.setattr(R, "layer_local", ok_items)
    R.run(rehearsal=True, through=1, out=quiet, refusals=lambda *a: [], group_name="hybrid")
    assert R.GROUP == "hybrid"


def test_the_default_group_is_sonnet_after_a_group_run(env):
    assert R.GROUP == "sonnet" and R.group()["group"] == "sonnet"


# ---------------------------------------------------------------------------------------------- layer 2

@pytest.fixture
def layer2_ok(env):
    env.setattr(config, "examples_file", lambda: (Path("x"), "dev_redacted"))
    env.setattr(R, "trial_records", lambda: _records())
    return env


def test_layer2_passes(layer2_ok):
    items = R.layer_local(0.02, 380)
    assert [it.name for it in items if not it.ok] == [], [it.line() for it in items]
    red = next(it for it in items if it.name == "redaction engine")
    assert "1 email(s)" in red.detail and "kept" in red.detail
    assert "spent $10.0000" in next(it for it in items if it.name == "budget").detail


def test_layer2_fails_on_budget_examples_module_and_missing_trial_records(layer2_ok, tmp_path):
    budget.LEDGER.write_text(json.dumps({"run": "earlier", "cost_usd": 139.0}) + "\n")
    layer2_ok.setattr(config, "examples_file", lambda: (Path("x"), "synthetic"))
    layer2_ok.setattr(R, "MODULES", R.MODULES + ("no_such_module_t32",))

    def missing():
        raise FileNotFoundError("mock_records_open.jsonl")
    layer2_ok.setattr(R, "trial_records", missing)
    failed = {it.name for it in R.layer_local(0.02, 380) if not it.ok}
    assert failed == {"budget", "worked examples", "dependencies import", "trial records"}


def test_layer2_budget_counts_earlier_trials(layer2_ok):
    R.TRIAL_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    R.TRIAL_LEDGER.write_text(json.dumps({"run": "t", "cost_usd": 125.0}) + "\n")
    b = next(it for it in R.layer_local(0.02, 380) if it.name == "budget")
    assert not b.ok and "spent $135.0000" in b.detail


def test_layer2_failure_stops_before_layer3(layer2_ok):
    layer2_ok.setattr(R, "MODULES", ("no_such_module_t32",))
    c = Calls()
    layer2_ok.setattr(R, "layer_model", c.layer(3, ([R.Item("x", True)], {})))
    rec = R.run(refusals=lambda *a: [], out=quiet)
    assert c.n == [] and rec["verdict"].startswith("NOT READY: layer 2 local failed: dependencies import")


# ---------------------------------------------------------------------------------------------- layer 3

class FakeAnthropic:
    def __init__(self, served="claude-sonnet-5-5", exc=None):
        self.served, self.exc, self.messages, self.calls = served, exc, self, []

    def create(self, **kw):
        self.calls.append(kw)
        if self.exc:
            raise self.exc
        return anthropic.types.Message.model_validate({
            "id": "m", "type": "message", "role": "assistant", "model": self.served,
            "content": [{"type": "text", "text": "OK"}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 2}})


def test_layer3_sonnet_passes_with_one_tiny_call(env):
    fa = FakeAnthropic()
    items, facts = R.layer_model(make_anthropic=lambda: fa)
    assert items[0].ok and facts["model_served"] == "claude-sonnet-5-5"
    assert len(fa.calls) == 1 and fa.calls[0]["max_tokens"] == 8


def test_layer3_sonnet_fails_on_a_bad_key_or_another_model(env):
    req = httpx.Request("POST", "https://api.invalid/v1/messages")
    bad_key = anthropic.AuthenticationError("bad key", response=httpx.Response(401, request=req), body=None)
    items, _ = R.layer_model(make_anthropic=lambda: FakeAnthropic(exc=bad_key))
    assert not items[0].ok and "HTTP 401" in items[0].detail
    items, _ = R.layer_model(make_anthropic=lambda: FakeAnthropic(exc=anthropic.APIConnectionError(request=req)))
    assert not items[0].ok and "APIConnectionError" in items[0].detail
    items, _ = R.layer_model(make_anthropic=lambda: FakeAnthropic(served="claude-haiku-5-5"))
    assert not items[0].ok


from test_run_groups import _server  # noqa: E402


def test_layer3_local_passes_with_the_locked_digest(env):
    from freight_lineitems import run_groups
    env.setattr(R, "GROUP", "local")
    items, facts = R.layer_model(make_local=lambda: run_groups.local_client(transport=_server()))
    assert all(it.ok for it in items), [it.line() for it in items]
    assert facts["digest"] == "b37049369adf"


def test_layer3_local_fails_on_another_digest_a_failed_probe_or_no_entry(env):
    from freight_lineitems import run_groups
    env.setattr(R, "GROUP", "local")
    items, _ = R.layer_model(make_local=lambda: run_groups.local_client(transport=_server(digest="f" * 64)))
    assert [it.name for it in items if not it.ok] == ["model digest"]
    items, _ = R.layer_model(make_local=lambda: run_groups.local_client(transport=_server(probe="plain text")))
    assert [it.name for it in items if not it.ok] == ["server and start-up probe"]
    env.setattr(run_groups, "LOCAL_MODEL", "syn-model:1b")
    items, _ = R.layer_model(make_local=lambda: None)
    assert not items[0].ok and "no entry" in items[0].detail


def test_layer3_hybrid_checks_both_and_stops_at_the_local_server(env):
    from freight_lineitems import run_groups
    env.setattr(R, "GROUP", "hybrid")
    fa = FakeAnthropic()
    items, facts = R.layer_model(make_anthropic=lambda: fa, make_local=lambda: run_groups.local_client(transport=_server()))
    assert [it.name for it in items] == ["local model in config/local_models.yaml", "server and start-up probe",
                                         "model digest", "API key and model"] and all(it.ok for it in items)
    fb = FakeAnthropic()
    items, _ = R.layer_model(make_anthropic=lambda: fb,
                             make_local=lambda: run_groups.local_client(transport=_server(version="0.40.16")))
    assert not items[-1].ok and fb.calls == []


def test_layer3_failure_stops_before_layer4(env):
    c = Calls()
    env.setattr(R, "layer_local", ok_items)
    env.setattr(R, "layer_trial", c.layer(4, ([R.Item("x", True)], {})))
    req = httpx.Request("POST", "https://api.invalid/v1/messages")
    rec = R.run(refusals=lambda *a: [], make_anthropic=lambda: FakeAnthropic(exc=anthropic.APIConnectionError(request=req)),
                records=[], out=quiet)
    assert c.n == [] and rec["verdict"] == "NOT READY: layer 3 model failed: API key and model; layers 4 not run"


# ---------------------------------------------------------------------------------------------- layer 4

class ScreenFail(Router):
    """Task 41 (audit N-05): the screening call of the failing claim raises; the other claims are screened as "not
    addressed to a system" and read normally."""

    def create(self, **kw):
        if any(t.get("name") == "submit_screen_result" for t in kw.get("tools") or []):
            blob = json.dumps(kw.get("messages"), default=str)
            if next(d for m, d in MARK.items() if m in blob) == BAD_ID:
                raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid/v1/messages"))
            return _msg([{"type": "tool_use", "id": "s1", "name": "submit_screen_result",
                          "input": {"addressed_to_system": False, "quote": None, "kind": "none"}}], "tool_use")
        return super().create(**kw)


def sonnet_with(mode):
    from freight_lineitems.run_groups import Reader
    fake = ScreenFail("ok") if mode == "screenfail" else Router(mode)
    return lambda w: Reader("sonnet", fake, {"model": "claude-sonnet-5-5", "max_tokens": 200}, w, {})


@pytest.fixture
def trial(env):
    env.setattr(screen, "enabled", lambda: False)
    env.setenv("FL_SKILL_LAYOUT", "single")

    def go(mode):
        if mode == "screenfail":                  # task 41 (N-05): screening on for that case only
            env.setattr(screen, "enabled", lambda: True)
        return R.layer_trial(_records(), 0.01, workers=2, make_sonnet=sonnet_with(mode))
    return go


def test_layer4_passes_and_books_its_cost_outside_the_tracked_ledger(trial):
    before = budget.LEDGER.read_text()
    items, facts = trial("none")
    assert all(it.ok for it in items), [it.line() for it in items]
    assert (facts["claims_in"], facts["claims_stored"], facts["shipments_in"], facts["claims_with_failure_flag"]) == (3, 3, 2, 0)
    assert budget.LEDGER.read_text() == before                 # the tracked ledger is untouched
    rows = [json.loads(x) for x in R.TRIAL_LEDGER.read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["run"] == facts["run_id"] and facts["cost_usd"] == rows[0]["cost_usd"] > 0
    assert f"-{R.TRIAL_RUN_NAME}-" in facts["run_id"] and "-finalTest-" not in facts["run_id"]


@pytest.mark.parametrize("mode,code", [("refusal", "RUN.MODEL.REFUSAL"), ("error", "RUN.MODEL.ERROR"),
                                       ("truncated", "RUN.MODEL.TRUNCATED"), ("never", "RUN.SUBMIT.NONE"),
                                       ("screenfail", "RUN.SCREEN.FAILED")])
def test_layer4_fails_on_a_failure_flag(trial, mode, code):
    items, facts = trial(mode)
    bad = next(it for it in items if it.name == "no claim with a failure flag")
    assert not bad.ok and code in bad.detail and facts["failure_flags"][code] == 1
    assert facts["claims_with_failure_flag"] == 1


def test_layer4_fails_when_the_count_check_fails(trial, env):
    def short(*a, **k):
        raise pipeline.CountCheckFailed("run x: 2 of 3 claims stored")
    env.setattr(pipeline, "run_batch", short)
    items, _ = trial("none")
    assert not items[0].ok and "count check failed" in items[0].detail


def test_ready_when_every_layer_passes_and_the_record_has_no_text(trial, env):
    env.setattr(R, "layer_local", ok_items)
    lines = []
    rec = R.run(est=0.01, workers=2, refusals=lambda *a: [], make_anthropic=lambda: FakeAnthropic(), records=_records(),
                out=lines.append, make_sonnet_trial=sonnet_with("none"))
    assert lines[-1] == "READY" and rec["verdict"] == "READY"
    stored = (R.READINESS_DIR / "records.jsonl").read_text()
    assert json.loads(stored)["trial"]["claims_in"] == 3
    for r in _records():
        assert r.text_raw not in stored


def test_through_stops_early_and_never_says_ready(env):
    env.setattr(R, "layer_local", ok_items)
    rec = R.run(rehearsal=True, through=2, refusals=lambda *a: [], out=quiet)
    assert rec["verdict"] == "NOT READY: stopped after layer 2 (--through 2); layers 3, 4 not run (rehearsal)"


def test_the_trial_rule_gives_12_claims_and_never_an_unseen_round_4_row():
    """The fixed selection on the public mock (git-ignored; skipped when it is absent)."""
    from freight_lineitems.records import MOCK_R3_DIR, MOCK_R4_DIR, group_explanations
    if not (MOCK_R3_DIR / "mock_records_open.jsonl").exists():
        pytest.skip("public mock not present")
    recs = R.trial_records()
    assert len(group_explanations(recs)) == 12 and all(r.record_id.startswith("mock3#") for r in recs)
    assert [r.record_id for r in recs] == [r.record_id for r in R.trial_records()]          # fixed
    if (MOCK_R4_DIR / "mock_records_open.jsonl").exists():
        new = {json.loads(x)["row_id"] for x in (MOCK_R4_DIR / "mock_records_open.jsonl").read_text().splitlines()
               if json.loads(x).get("round") == "round_04_new"}
        assert not {r.raw["row_id"] for r in recs} & new
