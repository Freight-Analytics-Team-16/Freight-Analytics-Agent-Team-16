"""Task 38 section 9 as a test: the whole test day in a temporary clone with a fake model
(scratch/final/rehearse_test_day.py): pack, synthetic reference recorded before the freeze, frozen-asset
fingerprints, tag, six runs (three groups x two halves) each manifest committed, import, disagreement groups,
classing, final table. Synthetic data only; the clone is deleted.

Guards (audit ids): A01 / F-01 / F-17 / D-01 (six runs in a row), A06 / F-05 (import and scoring bound to the six
manifests), F-16 (pack numbers match), A07 (variants A and B for every group), A10 / F-09 (the whole final table, in
the method's order and words, asserted line by line against tests/fixtures/t38_rehearsal/final_summary.md), F-02
(a claim without a reading and with a balance), A02 / F-03 (a claim Parsed on the page in a flagged shipment), the
hybrid route to Sonnet, and an amount the reference counts that the system did not (T-06, T-09). Task 49 (F01 / E-01,
S-01): claims whose number table the spaced-number step rebuilt go through the import and the scoring (claim level),
and BALANCE DUE reaches the switch balance_due_ratio."""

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
    # task 49: SYN-C (Model unsure), SYN-G (No reading) and SYN-N (the local model left its spaced digits undecided)
    assert sum(m["sent_to_sonnet"] or 0 for (g, _), m in ms.items() if g == "hybrid") == 3
    assert sum((m["sent_to_sonnet_because"] or {}).get("TWO_READINGS:NUM.SPACE.UNDECIDED", 0)
               for (g, _), m in ms.items() if g == "hybrid") == 1
    assert {m["budget"]["cap_usd"] for m in ms.values()} == {180.0}           # task 49 (E-14): the runbook's cap
    assert all(m["csv_export"]["ok"] for m in ms.values())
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
    assert sum(hyb["claude-sonnet-5-5"].values()) == 3                          # three hybrid claims read by Sonnet
    assert any(g["system_value"] == "NOT_COUNTED" and g["reference_value"] == "COUNTED"
               for g in day["tables"]["groups"])                                 # the reference counts, the system not
    assert set(t["local"]["variants"]) == set(t["hybrid"]["variants"]) == {"A", "B"}    # A07: both variants per group


