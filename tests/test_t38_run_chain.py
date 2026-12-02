"""Task 38, the cross-step tests the audits asked for: the test-day steps in a temporary git clone of this working
tree, with run_test_once.main() and a fake model (tests/t38_chain.py). Nothing of the real test split is read (the
clone's test split is the synthetic smoke batch), no model is called, nothing in this repository is written.

Guards (audit ids):
- A01 / F-01 / D-01: two runs in a row; the second runs after only its predecessor's manifest is committed, the tracked
  budget ledger is never written, the git-ignored final ledger has both entries, the budget of run 2 counts run 1.
- F-06: a manifest written but not committed refuses the next run.
- A05 / F-04: examples changed after the freeze, or the synthetic fallback, refuse the run; the manifest records the
  three fingerprints of docs/eval/frozen_assets.json.
- A09 / F-14 / F-15 / F-10 / A04: the manifest records --est, --workers, the budget, the claims without a reading,
  the model names the API returned and the client's base URL; a negative --est is refused.
- F-13: a git command that fails refuses the run.
"""

import json
import shutil
from pathlib import Path

import pytest

import t38_chain as C

FIX = Path(__file__).parent / "fixtures" / "smoke"
MARKERS = {"0": "$85.00", "1": "$215.00", "2": "$75.00 IS STILL OWED", "4": "$120.00. TRAILER", "5": "$95.00 PLUS GST",
           "6": "$36.40"}


def spec() -> dict:
    readings = json.loads((FIX / "readings.json").read_text())
    script = {MARKERS[k]: {"reading": v} for k, v in readings.items()}
    return {"sonnet": script, "local": script}


@pytest.fixture(scope="module")
def clone():
    import tempfile
    base = Path(tempfile.mkdtemp(prefix="t38clone-"))      # outside every repository (git must not find a parent)
    c = C.make_clone(base / "repo", FIX / "batch.csv")
    (base / "spec.json").write_text(json.dumps(spec()))
    tracked = (c / "docs" / "autorun" / "budget_ledger.jsonl").read_bytes()
    C.freeze(c)
    yield c, base / "spec.json", tracked
    shutil.rmtree(base, ignore_errors=True)


def _manifest(c, h, g):
    return json.loads((c / "docs" / "eval" / f"final_run_manifest_h{h}_{g}.json").read_text())


def _check(c, g, h):
    return C.py(c, "scratch/final/run_test_once.py", "--check", "--group", g, "--half", str(h), check=False).stdout


def test_two_runs_in_a_row_run_and_never_touch_the_tracked_ledger(clone):
    """A01 / F-01: run 1, commit its manifest, run 2 must run (before task 38: refused, the tracked ledger was dirty)."""
    c, sp, tracked = clone
    assert _check(c, "sonnet", 1).strip() == "would run"
    C.run_half(c, sp, "sonnet", 1)
    assert _check(c, "sonnet", 2).strip() == "would run"
    r = C.run_half(c, sp, "sonnet", 2)
    assert r.returncode == 0
    assert (c / "docs" / "autorun" / "budget_ledger.jsonl").read_bytes() == tracked
    assert C.git(c, "status", "--porcelain", "--untracked-files=no") == ""
    final = [json.loads(x) for x in (c / "data" / "interim" / "autorun" / "budget_ledger_final.jsonl").read_text().splitlines()]
    m1, m2 = _manifest(c, 1, "sonnet"), _manifest(c, 2, "sonnet")
    assert [e["run"] for e in final] == [m1["run_id"], m2["run_id"]]
    assert m1["cost_usd"] > 0 and m2["budget"]["spent_before_usd"] == pytest.approx(
        m1["budget"]["spent_before_usd"] + m1["cost_usd"], abs=1e-6)
    assert m2["budget"]["ledger"] == "data/interim/autorun/budget_ledger_final.jsonl"


def test_the_manifest_records_what_the_audits_asked_for(clone):
    """A09 / F-14, F-15, F-10, A04, A05: est and workers, the budget, the claim counts, the returned model names,
    the base URL and the frozen-asset fingerprints (equal to the frozen file)."""
    c, _, _ = clone
    m = _manifest(c, 1, "sonnet")
    frozen = json.loads((c / "docs" / "eval" / "frozen_assets.json").read_text())
    assert m["est_argument"] == 0.03 and m["workers"] == 2 and m["est_usd_per_claim"] == 0.03   # task 41: runbook 0.03
    assert m["budget"]["reserved_usd"] == pytest.approx(0.03 * m["n_claims"])
    assert m["models_returned"] == ["claude-sonnet-5-5"] and m["sonnet_base_url"] == "fake://scripted"
    assert m["frozen_assets"] == frozen and frozen["examples_source"] == "dev_redacted"
    for k in ("claims_with_no_reading", "no_reading_by_code", "claims_with_screening_failed", "claims_stopped_by_budget"):
        assert k in m
    assert m["claims_stopped_by_budget"] == 0 and m["budget"]["stop"]["reached"] is False


