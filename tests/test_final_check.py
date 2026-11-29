"""Task 25 section 3.2: the final-check script (scratch/final/final_check.py) on SYNTHETIC items only: selection sizes of
method 3.2, answer-file validation, the G8 comparison, the gates, and the adjudication workbook round trip (blind
order, OWN answers)."""

from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import final_check as F  # noqa: E402


def ids(prefix, n):
    return [f"{prefix}{i:03d}" for i in range(n)]


@pytest.mark.parametrize("nd,nu,rule,chosen", [
    (10, 20, "all disagreements and all not-sure items", (10, 20, 15)),
    (60, 40, "all disagreements; not-sure items sampled", (60, 15, 15)),
    (90, 40, "all disagreements, no not-sure items (beyond 1.5 h, within the 2 h limit)", (90, 0, 15)),
    (200, 40, "disagreements sampled at the 2 h limit", (105, 0, 15)),
])
def test_selection_follows_method_3_2(nd, nu, rule, chosen):
    groups = {"disagree": ids("D", nd), "unsure": ids("U", nu), "agreed": ids("A", 300)}
    out, stats = F.select(groups)
    assert stats["rule"] == rule
    assert (stats["chosen"]["disagree"], stats["chosen"]["unsure"], stats["chosen"]["agreed"]) == chosen
    assert len(out) == sum(chosen) <= F.HARD_LIMIT and len(set(out)) == len(out)
    assert F.select(groups)[0] == out                     # fixed seed: the same draw every time


def test_selection_with_few_agreed_items_takes_them_all():
    out, stats = F.select({"disagree": ["D1"], "unsure": [], "agreed": ["A1", "A2"]})
    assert stats["chosen"] == {"disagree": 1, "unsure": 0, "agreed": 2}


ITEMS = [{"item_id": "X1", "text": "LIFTGATE $45.00 BOL 88213", "numbers": [{"number_id": "#1", "as_written": "$45.00"},
                                                                          {"number_id": "#2", "as_written": "88213"}]},
         {"item_id": "X2", "text": "SEE ATTACHED", "numbers": []}]


def write_answers(tmp_path, rows):
    p = tmp_path / "answers.csv"
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(F.ANSWER_COLUMNS)
        w.writerows(rows)
    return p


GOOD = [["X1", "#1", "$45.00", "MONEY", "COUNTED", "ACCESSORIAL", "YES", ""], ["X1", "#2", "88213", "ID", "", "", "", ""],
        ["X2", "", "", "", "", "", "NO", "no numbers"]]


def test_answers_are_read_and_validated(tmp_path):
    ans = F.read_answers(write_answers(tmp_path, GOOD), ITEMS)
    assert ans["X1"]["confident"] is True and ans["X2"]["confident"] is False
    assert F.external_view(ans["X1"]) == {"#1": {"is_money": True, "claim": "COUNTED", "category": "ACCESSORIAL"},
                                          "#2": {"is_money": False, "claim": "NOT_COUNTED", "category": ""}}


@pytest.mark.parametrize("rows,msg", [
    (GOOD[:1] + GOOD[2:], "missing answer"),
    (GOOD + [GOOD[0]], "answered twice"),
    ([["X1", "#1", "$45.00", "MONEY", "MAYBE", "", "YES", ""]] + GOOD[1:], "claim 'MAYBE'"),
    (GOOD + [["X9", "#1", "1", "ID", "", "", "YES", ""]], "not in the pack"),
    ([["X1", "#1", "$45.00", "MONEY", "COUNTED", "ACCESSORIAL", "", ""]] + GOOD[1:], "no confident"),
])
def test_a_bad_answers_file_is_rejected_with_the_problem(tmp_path, rows, msg):
    with pytest.raises(SystemExit, match=msg):
        F.read_answers(write_answers(tmp_path, rows), ITEMS)


def sys_e(claim="COUNTED", cats=("ACCESSORIAL",), total="45.00", text="LIFTGATE $45.00 BOL 88213", pks=("P1",), sent=False):
    return {"view": {"#1": {"is_money": True, "claim": claim, "categories": set(cats)},
                     "#2": {"is_money": False, "claim": "NOT_COUNTED", "categories": set()}},
            "sum": Decimal(total) if total is not None else None, "sent": sent,
            "rows": [((0, 6), "#1", "$45.00"), ((10, 15), "#2", "88213")], "text": text, "pks": list(pks), "shipment_key": "S1"}


REF = {"#1": {"is_money": True, "claim": "COUNTED", "category": "ACCESSORIAL"},
       "#2": {"is_money": False, "claim": "NOT_COUNTED", "category": ""}}


def test_differences_are_the_g8_conditions():
    assert F.differences(sys_e(), REF) == []
    assert F.differences(sys_e(cats=("FUEL",)), REF) == ["#1:category"]
    assert F.differences(sys_e(claim="NOT_COUNTED", total="0"), REF) == ["#1:claim", "sum"]
    unclear = REF | {"#1": {"is_money": True, "claim": "UNCLEAR", "category": ""}}
    assert F.differences(sys_e(claim="NOT_COUNTED", total="0"), unclear) == []      # Unclear is G1, not G8


def test_gates_follow_the_task_15_strict_definition():
    assert F.gates(sys_e(), REF) == []
    assert F.gates(sys_e(), REF | {"#1": REF["#1"] | {"category": "NO_CHARGE_NAMED"}}) == ["G3", "G8"]
    assert "G6" in F.gates(sys_e(text="LIFTGATE $45.00 + GST"), REF)
    assert "G7" in F.gates(sys_e(pks=("P1", "P1")), REF)
    assert "G1" in F.gates(sys_e(), REF | {"#1": {"is_money": True, "claim": "UNCLEAR", "category": ""}})


