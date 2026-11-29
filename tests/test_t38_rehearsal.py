"""Task 38 section 9 as a test: the whole test day in a temporary clone with a fake model
(scratch/final/rehearse_test_day.py): pack, synthetic reference recorded before the freeze, frozen-asset
fingerprints, tag, six runs (three groups x two halves) each manifest committed, import, disagreement groups,
classing, final table. Synthetic data only; the clone is deleted.

Guards (audit ids): A01 / F-01 / F-17 / D-01 (six runs in a row), A06 / F-05 (import and scoring bound to the six
manifests), F-16 (pack numbers match), A07 (variants A and B for every group), A10 / F-09 (the whole final table, in
the method's order and words, asserted line by line against tests/fixtures/t38_rehearsal/final_summary.md), F-02
(a claim without a reading and with a balance), A02 / F-03 (a claim Parsed on the page in a flagged shipment), the
hybrid route to Sonnet, and an amount the reference counts that the system did not (T-06, T-09)."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import rehearse_test_day as RH  # noqa: E402

GOLDEN = Path(__file__).parent / "fixtures" / "t38_rehearsal" / "final_summary.md"


@pytest.fixture(scope="module")
def day(tmp_path_factory):
    return RH.rehearse(tmp_path_factory.mktemp("t38rehearsal-log"))


def normalise(md: str) -> str:
    return re.sub(r"\d{8}-\d{6}-(finalTest\d[A-Za-z]+)-[0-9a-f]{4}", r"<\1>", md)


def test_six_runs_in_a_row_with_only_manifests_changed_since_the_freeze(day):
    assert [o for _, _, o in day["checks"]] == ["would run"] * 6
    assert sorted(day["diff_since_freeze"]) == sorted(f"docs/eval/final_run_manifest_h{h}_{g}.json"
                                                     for g in ("sonnet", "local", "hybrid") for h in (1, 2))
    ms = day["manifests"]
    assert {m["frozen_commit"] for m in ms.values()} == {next(s for s in day["steps"] if s["step"] == "freeze")["frozen_commit"]}
    assert all(m["budget"]["ledger"] == "data/interim/autorun/budget_ledger_final.jsonl" for m in ms.values())
    assert sum(m["sent_to_sonnet"] or 0 for (g, _), m in ms.items() if g == "hybrid") == 2
    # F-10: the claims without a reading, by group (sonnet: the detention claim; local: the storage claim; hybrid:
    # none, both sent on to Sonnet and read there), and the screening failures
    no_read = {g: sum(m["claims_with_no_reading"] for (gg, _), m in ms.items() if gg == g) for g in ("sonnet", "local", "hybrid")}
    assert no_read == {"sonnet": 1, "local": 1, "hybrid": 0}
    assert all(m["claims_with_screening_failed"] == 0 and m["claims_stopped_by_budget"] == 0 for m in ms.values())
    # task 41 (N-01): the default estimate and the cumulative-cap rule in every manifest
    assert all(m["budget"]["stop"]["rule"] == "cumulative cap (task 41)" and m["budget"]["stop"]["reached"] is False
               for m in ms.values())


def test_the_cases_the_task_asks_for_are_in_the_data(day):
    t = day["tables"]["group_results"]
    son = t["sonnet"]["variants"]["A"]["outcomes"]
    assert son["parsed_on_page_but_shipment_flagged"] == 1                       # Parsed on the page, shipment flagged
    assert son["balance"]["not_total"]["adds_up"] == {"n": 1, "role_recognised": 0, "total_reflects_it": 0}   # no reading
    hyb = t["hybrid"]["variants"]["A"]["outcomes"]["by_reading_model"]
    assert sum(hyb["claude-sonnet-5-5"].values()) == 2                          # two hybrid claims read by Sonnet
    assert any(g["system_value"] == "NOT_COUNTED" and g["reference_value"] == "COUNTED"
               for g in day["tables"]["groups"])                                 # the reference counts, the system not
    assert set(t["local"]["variants"]) == set(t["hybrid"]["variants"]) == {"A", "B"}    # A07: both variants per group


def test_n11_the_key_numbers_of_the_final_table_by_hand(day):
    """Task 41 (audit N-11): the main numbers of the sonnet group, variant A, worked out by hand from the nine claims of
    rehearse_test_day.CLAIMS (not from the code's output), so the golden file below cannot fix a wrong number.
    - passed and agreeing: SYN-C, SYN-E, SYN-F, SYN-G (4); sent and agreeing: the second SYN-A claim (the shipment's
      flag is shown on it), SYN-H (1.05 times its amounts, sent) (2); sent and differing: SYN-B (no reading, the
      reference counts #1), SYN-D (the reference counts #2, the system excludes it) (2); passed and differing: the
      first SYN-A claim (NOT_HISTORY in the reference, Parsed on the page) (1).
    - routing (task 15: sent = the claim or its shipment carries a flag): TP = first SYN-A, SYN-B, SYN-D (3); FP =
      second SYN-A, SYN-H (2); FN 0; TN = SYN-C, E, F, G (4). Recall 3/3 = 100% (Wilson lower 3/(3 + 1.96^2) = 43.8%),
      FOR 0/4 (Wilson upper 1.96^2/(4 + 1.96^2) = 49.0%), precision 3/5 = 60%.
    - counted sums equal: 9 minus first SYN-A (45 vs 0), SYN-B (none vs 30), SYN-D (60 vs 75) = 6 of 9.
    - shipments: 8, none left out (how many New totals are equal depends on the roll-up rules, which task 40 changes on
      another branch; the golden file below holds that number).
    - balances: SYN-B adds up (30 = 30, no reading so the total does not reflect it), SYN-H does not (36.75 vs 35,
      1.05 times, sent)."""
    sa = day["tables"]["group_results"]["sonnet"]["variants"]["A"]
    o, t = sa["outcomes"], sa["tables"]
    assert {k: o["cells"][k] for k in ("agree_passed", "agree_sent", "differ_sent", "differ_passed")} == \
        {"agree_passed": 4, "agree_sent": 2, "differ_sent": 2, "differ_passed": 1}
    r = t["routing"]
    assert (r["TP"], r["FP"], r["FN"], r["TN"]) == (3, 2, 0, 4)
    assert (r["recall"]["value"], r["FOR"]["value"], r["precision"]["value"]) == (100.0, 0.0, 60.0)
    assert round(r["recall"]["ci95"][0], 1) == 43.8 and round(r["FOR"]["ci95"][1], 1) == 49.0
    assert (t["reading_sum_equal"]["k"], t["reading_sum_equal"]["n"]) == (6, 9)
    sh = t["shipment_new_total_equal"]
    assert (sh["n"], sh["skipped_shipments"], sh["excluded"]) == (8, 0, {})
    b = o["balance"]["not_total"]
    assert b["adds_up"] == {"n": 1, "role_recognised": 0, "total_reflects_it": 0}
    assert b["does_not_add_up"]["n"] == 1 and b["does_not_add_up"]["passed_silent_misread"] == 0
    assert o["silent_misreads"]["claims"] == 1


def test_the_whole_final_table(day):
    """A10 / F-09: every line of the final table (run ids normalised). A change of wording, order or number fails."""
    got = normalise(day["summary"])
    assert "explanation" not in got.lower()
    assert got.index("## Silent misreads") < got.index("## Group sonnet") < got.index("## Group local") < \
        got.index("## Group hybrid") < got.index("## Limits")
    want = GOLDEN.read_text()
    assert got.splitlines() == want.splitlines()


# ---------------------------------------------------------------------------------------------- the binding (A06 ...)
import json  # noqa: E402
import shutil  # noqa: E402

import t38_chain as C  # noqa: E402

WORK, IMP, OUT = "data/interim/rehearsal/work", "data/interim/rehearsal/import", "data/interim/rehearsal/groups"


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    d = RH.rehearse(tmp_path_factory.mktemp("t38rehearsal-kept"), keep=True)
    c = Path(d["clone"])
    runs = {g: ",".join(d["manifests"][(g, h)]["run_id"] for h in (1, 2)) for g in ("sonnet", "local", "hybrid")}
    yield c, runs
    shutil.rmtree(c.parent, ignore_errors=True)


def final(c, run, group_runs):
    return C.py(c, "scratch/final/disagreements.py", "final", "--work", WORK, "--run", run, "--reference",
                f"{IMP}/reference_answers.csv", "--out", OUT, "--classification", f"{OUT}/classification_filled.csv",
                "--import-report", f"{IMP}/import_report.json", *[x for g in group_runs for x in ("--group-run", g)],
                check=False)


def test_a06_the_kept_clone_scores_as_it_should(kept):
    c, runs = kept
    r = final(c, runs["sonnet"], [f"{g}={runs[g]}" for g in ("sonnet", "local", "hybrid")])
    assert r.returncode == 0, r.stderr


def test_a06_one_run_under_three_group_names_is_refused(kept):
    """A06 (the Codex probe): the same runs given for sonnet, local and hybrid."""
    c, runs = kept
    r = final(c, runs["sonnet"], [f"{g}={runs['sonnet']}" for g in ("sonnet", "local", "hybrid")])
    assert r.returncode and "--group-run local: the runs must be" in r.stderr + r.stdout


def test_a06_a_misspelled_or_missing_group_is_refused(kept):
    c, runs = kept
    r = final(c, runs["sonnet"], [f"sonnet={runs['sonnet']}", f"locl={runs['local']}", f"hybrid={runs['hybrid']}"])
    assert r.returncode and "unknown group 'locl'" in r.stderr + r.stdout
    r = final(c, runs["sonnet"], [f"sonnet={runs['sonnet']}", f"hybrid={runs['hybrid']}"])
    assert r.returncode and "exactly once" in r.stderr + r.stdout


def test_a06_run_must_be_the_sonnet_runs(kept):
    """Method 7.2: the reference is grouped on the sonnet group's disagreements only."""
    c, runs = kept
    r = final(c, runs["local"], [f"{g}={runs[g]}" for g in ("sonnet", "local", "hybrid")])
    assert r.returncode and "--run must be the sonnet group's two runs" in r.stderr + r.stdout


def test_a06_a_changed_output_file_is_refused(kept):
    """F-05 (a): the SHA-256 the manifest recorded is checked."""
    c, runs = kept
    m = json.loads((c / "docs" / "eval" / "final_run_manifest_h1_local.json").read_text())
    rec = c / "data" / "interim" / "runs" / m["run_id"] / "records.jsonl"
    saved = rec.read_bytes()
    try:
        rec.write_bytes(saved + b"\n")
        r = final(c, runs["sonnet"], [f"{g}={runs[g]}" for g in ("sonnet", "local", "hybrid")])
        assert r.returncode and "records.jsonl is not the file the manifest recorded" in r.stderr + r.stdout
    finally:
        rec.write_bytes(saved)


def test_a06_an_uncommitted_manifest_change_is_refused(kept):
    c, runs = kept
    p = c / "docs" / "eval" / "final_run_manifest_h2_hybrid.json"
    saved = p.read_bytes()
    try:
        p.write_bytes(saved.replace(b'"half": 2', b'"half": 2 '))
        r = final(c, runs["sonnet"], [f"{g}={runs[g]}" for g in ("sonnet", "local", "hybrid")])
        assert r.returncode and "final_run_manifest_h2_hybrid.json differs from the committed version" in r.stderr + r.stdout
    finally:
        p.write_bytes(saved)


def test_f16_a_pack_number_that_differs_from_the_runs_is_refused(kept):
    c, runs = kept
    p = c / WORK / "pack" / "items.jsonl"
    saved = p.read_text()
    try:
        items = [json.loads(x) for x in saved.splitlines()]
        items[0]["numbers"][0]["number_id"] = "#9"
        p.write_text("".join(json.dumps(i) + "\n" for i in items))
        r = final(c, runs["sonnet"], [f"{g}={runs[g]}" for g in ("sonnet", "local", "hybrid")])
        assert r.returncode and "the annotation pack and the runs' number tables differ" in r.stderr + r.stdout
    finally:
        p.write_text(saved)


def test_f12_the_import_takes_the_record_from_the_default_file_only(kept, tmp_path):
    c, _ = kept
    other = tmp_path / "record.md"
    other.write_text((c / "docs" / "eval" / "external_annotation_record.md").read_text())
    r = C.py(c, "scratch/final/import_reference.py", "--work", WORK, "--answers", "/dev/null", "--review", "/dev/null",
             "--record", str(other), "--out", IMP + "-x", check=False)
    assert r.returncode and "--record must be docs/eval/external_annotation_record.md" in r.stderr + r.stdout