def test_n11_the_key_numbers_of_the_final_table_by_hand(day):
    """Task 41 (audit N-11), redone in task 49 for the fourteen claims of rehearse_test_day.CLAIMS: the main numbers of
    the sonnet group, variant A, worked out by hand from the claims (not from the code's output), so the golden file
    below cannot fix a wrong number. SYN-K, L, M and N have a number table the spaced-number step rebuilt (Sonnet:
    decimal point, same amount twice, quantity and amount, decimal point) and are compared at claim level (method
    section 12): the counted sum against the reference's on the parser's table.
    - passed and agreeing: SYN-C, E, F, G, J (2 600.00 read as one, table unchanged, per number), K (250.00 = 250),
      L (69.00 = 69.00), N (300.00 = 300) (8); sent and agreeing: the second SYN-A claim (the shipment's flag is shown
      on it), SYN-H (1.05 times its amounts; BALANCE DUE now raises RATIO_FOR_REVIEW too) (2); sent and differing:
      SYN-B (no reading, the reference counts #1), SYN-D (the reference counts #2, the system excludes it) (2);
      passed and differing: the first SYN-A claim (NOT_HISTORY in the reference, Parsed on the page) and SYN-M (the
      system counts 150.00 of '2 150.00', the reference the whole 2150.00; nothing sends it to a person) (2).
    - routing (task 15: sent = the claim or its shipment carries a flag; positive = a G gate, here G8): positives
      first SYN-A, SYN-B, SYN-D, SYN-M (4); sent: both SYN-A claims, SYN-B, SYN-D, SYN-H (5). TP = first SYN-A, B, D
      (3); FP = second SYN-A, H (2); FN = M (1); TN = C, E, F, G, J, K, L, N (8). Recall 3/4 = 75%, FOR 1/9 = 11.1%,
      precision 3/5 = 60%. Wilson 95% (z = 1.96, z^2 = 3.8416): recall lower = (0.75 + 3.8416/8 - 1.96 *
      sqrt(0.75 * 0.25/4 + 3.8416/64)) / (1 + 3.8416/4) = (1.2302 - 0.6408) / 1.9604 = 30.1%; FOR upper =
      (1/9 + 3.8416/18 + 1.96 * sqrt((1/9)(8/9)/9 + 3.8416/324)) / (1 + 3.8416/9) = (0.3245 + 0.2962) / 1.4268 = 43.5%.
    - counted sums equal: 14 minus first SYN-A (45 vs 0), SYN-B (none vs 30), SYN-D (60 vs 75), SYN-M (150 vs 2150)
      = 10 of 14.
    - shipments: 13, none left out (how many New totals are equal: test_t48_shipment_new_totals_by_hand below).
    - balances: SYN-B adds up (30 = 30, no reading so the total does not reflect it), SYN-H does not (36.75 vs 35,
      1.05 times, sent); the four rebuilt claims are left out of the balance table (they have no balance word).
    - silent misreads: the first SYN-A claim and SYN-M = 2 (variant B: SYN-M only, G01 taken the system's way).
    - the rebuilt claims at claim level, per group (method section 12): sonnet K, L, M, N = 4, sums equal K, L, N = 3,
      M differs and is passed = 1 silent misread, none sent; local K, L, M = 3 (N undecided: the parser's table, per
      number), 2 equal, M silent; hybrid K, L, M and N (read again by Sonnet) = 4, 3 equal, M silent. The same in
      variant B (the open definition G01 is about SYN-A)."""
    sa = day["tables"]["group_results"]["sonnet"]["variants"]["A"]
    o, t = sa["outcomes"], sa["tables"]
    assert {k: o["cells"][k] for k in ("agree_passed", "agree_sent", "differ_sent", "differ_passed")} == \
        {"agree_passed": 8, "agree_sent": 2, "differ_sent": 2, "differ_passed": 2}
    r = t["routing"]
    assert (r["TP"], r["FP"], r["FN"], r["TN"]) == (3, 2, 1, 8)
    assert (r["recall"]["value"], r["FOR"]["value"], r["precision"]["value"]) == (75.0, 11.1, 60.0)
    assert round(r["recall"]["ci95"][0], 1) == 30.1 and round(r["FOR"]["ci95"][1], 1) == 43.5
    assert (t["reading_sum_equal"]["k"], t["reading_sum_equal"]["n"]) == (10, 14)
    sh = t["shipment_new_total_equal"]
    assert (sh["n"], sh["skipped_shipments"], sh["excluded"]) == (13, 0, {})
    b = o["balance"]["not_total"]
    assert b["adds_up"] == {"n": 1, "role_recognised": 0, "total_reflects_it": 0}
    assert b["does_not_add_up"]["n"] == 1 and b["does_not_add_up"]["passed_silent_misread"] == 0
    assert o["balance"]["claims_left_out_table_changed_by_spaced_step"] == 4
    assert o["silent_misreads"]["claims"] == 2
    assert day["tables"]["group_results"]["sonnet"]["variants"]["B"]["outcomes"]["silent_misreads"]["claims"] == 1
    want = {"sonnet": (4, 3, 1), "local": (3, 2, 1), "hybrid": (4, 3, 1)}
    for g, (n, equal, silent) in want.items():
        for v in ("A", "B"):
            c = day["tables"]["group_results"][g]["variants"][v]["tables"]["table_changed_by_spaced_step"]
            assert (c["claims"], c["sum_equal"], c["silent_misread"], c["sum_differs_sent"], c["sent_for_review"],
                    c["reference_unclear"]) == (n, equal, silent, 0, 0, 0), (g, v, c)