def test_classify_puts_each_item_in_one_group():
    key = {"X1": {"explanation": "e1"}, "X2": {"explanation": "e2"}, "X3": {"explanation": "e3"}}
    side = {"e1": sys_e(), "e2": sys_e(cats=("FUEL",)), "e3": sys_e()}
    ans = {"numbers": {"#1": {"what": "MONEY", "claim": "COUNTED", "category": "ACCESSORIAL"},
                       "#2": {"what": "ID", "claim": "", "category": ""}}, "confident": True, "note": ""}
    ext = {"X1": ans, "X2": ans, "X3": ans | {"confident": False}}
    assert F.classify(side, ext, key) == {"disagree": ["X2"], "unsure": ["X3"], "agreed": ["X1"]}


def test_workbook_round_trip_is_blind_and_reads_every_choice(tmp_path):
    key = {"X1": {"explanation": "e1"}, "X2": {"explanation": "e2"}}
    side = {"e1": sys_e(cats=("FUEL",)), "e2": sys_e(claim="NOT_COUNTED", total="0")}
    ans = {"numbers": {"#1": {"what": "MONEY", "claim": "COUNTED", "category": "ACCESSORIAL"},
                       "#2": {"what": "ID", "claim": "", "category": ""}}, "confident": True, "note": ""}
    ext = {"X1": ans, "X2": ans}
    F.write_workbook(tmp_path, ["X1", "X2"], side, ext, key, members=2)
    order = json.loads((tmp_path / "adjudication_key.json").read_text())
    from openpyxl import load_workbook
    wb = load_workbook(tmp_path / "adjudication_workbook.xlsx")
    ws = wb["Items"]
    header = [c.value for c in ws[1]]
    assert "system" not in " ".join(str(h) for h in header).lower() and "external" not in " ".join(str(h) for h in header).lower()
    rows = list(ws.iter_rows(min_row=2))
    # X1: pick the external answer; X2: OWN, with values on every row and a reason
    rows[0][11].value = "2" if order["X1"]["answer_1"] == "system" else "1"
    rows[2][11].value, rows[2][15].value = "OWN", "the text names a credit"
    for r, vals in ((rows[2], ("Money", "Credit", "")), (rows[3], ("Not money", "", ""))):
        r[12].value, r[13].value, r[14].value = vals
    wb.save(tmp_path / "filled.xlsx")
    res = F.read_workbook(tmp_path / "filled.xlsx", ["X1", "X2"], side, ext, key, order)
    assert res["X1"]["choice"] == "external" and res["X1"]["reference"]["#1"]["category"] == "ACCESSORIAL"
    assert res["X2"]["choice"] == "own" and res["X2"]["reference"]["#1"]["claim"] == "CREDIT"
    assert F.ref_sum(res["X2"]["reference"], side["e2"]["rows"]) == Decimal("-45.00")


def test_own_without_reason_or_values_is_rejected(tmp_path):
    key = {"X1": {"explanation": "e1"}}
    side = {"e1": sys_e()}
    ans = {"numbers": {"#1": {"what": "MONEY", "claim": "COUNTED", "category": "ACCESSORIAL"},
                       "#2": {"what": "ID", "claim": "", "category": ""}}, "confident": False, "note": ""}
    F.write_workbook(tmp_path, ["X1"], side, {"X1": ans}, key, members=1)
    from openpyxl import load_workbook
    wb = load_workbook(tmp_path / "adjudication_workbook.xlsx")
    wb["Items"]["L2"] = "OWN"
    wb.save(tmp_path / "filled.xlsx")
    order = json.loads((tmp_path / "adjudication_key.json").read_text())
    with pytest.raises(SystemExit, match="OWN without a reason"):
        F.read_workbook(tmp_path / "filled.xlsx", ["X1"], side, {"X1": ans}, key, order)


def test_the_test_split_is_refused_without_both_owner_switches(monkeypatch):
    monkeypatch.delenv("FL_ALLOW_TEST_SPLIT", raising=False)
    with pytest.raises(SystemExit, match="refused"):
        F.load_split("test", owner_allows=True)
    monkeypatch.setenv("FL_ALLOW_TEST_SPLIT", "1")
    with pytest.raises(SystemExit, match="refused"):
        F.load_split("test", owner_allows=False)


def test_codes_file_lists_every_allowed_code():
    md = F.codes_markdown()
    assert all(c in md for c in ("MONEY", "NOT_HISTORY", "NO_CHARGE_NAMED", "PENDING", "YES"))


def test_reading_from_reference_is_built_from_the_reference_only():
    """Task 38 (A03): see tests/test_t38_scoring.py for the run through the roll-up; here the reading alone."""
    res = {"record_id": "x", "facts": {"source": {"shipment_key": "S1"}, "parse_status": "NO_SUBMISSION", "reading": None,
                                       "number_table": {"numbers": [{"id": "#1", "raw": "$12.00", "span": [0, 6]}],
                                                        "unrecognized": []}},
           "judgment": {"flags": [{"code": "RUN.SUBMIT.NONE"}], "recommendation": "HUMAN_REVIEW"}}
    out = F.reading_from_reference(res, {"#1": {"is_money": True, "claim": "COUNTED", "category": "FUEL"}})
    j = out["facts"]["reading"]["numbers"][0]
    assert (j["kind"], j["status"], j["charge_codes"]) == ("CHARGE_AMOUNT", "CLAIMED", ["FUEL.SURCHARGE"])
    assert out["facts"]["parse_status"] == "PASSED_CHECKS" and out["judgment"]["flags"] == []
    assert res["facts"]["reading"] is None                                     # the input is not changed

