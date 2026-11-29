"""Task 41: the binding of the import and the scoring to the six committed runs (scratch/final/manifests.py) on a kept
rehearsal clone (scratch/final/rehearse_test_day.py, fake model, synthetic data only; the clone is deleted).

Through the real commands (group, final, import) for the frozen tree and the coverage; in process on the clone's
real manifests and a copy of its runs for each of the ten checks (manifests.check), each with the one change that must
make it fail.

Guards (audit ids): R01 (a pack one claim short, a claim twice in one half, manifest counts that are not the run's,
the halves sharing a shipment, the pack and the key disagreeing), R04 (identity fields missing or malformed, also in
all six at once), N-02 (a scoring file changed after the freeze, uncommitted or committed; HEAD in final_tables.json),
N-03 (each of the ten checks of manifests.verify)."""

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import rehearse_test_day as RH  # noqa: E402
import t38_chain as C  # noqa: E402

WORK, IMP, OUT = "data/interim/rehearsal/work", "data/interim/rehearsal/import", "data/interim/rehearsal/groups"
ALL3 = ("sonnet", "local", "hybrid")
TEST_SHA = "test" + ".csv"


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    d = RH.rehearse(tmp_path_factory.mktemp("t41-kept"), keep=True)
    c = Path(d["clone"])
    runs = {g: ",".join(d["manifests"][(g, h)]["run_id"] for h in (1, 2)) for g in ALL3}
    yield c, runs
    shutil.rmtree(c.parent, ignore_errors=True)


def _all(runs):
    return [f"{g}={runs[g]}" for g in ALL3]


def _out(r):
    return r.stdout + r.stderr


def final(c, runs, work=WORK, out=OUT):
    return C.py(c, "scratch/final/disagreements.py", "final", "--work", work, "--run", runs["sonnet"], "--reference",
                f"{IMP}/reference_answers.csv", "--out", out, "--classification", f"{OUT}/classification_filled.csv",
                "--import-report", f"{IMP}/import_report.json", *[x for g in _all(runs) for x in ("--group-run", g)],
                check=False)


def _restore(c, head):
    C.git(c, "reset", "-q", "--hard", head)


# ---------------------------------------------------------------------------------------------- the real commands
def test_r01_a_pack_one_claim_short_is_refused_by_group_and_final(kept):
    """R01 (the Codex probe recheck/coverage_cli_probe.py): the pack and the key lose one item, the six committed runs
    stay as they are. Before task 41 both commands ran and scored 8 claims of 9 without a word."""
    c, runs = kept
    src, dst = c / WORK, c / (WORK + "-r01")
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    key = json.loads((dst / "key.json").read_text())
    drop = sorted(key["items"])[-1]
    del key["items"][drop]
    (dst / "key.json").write_text(json.dumps(key))
    items = [x for x in (dst / "pack" / "items.jsonl").read_text().splitlines() if json.loads(x)["item_id"] != drop]
    (dst / "pack" / "items.jsonl").write_text("\n".join(items) + "\n")
    try:
        r = C.py(c, "scratch/final/disagreements.py", "group", "--work", WORK + "-r01", "--run", runs["sonnet"],
                 "--reference", f"{IMP}/reference_answers.csv", "--out", OUT + "-r01", check=False)
        assert r.returncode and "1 claims of the runs are not in the annotation pack" in _out(r)
        r = final(c, runs, WORK + "-r01", OUT + "-r01")
        assert r.returncode and "1 claims of the runs are not in the annotation pack" in _out(r)
    finally:
        shutil.rmtree(dst, ignore_errors=True)


def test_n02_a_scoring_file_changed_after_the_freeze_is_refused(kept):
    """N-02 (the Fable probe): outcomes.py changed in the clone after the six runs. Uncommitted: refused (the tracked
    tree has changes); committed: refused (changed since the freeze). The import is refused the same way. Restored,
    the scoring runs and final_tables.json records the commit it ran on."""
    c, runs = kept
    head = C.git(c, "rev-parse", "HEAD")
    p = c / "scratch" / "final" / "outcomes.py"
    try:
        p.write_text(p.read_text() + "\n# changed after the freeze\n")
        r = final(c, runs)
        assert r.returncode and "the tracked tree has changes: the scoring code must be the frozen code" in _out(r)
        C.git(c, "commit", "-q", "-am", "a change after the freeze")
        r = final(c, runs)
        assert r.returncode and ("files changed since the freeze other than run manifests (scratch/final/outcomes.py)"
                                 in _out(r))
        r = C.py(c, "scratch/final/import_reference.py", "--work", WORK, "--answers", str(c.parent / "answers.csv"),
                 "--review", str(c.parent / "review.csv"), "--random-n", "2", "--out", IMP + "-n02", check=False)
        assert r.returncode and "scratch/final/outcomes.py" in _out(r)
    finally:
        _restore(c, head)
    r = final(c, runs)
    assert r.returncode == 0, _out(r)
    t = json.loads((c / OUT / "final_tables.json").read_text())
    assert t["scored_with"] == {"head": head, "frozen_commit": C.git(c, "rev-parse", "final-frozen^{commit}")}


