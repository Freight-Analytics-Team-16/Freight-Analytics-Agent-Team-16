"""Task 37 section 1: the test-split run by half and group (scratch/final/run_test_once.py). Synthetic records and a
faked git only: nothing of the test split is read, no model is called, no manifest is written."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import run_test_once as R  # noqa: E402

from freight_lineitems import config, llm_client, run_groups  # noqa: E402
from freight_lineitems.pipeline import BEHAVIOUR_ENV  # noqa: E402
from freight_lineitems.records import group_explanations  # noqa: E402

from helpers import record  # noqa: E402


def _records(n_ships=40):
    out = []
    for i in range(n_ships):
        for j in range(1 + i % 3):                # 1 to 3 claims per shipment, one shipment with two order copies
            r = record(f"LIFTGATE ${10 + i}.{j:02d}", "0", rid=f"syn#{i}-{j}", shipment=f"SYN{i:03d}", pk=f"P{i}{j}")
            out.append(replace(r, row_number=len(out) + 1))
    out.append(replace(out[0], record_id="syn#0-0-copy", row_number=len(out) + 1, pk="P-copy"))
    return out


def test_the_groups_are_the_ones_the_pipeline_knows():
    assert R.GROUPS == run_groups.GROUPS


def test_halves_are_whole_shipments_cover_everything_once_and_are_balanced():
    recs = _records()
    h1, h2 = R.test_half(recs, 1), R.test_half(recs, 2)
    assert sorted(r.record_id for r in h1 + h2) == sorted(r.record_id for r in recs)
    s1, s2 = {r.shipment_key for r in h1}, {r.shipment_key for r in h2}
    assert s1 and s2 and not s1 & s2
    c1, c2 = len(group_explanations(h1)), len(group_explanations(h2))
    assert abs(c1 - c2) <= 3                      # at most one shipment's claims apart


def test_halves_do_not_depend_on_row_order_or_text():
    recs = _records()
    shuffled = list(reversed(recs))
    other = {t: f"DETENTION ${k}.50" for k, t in enumerate(sorted({r.text_raw for r in recs}))}  # same grouping into claims
    retexted = [replace(r, text_raw=other[r.text_raw]) for r in recs]
    for h in (1, 2):
        keys = {r.shipment_key for r in R.test_half(recs, h)}
        assert keys == {r.shipment_key for r in R.test_half(shuffled, h)} == {r.shipment_key for r in R.test_half(retexted, h)}


def test_run_names_and_manifests_are_one_per_half_and_group():
    names = {R.run_name(h, g) for h in R.HALVES for g in R.GROUPS}
    paths = {R.manifest_path(h, g) for h in R.HALVES for g in R.GROUPS}
    assert len(names) == len(paths) == 6 and R.run_name(1, "sonnet") == "finalTest1Sonnet"
    assert all(p.name.startswith("final_run_manifest_h") for p in paths)


@pytest.fixture
def clean(monkeypatch, tmp_path):
    for k in BEHAVIOUR_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FL_BUDGET_CAP_USD", "180")     # task 49 (E-05): set as the runbook's step 0 sets it
    monkeypatch.setattr(llm_client, "DOTENV", tmp_path / "no.env")
    (tmp_path / "runs").mkdir()
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(R, "MANIFEST", tmp_path / "final_run_manifest.json")
    monkeypatch.setattr(R, "manifest_path", lambda h, g: tmp_path / f"final_run_manifest_h{h}_{g}.json")
    monkeypatch.setattr(R, "manifests_on_disk", lambda: sorted(tmp_path.glob("final_run_manifest_h*_*.json")))
    state = {"tag": "abc123", "diff": "", "status": "", "untracked": set(), "modified": set()}

    def git(*a, ok=(0,)):
        if a[0] == "rev-parse":
            return state["tag"]
        if a[0] == "diff":
            return state["diff"]
        if a[0] == "status":
            return state["status"]
        return ""

    def git_code(*a):                             # ls-files --error-unmatch <rel> / diff --quiet HEAD -- <rel>
        name = Path(a[-1]).name
        return int(name in (state["untracked"] if a[0] == "ls-files" else state["modified"]))
    monkeypatch.setattr(R, "git", git)
    monkeypatch.setattr(R, "git_code", git_code)
    import freeze_assets
    monkeypatch.setattr(freeze_assets, "problems", lambda: [])     # tested in tests/test_t38_run_chain.py
    return tmp_path, state


def test_frozen_tree_with_committed_manifests_runs(clean):
    _, state = clean
    state["diff"] = "docs/eval/final_run_manifest_h1_sonnet.json\ndocs/eval/final_run_manifest_h1_local.json"
    assert R.refusals(2, "sonnet") == []


def test_any_other_change_since_the_freeze_is_refused(clean):
    _, state = clean
    state["diff"] = "docs/eval/final_run_manifest_h1_sonnet.json\nconfig/rules.yaml"
    assert any("config/rules.yaml" in p and p.startswith("HEAD is not tagged") for p in R.refusals(2, "sonnet"))
    state["tag"] = ""
    assert any(p.startswith("HEAD is not tagged") for p in R.refusals(1, "sonnet"))


def test_one_run_per_half_and_group(clean):
    tmp, _ = clean
    (tmp / "final_run_manifest_h1_local.json").write_text("{}")
    assert any("half 1 has been run by group local" in p for p in R.refusals(1, "local"))
    assert R.refusals(2, "local") == [] and R.refusals(1, "hybrid") == []


def test_a_third_attempt_of_one_half_and_group_is_refused(clean):
    tmp, _ = clean
    for k in range(2):
        (tmp / "runs" / f"2026112{k}-000000-{R.run_name(2, 'hybrid')}-ab{k}").mkdir()
    (tmp / "runs" / f"20261122-000000-{R.run_name(2, 'sonnet')}-cd00").mkdir()
    assert any("no third attempt" in p for p in R.refusals(2, "hybrid"))
    assert R.refusals(2, "sonnet") == []


def test_the_one_run_manifest_of_the_old_design_still_refuses(clean):
    tmp, _ = clean
    (tmp / "final_run_manifest.json").write_text("{}")
    assert any("the one-run design" in p for p in R.refusals(1, "sonnet"))


def test_group_variables_are_refused_for_every_group(clean, monkeypatch):
    monkeypatch.setenv("FL_LLM_BACKEND", "ollama")
    for g in R.GROUPS:
        assert any(p.startswith("FL_LLM_BACKEND='ollama' is set") for p in R.refusals(1, g))


def test_check_needs_group_and_half(clean, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["run_test_once.py", "--check"])
    R.main()
    assert "--group and --half are required" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["run_test_once.py", "--check", "--group", "local", "--half", "2"])
    R.main()
    assert capsys.readouterr().out.strip() == "would run"


@pytest.mark.parametrize("value, why", [(None, "FL_BUDGET_CAP_USD is not set"), ("", "FL_BUDGET_CAP_USD is not set"),
                                        ("abc", "is not a number"), ("0", "above 0"), ("inf", "above 0")])
def test_t49_check_and_run_refuse_without_a_valid_cap(clean, monkeypatch, capsys, value, why):
    """E-05: the cap must be set for every formal run (else the run would use the default 140 unnoticed)."""
    if value is None:
        monkeypatch.delenv("FL_BUDGET_CAP_USD", raising=False)
    else:
        monkeypatch.setenv("FL_BUDGET_CAP_USD", value)
    monkeypatch.setattr(sys, "argv", ["run_test_once.py", "--check", "--group", "local", "--half", "2"])
    R.main()
    out = capsys.readouterr().out
    assert out.startswith("would refuse") and why in out
    import final_check as F
    monkeypatch.setattr(F, "load_split", lambda *a: pytest.fail("the test split was read"))
    with pytest.raises(SystemExit, match=why):
        R.main(["--owner-allows-held-out-split", "--group", "local", "--half", "2"])


def test_a_run_without_group_is_refused_before_anything_is_read(clean, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["run_test_once.py", "--owner-allows-held-out-split", "--half", "1"])
    with pytest.raises(SystemExit, match="--group and --half are required"):
        R.main()


def test_an_unknown_group_is_an_argument_error():
    out = subprocess.run([sys.executable, str(ROOT / "scratch" / "final" / "run_test_once.py"), "--check", "--group",
                          "both", "--half", "1"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 2 and "invalid choice" in out.stderr


# ---------------------------------------------------------------------------------------------- task 38 (T-01 to T-03)
def test_t01_a_dirty_tracked_tree_is_refused(clean):
    """T-01: before task 38 no test set a non-empty status; removing the refusal passed every test."""
    _, state = clean
    assert R.refusals(1, "sonnet") == []
    state["status"] = " M src/freight_lineitems/pipeline.py"
    assert "the tracked tree has changes: the run must be the frozen commit" in R.refusals(1, "sonnet")


def test_t02_no_tag_alone_is_refused(clean):
    """T-02: a missing tag with nothing else wrong (the old test reused a state whose diff also named a file)."""
    _, state = clean
    state["tag"], state["diff"] = "", ""
    assert R.refusals(1, "sonnet") == ["HEAD is not tagged 'final-frozen': freeze and tag first (method step 1)"]


@pytest.mark.parametrize("path", ["docs/eval/final_check_method.md", "docs/status/cards.yaml", "config/rules.yaml",
                                  "docs/eval/final_run_manifest.json", "docs/eval/final_run_manifest_h1_sonnet.txt",
                                  "src/freight_lineitems/pipeline.py", "docs/eval/frozen_assets.json"])
def test_t02_any_change_but_a_run_manifest_is_refused(clean, path):
    _, state = clean
    state["diff"] = f"docs/eval/final_run_manifest_h1_sonnet.json\n{path}"
    assert any(p.startswith("HEAD is not tagged") and path in p for p in R.refusals(2, "sonnet"))


def test_t02_an_uncommitted_or_changed_manifest_is_refused(clean):
    """F-06 with the fake git: written but not tracked, or tracked but changed."""
    tmp, state = clean
    (tmp / "final_run_manifest_h1_sonnet.json").write_text("{}")
    state["untracked"] = {"final_run_manifest_h1_sonnet.json"}
    assert any("is not committed" in p for p in R.refusals(2, "sonnet"))
    state["untracked"], state["modified"] = set(), {"final_run_manifest_h1_sonnet.json"}
    assert any("differs from the committed version" in p for p in R.refusals(2, "sonnet"))


def test_t03_the_halves_follow_the_registered_rule_by_hand():
    """T-03: the rule of method 7.1 worked by hand on five shipments: order by sha256('test-half-v1:' + id); each
    shipment to the half with fewer claims so far, half 1 on a tie. A different salt, a tie to half 2, or no hash
    order gives another split and fails here."""
    import hashlib
    claims = {"SA": 2, "SB": 1, "SC": 1, "SD": 3, "SE": 1}
    recs = []
    for s, n in claims.items():
        for j in range(n):
            r = record(f"LIFTGATE ${len(recs) + 10}.00", "0", rid=f"syn#{s}{j}", shipment=s, pk=f"P{s}{j}")
            recs.append(replace(r, row_number=len(recs) + 1))
    order = sorted(claims, key=lambda k: hashlib.sha256(("test-half-v1:" + k).encode()).hexdigest())
    assert order == ["SC", "SD", "SE", "SB", "SA"]          # the hash order, written out
    # SC (1 claim) -> half 1 on the tie 0:0; SD (3) -> half 2 (1:0); SE (1) -> half 1 (1:3); SB (1) -> half 1 (2:3);
    # SA (2) -> half 1 on the tie 3:3. Two ties, both to half 1.
    assert {r.shipment_key for r in R.test_half(recs, 1)} == {"SC", "SE", "SB", "SA"}
    assert {r.shipment_key for r in R.test_half(recs, 2)} == {"SD"}