def test_t48_shipment_new_totals_by_hand(day):
    """Task 48, redone in task 49 for the thirteen shipments: the number of shipments whose New total equals the
    reference's, for every group and variant, worked out by hand from rehearse_test_day.CLAIMS and the roll-up rules
    of rules-v1.11 (not from the code's output or the golden file). The reference side runs the same roll-up code on
    readings built from the reference and, for a claim whose table the spaced-number step rebuilt, the parser's own
    table (method section 12).

    New total = the shipment's original amount + the counted lines (rollup.py). Rules used: same_charge_later = add
    (both lines of the same charge count); rule 8 (a claim with no reading adds nothing); balance_due_ratio = review
    (rule 6a replaces nothing, the reading's amount stands: SYN-H's BALANCE DUE 36.75 is 1.05 times 35.00 and only
    raises RATIO_FOR_REVIEW); a BILLED number with an exclusion phrase is not counted; a number the reference marks
    not money or not counted (NOT_REFERENCE) adds nothing.

    | Shipment | Original | System, normal reading | Reference, variant A | Variant B |
    | SYN-A | 100.00 | 100 + 45 + 45 = 190.00 (two LIFTGATE lines, added) | 100 + 45 = 145.00 (first #1 NOT_HISTORY) | 190.00 (G01 taken the system's way: COUNTED) |
    | SYN-B | 200.00 | 200 + 30 = 230.00 (BALANCE DUE 30 = the 30 charge, rule 6c: the reading stands) | 230.00 | 230.00 |
    | SYN-C | 300.00 | 300 + 85 = 385.00 | 385.00 | 385.00 |
    | SYN-D | 150.00 | 150 + 60 = 210.00 (#2 BILLED, excluded) | 150 + 60 + 15 = 225.00 | 225.00 (G02 kept) |
    | SYN-E | 400.00 | 400 + 12 = 412.00 | 412.00 | 412.00 |
    | SYN-F | 250.00 | 250 + 95 + 4.75 = 349.75 | 349.75 | 349.75 |
    | SYN-G | 500.00 | 500 + 120 = 620.00 (3 days and the rate are not money) | 620.00 | 620.00 |
    | SYN-H | 120.00 | 120 + 35 = 155.00 (BALANCE DUE 36.75 is 1.05x, review: nothing replaced) | 155.00 | 155.00 |
    | SYN-J | 1000.00 | 1000 + 2600 = 3600.00 ('$ 2 600.00' one number) | 3600.00 | 3600.00 |
    | SYN-K | 600.00 | 600 + 250.00 = 850.00 ('250 00' one amount) | 600 + 250 = 850.00 (#2 '00' not money) | 850.00 |
    | SYN-L | 700.00 | 700 + 69 = 769.00 ('69.00 69.00' one amount) | 700 + 69 = 769.00 (#2 NOT_REFERENCE) | 769.00 |
    | SYN-M | 800.00 | 800 + 150 = 950.00 (2 is a quantity) | 800 + 2150 = 2950.00 (the parser's one number) | 2950.00 |
    | SYN-N | 900.00 | 900 + 300 = 1200.00 | 900 + 300 = 1200.00 (#2 '00' not money) | 1200.00 |

    Where a group's reading differs from the normal one:
    - sonnet: SYN-B has no reading (mode error) -> 200.00, not 230.00.
    - local: SYN-G has no reading -> 500.00, not 620.00; SYN-C is Model unsure but still submits its reading ->
      385.00; SYN-N undecided: the parser's two numbers, 300 counted -> 1200.00.
    - hybrid: SYN-C, SYN-G and SYN-N are read again by Sonnet (normal readings); SYN-B is read by the local model
      (normal).

    Equal, variant A: sonnet C, E, F, G, H, J, K, L, N = 9 (A, B, D, M differ); local B, C, E, F, H, J, K, L, N = 9
    (A, D, G, M differ); hybrid B, C, E, F, G, H, J, K, L, N = 10 (A, D, M differ). Variant B adds SYN-A in every
    group: 10, 10, 11. Always 13 shipments, none left out.
    """
    want = {("sonnet", "A"): 9, ("sonnet", "B"): 10, ("local", "A"): 9, ("local", "B"): 10,
            ("hybrid", "A"): 10, ("hybrid", "B"): 11}
    t = day["tables"]["group_results"]
    got = {}
    for (g, v) in want:
        sh = t[g]["variants"][v]["tables"]["shipment_new_total_equal"]
        assert (sh["n"], sh["skipped_shipments"]) == (13, 0), (g, v)
        got[(g, v)] = sh["k"]
    assert got == want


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


def test_t49_balance_due_reaches_the_ratio_switch_in_every_group(kept):
    """S-01: SYN-H now says BALANCE DUE (rules.yaml balance_due_pattern), so rule 6a is reached; with
    balance_due_ratio = review it replaces nothing and raises SHIP.ROLLUP.RATIO_FOR_REVIEW on SYN-H's shipment."""
    c, runs = kept
    for g, rs in runs.items():
        ships = [json.loads(x) for r in rs.split(",")
                 for x in (c / "data" / "interim" / "runs" / r / "shipments.jsonl").read_text().splitlines()]
        h = next(s for s in ships if s["shipment_key"] == "SYN-H")
        assert "SHIP.ROLLUP.RATIO_FOR_REVIEW" in {f["code"] for f in h["flags"]}, g
        assert h["new_total"] == "155.00", g


def test_t49_the_import_counts_the_rebuilt_claims_per_run(kept):
    """F01 / E-01: the import accepted the pack although four sonnet claims have a rebuilt table, and reports how many
    per run (the halves split them by shipment)."""
    c, runs = kept
    rep = json.loads((c / IMP / "import_report.json").read_text())["table_changed_by_spaced_step"]
    by_group = {g: sum(rep[r] for r in rs.split(",")) for g, rs in runs.items()}
    assert by_group == {"sonnet": 4, "local": 3, "hybrid": 4}