def test_n03_check_2_a_manifest_naming_another_group_is_refused(kept):
    c, runs = kept
    head = C.git(c, "rev-parse", "HEAD")
    p = c / "docs" / "eval" / "final_run_manifest_h1_local.json"
    try:
        m = json.loads(p.read_text())
        p.write_text(json.dumps({**m, "group": "hybrid"}, indent=1) + "\n")
        C.git(c, "commit", "-q", "-am", "a manifest naming another group")
        r = final(c, runs)
        assert r.returncode and "final_run_manifest_h1_local.json names group 'hybrid' half 1, not local half 1" in _out(r)
    finally:
        _restore(c, head)


# ---------------------------------------------------------------------------------------------- in process
@pytest.fixture
def inproc(kept, monkeypatch, tmp_path):
    """manifests.check in this process on the clone's committed manifests and a copy of its runs."""
    c, _ = kept
    import manifests as MF
    import run_test_once as RT
    import freight_lineitems.config as cfg
    runs_copy = tmp_path / "runs"
    shutil.copytree(c / "data" / "interim" / "runs", runs_copy)
    monkeypatch.setattr(MF, "ROOT", c)
    monkeypatch.setattr(RT, "ROOT", c)
    monkeypatch.setattr(cfg, "RUNS_DIR", runs_copy)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(c.parent))
    key = json.loads((c / WORK / "key.json").read_text())["items"]
    pack = [json.loads(x) for x in (c / WORK / "pack" / "items.jsonl").read_text().splitlines()]
    out = MF.load()
    frozen, rules = RT.frozen_commit(), cfg.RULES["version"]

    def check(o=None, k=None, p=None):
        return MF.check(out if o is None else o, key if k is None else k, pack if p is None else p, frozen, rules)
    assert check() == []
    return {"out": out, "key": key, "pack": pack, "check": check, "runs": runs_copy}


def _edit(x, g, h, **kw):
    o = copy.deepcopy(x["out"])
    for k, v in kw.items():
        if k.startswith("sha_"):
            o[g][h]["sha256"][k[4:].replace("__", ".")] = v
        else:
            o[g][h][k] = v
    return o


def _has(problems, text):
    assert any(text in p for p in problems), problems


def test_r04_six_manifests_without_their_identity_fields_are_refused(inproc):
    """R04 (the Codex probe): frozen_commit, rules_version and the test split's SHA-256 None in all six. Before task 41
    six equal None values passed."""
    o = copy.deepcopy(inproc["out"])
    for g in ALL3:
        for h in (1, 2):
            o[g][h]["frozen_commit"] = o[g][h]["rules_version"] = None
            o[g][h]["sha256"][TEST_SHA] = None
    p = inproc["check"](o)
    assert len(p) == 18 and all(x.split(": ", 1)[0] in {f"{g} half {h}" for g in ALL3 for h in (1, 2)} for x in p)
    _has(p, "frozen_commit is not a 40-digit commit id (None)")
    _has(p, "rules_version is missing or empty (None)")
    _has(p, f"sha256 of {TEST_SHA} is not a 64-digit SHA-256 (None)")


@pytest.mark.parametrize("field,value,text", [
    ("run_id", "", "run_id is missing or empty"), ("head", "abc", "head is not a 40-digit commit id"),
    ("frozen_commit", "F" * 40, "frozen_commit is not a 40-digit commit id"),
    ("rules_version", " ", "rules_version is missing or empty"),
    ("sha_records__jsonl", "0" * 63, "sha256 of records.jsonl is not a 64-digit SHA-256"),
    ("sha_half_shipment_ids", None, "sha256 of half_shipment_ids is not a 64-digit SHA-256"),
    ("n_claims", -1, "n_claims is not a whole number >= 0"), ("n_shipments", True, "n_shipments is not a whole number"),
    ("n_claims_in_half", "4", "n_claims_in_half is not a whole number")])
def test_r04_each_identity_field_is_checked(inproc, field, value, text):
    p = inproc["check"](_edit(inproc, "local", 2, **{field: value}))
    assert len(p) == 1 and p[0].startswith("local half 2: ") and text in p[0]


def test_n03_check_4_one_frozen_commit_rules_version_and_test_split(inproc):
    x = inproc
    _has(x["check"](_edit(x, "hybrid", 1, frozen_commit="0" * 40)), "the six manifests differ in frozen_commit")
    _has(x["check"](_edit(x, "hybrid", 1, rules_version="rules-v0")), "the six manifests differ in rules_version")
    o = copy.deepcopy(x["out"])
    o["hybrid"][1]["sha256"][TEST_SHA] = "0" * 64
    _has(x["check"](o), "differ in the SHA-256 of the test split")
    o = copy.deepcopy(x["out"])
    for g in ALL3:
        for h in (1, 2):
            o[g][h]["frozen_commit"], o[g][h]["rules_version"] = "0" * 40, "rules-v0"
    p = x["check"](o)
    _has(p, f"the manifests' frozen_commit {'0' * 40} is not the frozen one")
    _has(p, "the manifests' rules_version rules-v0 is not the frozen one")


