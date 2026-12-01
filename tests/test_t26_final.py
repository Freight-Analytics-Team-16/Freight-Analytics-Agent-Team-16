"""Task 26 sections 4 and 5 on SYNTHETIC items only: the reference import (SHA-256 check, corrections, review checks,
Codex's error rate) and the grouping and classification of disagreements."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import disagreements as D  # noqa: E402
import final_check as F  # noqa: E402
import import_reference as I  # noqa: E402

ITEMS = [{"item_id": "X1", "text": "LIFTGATE $45.00 BOL 88213", "numbers": [{"number_id": "#1", "as_written": "$45.00"},
                                                                          {"number_id": "#2", "as_written": "88213"}]},
         {"item_id": "X2", "text": "FUEL $10.00", "numbers": [{"number_id": "#1", "as_written": "$10.00"}]},
         {"item_id": "X3", "text": "SEE ATTACHED", "numbers": []}]
ANSWERS = [["X1", "#1", "$45.00", "MONEY", "COUNTED", "ACCESSORIAL", "YES", ""], ["X1", "#2", "88213", "ID", "", "", "", ""],
           ["X2", "#1", "$10.00", "MONEY", "COUNTED", "FUEL", "NO", ""], ["X3", "", "", "", "", "", "YES", ""]]


def _csv(p: Path, cols, rows) -> Path:
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    return p


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "ensure_ignored", lambda p: p.mkdir(parents=True, exist_ok=True))
    work = tmp_path / "work"
    (work / "pack").mkdir(parents=True)
    (work / "pack" / "items.jsonl").write_text("\n".join(json.dumps(i) for i in ITEMS))
    (work / "key.json").write_text(json.dumps({"split": "dev", "items": {i["item_id"]: {"explanation": i["item_id"]} for i in ITEMS}}))
    ans = _csv(tmp_path / "answers.csv", F.ANSWER_COLUMNS, ANSWERS)

    def args(review, corrections=(), unconverted=None, **kw):
        a = {"work": work, "answers": ans, "out": tmp_path / "out", "record": I.RECORD, "expected_sha": I.sha256(ans),
             "random_n": 1, "allow_unconverted": False,
             "review": _csv(tmp_path / "review.csv", I.REVIEW_COLUMNS, review),
             "corrections": _csv(tmp_path / "corr.csv", I.CORRECTION_COLUMNS, list(corrections)),
             "unconverted": _csv(tmp_path / "unc.csv", I.UNCONVERTED_COLUMNS, unconverted) if unconverted else None}
        return argparse.Namespace(**(a | kw))
    return args, work, tmp_path


REVIEW = [["X2", "NOT_SURE", "NEEDS_CHANGE"], ["X1", "RANDOM_CONFIDENT", "CORRECT"]]
CORR = [["X2", "#1", "claim", "NOT_HISTORY", "reviewer: paid before"]]


def test_corrections_make_the_reference_and_clear_dependent_cells(setup):
    args, _, tmp = setup
    rep = I.run(args(REVIEW, CORR))
    ref = list(csv.DictReader((tmp / "out" / "reference_answers.csv").open()))
    x2 = next(r for r in ref if r["item_id"] == "X2")
    assert (x2["claim"], x2["category"]) == ("NOT_HISTORY", "")              # category cleared: no longer counted
    assert rep["corrections"]["cells_changed_by_field"] == {"claim": 1}
    assert rep["codex_error_when_confident"]["items"] == {"k": 0, "n": 1, "share": 0.0, "ci95_percent": F.wilson(0, 1)}


def test_what_changed_to_not_money_clears_claim_and_category(setup):
    args, _, tmp = setup
    I.run(args(REVIEW, [["X2", "#1", "what", "ID", "reviewer: a reference number"]]))
    x2 = next(r for r in csv.DictReader((tmp / "out" / "reference_answers.csv").open()) if r["item_id"] == "X2")
    assert (x2["what"], x2["claim"], x2["category"]) == ("ID", "", "")


def test_a_changed_sha256_is_refused(setup):
    args, _, _ = setup
    with pytest.raises(SystemExit, match="SHA-256"):
        I.run(args(REVIEW, CORR, expected_sha="0" * 64))


def test_the_record_holds_the_sha256():
    assert I.recorded_sha(I.RECORD) == "889082b5fd00dbf03accf5b11ba9ffa4a4016c193eb4c577195e597910dfc612"


def test_test_split_needs_the_committed_manifest_and_the_recorded_sha(setup, monkeypatch):
    args, work, _ = setup
    k = json.loads((work / "key.json").read_text()) | {"split": "test"}
    (work / "key.json").write_text(json.dumps(k))
    with pytest.raises(SystemExit, match="expected-sha is for trials"):
        I.run(args(REVIEW, CORR))
    monkeypatch.setattr(I, "recorded_sha", lambda _r: I.sha256(args(REVIEW).answers))
    monkeypatch.setattr(I, "manifest_committed", lambda *a: "manifest is not committed")
    with pytest.raises(SystemExit, match="manifest is not committed"):
        I.run(args(REVIEW, CORR, expected_sha=None))


@pytest.mark.parametrize("review,corr,unc,msg", [
    ([["X1", "RANDOM_CONFIDENT", "CORRECT"]], [], None, "NOT_SURE items differ"),
    ([["X2", "NOT_SURE", "CORRECT"], ["X2", "NOT_SURE", "CORRECT"], ["X1", "RANDOM_CONFIDENT", "CORRECT"]], [], None, "listed 2 times"),
    ([["X2", "RANDOM_CONFIDENT", "CORRECT"]], [], None, "was not marked confident"),
    (REVIEW, [], None, "NEEDS_CHANGE but has no correction"),
    ([["X2", "NOT_SURE", "CORRECT"], ["X1", "RANDOM_CONFIDENT", "CORRECT"]], CORR, None, "its verdict is CORRECT"),
    (REVIEW, [["X2", "#1", "claim", "MAYBE", "s"]], None, "not allowed"),
    (REVIEW, [["X2", "#9", "claim", "CREDIT", "s"]], None, "not a number of the pack"),
    (REVIEW, [["X2", "#1", "claim", "CREDIT", ""]], None, "no source"),
    (REVIEW, [["X2", "#1", "category", "", "s"]], None, "COUNTED without a valid category"),
    (REVIEW, [], [["X2", "the second figure looks off", "which number?"]], "not turned into codes"),
    (REVIEW + [["X3", "RANDOM_CONFIDENT", "CORRECT"]], CORR, None, "2 RANDOM_CONFIDENT items, expected 1"),
])
def test_a_bad_review_or_correction_is_refused_with_the_problem(setup, review, corr, unc, msg):
    args, _, _ = setup
    with pytest.raises(SystemExit, match=msg):
        I.run(args(review, corr, unc))


def test_unconverted_items_are_allowed_only_on_request_and_reported(setup):
    args, _, _ = setup
    rep = I.run(args(REVIEW, [], [["X2", "the figure looks off", "which number?"]], allow_unconverted=True))
    assert rep["unconverted"] == {"rows": 1, "items": ["X2"]}


# --------------------------------------------------------------------------------------------------- disagreements
def _sys(view, text="LIFTGATE $45.00 BOL 88213", total="45.00"):
    from decimal import Decimal
    rows = [((9, 15), "#1", "$45.00"), ((20, 25), "#2", "88213")]
    return {"view": view, "rows": rows, "text": text, "sum": Decimal(total), "sent": False, "pks": ["a"]}


def C(m, claim, cats=()):
    return {"is_money": m, "claim": claim, "categories": set(cats)}


def test_each_differing_number_goes_to_one_group_money_first():
    h = {"is_money": True, "claim": "COUNTED", "category": "ACCESSORIAL"}
    assert D.condition(h, C(False, "NOT_COUNTED")) == "money"
    assert D.condition(h, C(True, "NOT_COUNTED")) == "claim"
    assert D.condition(h, C(True, "COUNTED", ["FUEL"])) == "category"
    assert D.condition(h, C(True, "COUNTED", ["ACCESSORIAL", "FUEL"])) is None
    assert D.condition(dict(h, claim="UNCLEAR"), C(False, "NOT_COUNTED")) is None


def test_groups_keep_the_reference_reason_and_the_phrasing():
    side = {"E1": _sys({"#1": C(True, "COUNTED", ["ACCESSORIAL"]), "#2": C(False, "NOT_COUNTED")}),
            "E2": _sys({"#1": C(True, "COUNTED", ["ACCESSORIAL"]), "#2": C(False, "NOT_COUNTED")})}
    key = {"A": {"explanation": "E1"}, "B": {"explanation": "E2"}}
    ref = {"#1": {"is_money": True, "claim": "NOT_COUNTED", "category": ""}, "#2": {"is_money": False, "claim": "NOT_COUNTED", "category": ""}}
    fine = {"#1": "NOT_HISTORY", "#2": "NOT_MONEY:ID"}
    gs = D.build_groups(key, side, {"A": ref, "B": ref}, {"A": fine, "B": fine})
    assert len(gs) == 1
    g = gs[0]
    assert (g["condition"], g["system_value"], g["reference_value"], g["items"], g["numbers"]) == ("claim", "COUNTED", "NOT_HISTORY", 2, 2)
    assert g["typical_phrasing"] == [("LIFTGATE", 2)]


def test_sum_only_group_when_every_number_agrees():
    side = {"E1": _sys({"#1": C(True, "COUNTED", ["ACCESSORIAL"]), "#2": C(False, "NOT_COUNTED")}, total="40.00")}
    ref = {"#1": {"is_money": True, "claim": "COUNTED", "category": "ACCESSORIAL"}, "#2": {"is_money": False, "claim": "NOT_COUNTED", "category": ""}}
    gs = D.build_groups({"A": {"explanation": "E1"}}, side, {"A": ref}, {"A": {"#1": "COUNTED", "#2": "NOT_MONEY:ID"}})
    assert [(g["condition"], g["items"]) for g in gs] == [("sum", 1)]


def _classify(tmp_path, groups, row):
    p = _csv(tmp_path / "c.csv", D.TEMPLATE_COLUMNS, [[g["group_id"], g["condition"], "", "", "", "", "", "", *row] for g in groups])
    return D.read_classification(p, groups)


G = [{"group_id": "G01", "condition": "claim"}]


@pytest.mark.parametrize("row,msg", [
    (["MAYBE", "", "", "", ""], "class 'MAYBE'"),
    (["INTERPRETATION", "", "", "", ""], "guideline_settles YES or NO"),
    (["INTERPRETATION", "YES", "REPORT_BOTH", "", ""], "KEEP_REFERENCE or USE_SYSTEM"),
    (["INTERPRETATION", "NO", "USE_SYSTEM", "", ""], "both ways are reported"),
    (["CODEX_SYSTEMATIC", "", "KEEP_REFERENCE", "", ""], "is corrected"),
    (["CODEX_SYSTEMATIC", "", "FIXED", "FUEL", ""], "not valid for a claim group"),
    (["PIPELINE_SYSTEMATIC", "", "USE_SYSTEM", "", ""], "never changes the reference"),
])
def test_a_bad_classification_is_refused(tmp_path, row, msg):
    with pytest.raises(SystemExit, match=msg):
        _classify(tmp_path, G, row)


def test_classification_defaults_and_unclassified_groups(tmp_path):
    assert _classify(tmp_path, G, ["INTERPRETATION", "NO", "", "", ""])["G01"]["resolution"] == "REPORT_BOTH"
    assert _classify(tmp_path, G, ["CODEX_SYSTEMATIC", "", "", "", ""])["G01"]["resolution"] == "USE_SYSTEM"
    assert _classify(tmp_path, G, ["ISOLATED", "", "", "", ""])["G01"]["resolution"] == "KEEP_REFERENCE"
    p = _csv(tmp_path / "one.csv", D.TEMPLATE_COLUMNS, [["G01", "claim", "", "", "", "", "", "", "ISOLATED", "", "", "", ""]])
    with pytest.raises(SystemExit, match="G02: not classified"):
        D.read_classification(p, G + [{"group_id": "G02", "condition": "money"}])
    with pytest.raises(SystemExit, match="sum-only"):
        _classify(tmp_path, [{"group_id": "G01", "condition": "sum"}], ["CODEX_SYSTEMATIC", "", "", "", ""])


def test_resolution_changes_only_the_group_cells_and_report_both_gives_two_variants():
    side = {"E1": _sys({"#1": C(True, "COUNTED", ["ACCESSORIAL"]), "#2": C(False, "NOT_COUNTED")})}
    key = {"A": {"explanation": "E1"}}
    view = {"A": {"#1": {"is_money": True, "claim": "NOT_COUNTED", "category": ""}, "#2": {"is_money": False, "claim": "NOT_COUNTED", "category": ""}}}
    groups = [{"group_id": "G01", "condition": "claim", "members": [["A", "#1"]]}]
    both = {"G01": {"resolution": "REPORT_BOTH", "fixed_value": ""}}
    assert D.resolve(view, side, key, groups, both, False) == view
    b = D.resolve(view, side, key, groups, both, True)
    assert b["A"]["#1"] == {"is_money": True, "claim": "COUNTED", "category": "ACCESSORIAL"} and b["A"]["#2"] == view["A"]["#2"]
    fixed = D.resolve(view, side, key, groups, {"G01": {"resolution": "FIXED", "fixed_value": "CREDIT"}}, False)
    assert fixed["A"]["#1"] == {"is_money": True, "claim": "CREDIT", "category": ""}
    assert view["A"]["#1"]["claim"] == "NOT_COUNTED"                            # the input is not changed


def test_trial_helpers_refuse_the_test_split(tmp_path):
    import simulate_classification as SC
    import simulate_review as SR
    (tmp_path / "key.json").write_text(json.dumps({"split": "test", "items": {}}))
    with pytest.raises(SystemExit, match="trials only"):
        SR.main(["--work", str(tmp_path), "--out", str(tmp_path / "o")])
    with pytest.raises(SystemExit, match="trials only"):
        SC.main(["--work", str(tmp_path), "--groups", str(tmp_path)])