def test_t49_the_pre_run_pack_check_passes_on_the_rehearsal_and_finds_a_drift(kept):
    """E-01 recommendation 4 (runbook step 3a): in the clone (its held-out split is the synthetic one) the pack's
    number ids equal the parser's tables; a pack number changed is found and named by item id only."""
    c, _ = kept
    r = C.py(c, "scratch/final/check_pack_numbers.py", "--owner-allows-held-out-split", "--work", WORK,
             allow_test=True, check=False)
    assert r.returncode == 0 and "pack check OK: 14 items" in r.stdout, r.stdout + r.stderr
    p = c / WORK / "pack" / "items.jsonl"
    saved = p.read_text()
    try:
        items = [json.loads(x) for x in saved.splitlines()]
        k = next(i for i, it in enumerate(items) if len(it["numbers"]) == 2 and it["numbers"][1]["as_written"] == "00")
        items[k]["numbers"] = [{"number_id": "#1", "as_written": items[k]["numbers"][0]["as_written"] + " 00"}]
        p.write_text("".join(json.dumps(i) + "\n" for i in items))
        r = C.py(c, "scratch/final/check_pack_numbers.py", "--owner-allows-held-out-split", "--work", WORK,
                 allow_test=True, check=False)
        out = json.loads(r.stdout.split("\npack check")[0])
        assert r.returncode == 1 and out["items_differing"] == [items[k]["item_id"]] and out["items_matching"] == 13
        assert "FEE" not in r.stdout and "00" not in r.stdout.replace(items[k]["item_id"], "")   # no text, no numbers
    finally:
        p.write_text(saved)
    r = C.py(c, "scratch/final/check_pack_numbers.py", "--work", WORK, allow_test=True, check=False)
    assert r.returncode and "refused" in r.stdout + r.stderr                         # without the owner's switch


@pytest.mark.parametrize("bad", ["missing_one", "duplicate_one", "empty", "key_claim_not_in_split",
                                 "key_names_a_claim_twice"])
def test_t50_the_pre_run_pack_check_refuses_a_pack_that_does_not_cover_the_split_once(kept, bad):
    """Audit N01: the check counts from the pack's own items through the key, not from the key alone. A missing
    item, an item twice, an empty pack, a key item whose claim is not in the split and two key items naming one
    claim each exit 1, naming item ids and counts only (no text, no claim id)."""
    c, _ = kept
    p, k = c / WORK / "pack" / "items.jsonl", c / WORK / "key.json"
    saved_p, saved_k = p.read_text(), k.read_text()
    items, key = [json.loads(x) for x in saved_p.splitlines()], json.loads(saved_k)
    ids = [it["item_id"] for it in items]
    try:
        if bad == "missing_one":
            items = items[1:]
        elif bad == "duplicate_one":
            items = items + [items[0]]
        elif bad == "empty":
            items = []
        elif bad == "key_claim_not_in_split":
            key["items"][ids[0]]["explanation"] = "SYN-NOT-IN-THE-SPLIT"
        else:
            key["items"][ids[1]]["explanation"] = key["items"][ids[0]]["explanation"]
        p.write_text("".join(json.dumps(i) + "\n" for i in items))
        k.write_text(json.dumps(key))
        r = C.py(c, "scratch/final/check_pack_numbers.py", "--owner-allows-held-out-split", "--work", WORK,
                 allow_test=True, check=False)
    finally:
        p.write_text(saved_p)
        k.write_text(saved_k)
    assert r.returncode == 1 and "pack check FAILED" in r.stdout, r.stdout + r.stderr
    out = json.loads(r.stdout.split("\npack check")[0])
    w = out["pack_key_and_split"]
    assert w["ok"] is False
    assert {"missing_one": w["items_only_in_the_key"] == [ids[0]] and w["claims_of_the_split_no_pack_item_covers"] == 1,
            "duplicate_one": w["items_in_the_pack_more_than_once"] == [ids[0]],
            "empty": w["pack_is_empty"] and w["claims_of_the_split_no_pack_item_covers"] == 14,
            "key_claim_not_in_split": w["key_items_whose_claim_is_not_in_the_split"] == [ids[0]],
            "key_names_a_claim_twice": w["key_items_whose_claim_another_key_item_names"] == sorted(ids[:2])}[bad], w
    assert "SYN-" not in r.stdout and "FEE" not in r.stdout                     # no claim id, no text