def test_n03_check_5_the_same_shipments_and_claims_per_half(inproc):
    x = inproc
    p = x["check"](_edit(x, "local", 1, sha_half_shipment_ids="0" * 64))
    _has(p, "half 1: the three groups ran different shipments")
    _has(p, "its shipments are not the half the manifest names")
    _has(x["check"](_edit(x, "hybrid", 2, n_claims_in_half=x["out"]["hybrid"][2]["n_claims_in_half"] + 1)),
         "half 2: the three groups ran different numbers of claims")


def _rewrite(x, g, h, fn):
    """Change run (g, h)'s records.jsonl in the copy with fn(list of records) and record its new SHA-256 in memory."""
    m = x["out"][g][h]
    f = x["runs"] / m["run_id"] / "records.jsonl"
    recs = [json.loads(r) for r in f.read_text().splitlines()]
    f.write_text("".join(json.dumps(r) + "\n" for r in fn(recs)))
    return _edit(x, g, h, sha_records__jsonl=hashlib.sha256(f.read_bytes()).hexdigest())


def test_n03_check_6_the_output_files_and_the_group_of_every_record(inproc):
    x = inproc
    _has(x["check"](_edit(x, "sonnet", 2, sha_shipments__jsonl="0" * 64)),
         "shipments.jsonl is not the file the manifest recorded")

    def regroup(recs):
        recs[0]["process"]["model_route"]["group"] = "local"
        return recs
    _has(x["check"](_rewrite(x, "sonnet", 1, regroup)), "1 records do not carry group sonnet")
    (x["runs"] / x["out"]["hybrid"][2]["run_id"] / "shipments.jsonl").unlink()
    _has(x["check"](), "its output files are missing")


def test_n03_check_7_a_claim_twice_in_one_half(inproc):
    """R01: the same claim twice within one half (the set-based check of task 38 did not see it)."""
    x = inproc
    n = x["out"]["local"][1]["n_claims"]
    p = x["check"](_rewrite(x, "local", 1, lambda recs: recs + recs[:1]))
    _has(p, "1 claims appear more than once")
    _has(p, f"the manifest states n_claims {n}, the run has {n + 1} claims")


@pytest.mark.parametrize("field", ["n_claims", "n_shipments"])
def test_n03_check_7_manifest_counts_that_are_not_the_runs(inproc, field):
    """R01: a manifest whose count is not its run's ("the manifest count is not true", translated)."""
    x = inproc
    p = x["check"](_edit(x, "sonnet", 2, **{field: x["out"]["sonnet"][2][field] + 1}))
    _has(p, f"the manifest states {field} ")


def test_n03_check_8_the_two_halves_share_no_claim_and_no_shipment(inproc):
    x = inproc
    o = copy.deepcopy(x["out"])
    o["local"][2] = {**copy.deepcopy(o["local"][1]), "half": 2}
    p = x["check"](o)
    assert any(q.startswith("group local: the two halves share") and q.split(" (e.g.")[0].endswith("claims")
               for q in p), p
    assert any(q.startswith("group local: the two halves share") and q.split(" (e.g.")[0].endswith("shipments")
               for q in p), p


def test_n03_check_9_the_runs_hold_the_pack_exactly(inproc):
    x = inproc
    key = dict(x["key"])
    drop = sorted(key)[0]
    gone = key.pop(drop)["explanation"]
    pack = [it for it in x["pack"] if it["item_id"] != drop]
    assert x["check"](k=key, p=pack) == [
        f"group {g}: 1 claims of the runs are not in the annotation pack (e.g. {[gone]}): the pack must hold every "
        "claim run, once" for g in ALL3]
    more = {**x["key"], "IX": {"explanation": "syn#not-run", "rows": []}}
    assert x["check"](k=more, p=x["pack"] + [{"item_id": "IX", "numbers": []}]) == [
        f"group {g}: 1 claims of the annotation pack are in neither half (e.g. ['syn#not-run'])" for g in ALL3]
    twice = {**x["key"], "IX": dict(x["key"][drop])}
    _has(x["check"](k=twice, p=x["pack"] + [{"item_id": "IX", "numbers": []}]), "the key names 1 claims more than once")


def test_n03_check_10_the_pack_and_the_key_agree(inproc):
    x = inproc
    _has(x["check"](p=x["pack"][1:]), "the annotation pack and the key differ: 0 items only in the pack")
    _has(x["check"](p=x["pack"] + x["pack"][:1]), "the annotation pack holds 1 items more than once")