def test_an_uncommitted_manifest_refuses_the_next_run(clone):
    """F-06: before task 38 the next run started although the previous manifest was untracked."""
    c, sp, _ = clone
    C.run_half(c, sp, "local", 1, commit=False)
    out = _check(c, "local", 2)
    assert "would refuse" in out and "final_run_manifest_h1_local.json is not committed" in out
    C.git(c, "add", "docs/eval/final_run_manifest_h1_local.json")
    C.git(c, "commit", "-q", "-m", "manifest h1 local")
    assert _check(c, "local", 2).strip() == "would run"
    m = _manifest(c, 1, "local")
    assert m["ollama_version"] == "0.0.0-fake" and m["sonnet_base_url"] is None and m["cost_usd"] == 0


def test_examples_changed_after_the_freeze_or_the_synthetic_fallback_refuse(clone):
    """A05 / F-04."""
    c, _, _ = clone
    ex = c / "data" / "interim" / "skill" / "examples.json"
    saved = ex.read_bytes()
    try:
        ex.write_bytes(saved.replace(b'"', b'"', 1) + b"\n")
        out = _check(c, "hybrid", 1)
        assert "frozen assets: examples_sha256" in out
        ex.unlink()
        out = _check(c, "hybrid", 1)
        assert "not the redacted dev file" in out
    finally:
        ex.write_bytes(saved)
    assert _check(c, "hybrid", 1).strip() == "would run"


def test_a_negative_or_infinite_estimate_is_refused(clone):
    """A09 / F-14."""
    c, sp, _ = clone
    for bad in ("-0.01", "inf", "nan"):
        r = C.run_half(c, sp, "hybrid", 1, est=bad, commit=False, check=False)
        assert r.returncode == 2 and "finite number >= 0" in r.stderr
    assert not (c / "docs" / "eval" / "final_run_manifest_h1_hybrid.json").exists()


def test_a_failing_git_command_refuses(clone):
    """F-13: a broken repository (git fails) is a refusal, never 'no change'."""
    c, _, _ = clone
    copy = c.parent / "broken" / "repo"
    shutil.copytree(c, copy, symlinks=True)
    (copy / ".git" / "HEAD").write_text("garbage\n")
    out = _check(copy, "sonnet", 1)
    assert "would refuse" in out and "a git command failed" in out


def test_a_dirty_tracked_file_in_the_clone_is_refused(clone):
    """T-01 with real git."""
    c, _, _ = clone
    f = c / "config" / "rules.yaml"
    saved = f.read_bytes()
    try:
        f.write_bytes(saved + b"\n")
        assert "the tracked tree has changes: the run must be the frozen commit" in _check(c, "hybrid", 2)
    finally:
        f.write_bytes(saved)


def test_a_run_whose_reservation_does_not_fit_the_cap_is_refused_before_any_record(clone):
    """T-09: the budget reservation is refused (spent close to the cap in the final ledger): the run stops with the
    budget message, no run folder holds records and no manifest is written."""
    c, sp, _ = clone
    led = c / "data" / "interim" / "autorun" / "budget_ledger_final.jsonl"
    saved = led.read_text() if led.exists() else ""
    try:
        led.write_text(saved + json.dumps({"run": "synthetic-near-cap", "cost_usd": 10_000.0}) + "\n")
        r = C.run_half(c, sp, "hybrid", 2, commit=False, check=False)
        assert r.returncode and "budget:" in r.stderr
        assert not (c / "docs" / "eval" / "final_run_manifest_h2_hybrid.json").exists()
    finally:
        led.write_text(saved)


def test_t49_a_run_without_the_cap_variable_is_refused(clone):
    """E-05: without FL_BUDGET_CAP_USD the run (and its --check) is refused, so no half runs at the default cap."""
    c, sp, _ = clone
    out = C.py(c, "scratch/final/run_test_once.py", "--check", "--group", "local", "--half", "2", check=False,
               cap=None).stdout
    assert "would refuse" in out and "FL_BUDGET_CAP_USD is not set" in out
    r = C.run_half(c, sp, "local", 2, commit=False, check=False, cap=None)
    assert r.returncode and "FL_BUDGET_CAP_USD is not set" in r.stderr
    assert not (c / "docs" / "eval" / "final_run_manifest_h2_local.json").exists()


def test_t49_a_failed_csv_export_does_not_fail_the_run_and_the_manifest_is_written(clone):
    """F02 / E-04: the CSV writer raises in a formal run after the readings and the ledger entry are stored. The run
    completes: run_info.json and the manifest are written and record the failure, the cap is the runbook's 180; the
    CSV files are rebuilt afterwards from the JSON exports without a model call."""
    c, sp, _ = clone
    r = C.run_half(c, sp, "local", 2, fail_csv=True)
    assert r.returncode == 0, r.stderr[-2000:]
    m = _manifest(c, 2, "local")
    assert m["csv_export"]["ok"] is False and "synthetic CSV writer failure" in m["csv_export"]["error"]
    assert m["budget"]["cap_usd"] == 180.0
    rd = c / "data" / "interim" / "runs" / m["run_id"]
    info = json.loads((rd / "run_info.json").read_text())
    assert info["csv_export"] == m["csv_export"] and info["counts"]["ok"]
    assert not (rd / "export_facts.csv").exists() and (rd / "export_facts.json").exists()
    assert C.git(c, "status", "--porcelain", "--untracked-files=no") == ""       # the manifest was committed
    again = C.py(c, "-m", "freight_lineitems.export_csv", str(rd))
    assert again.returncode == 0 and (rd / "export_facts.csv").exists() and (rd / "export_review.csv").exists()
