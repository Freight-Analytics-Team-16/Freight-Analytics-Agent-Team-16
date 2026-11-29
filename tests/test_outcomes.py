"""Tasks 37 and 38 on SYNTHETIC claims only: the outcome tables of method sections 7 and 8 (scratch/final/outcomes.py):
passed or sent for review as the page shows it, the four cells against the reference, by flag type and by model, the
balance amounts judged by arithmetic, and the silent misreads. Each test names the audit id it guards (T-07, T-08,
F-02, F-03 / A02, method 8.2)."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import final_check as F  # noqa: E402,F401  (puts scratch/eval and scratch/annotation on the path)
import outcomes as O  # noqa: E402

MONEY = lambda claim, cat="": {"is_money": True, "claim": claim, "category": cat}  # noqa: E731


def side(text, nums, view, total, state="PARSED", sent=None, types=(), model="claude-sonnet-5-5", due=None):
    """A synthetic system side of one claim: `nums` = [(id, raw)] found in `text` in order; `state` = the page state;
    `sent` = the routing (task-15) value, by default the page's."""
    rows, table, at = [], [], 0
    for nid, raw in nums:
        s = text.index(raw, at)
        at = s + len(raw)
        rows.append(((s, at), nid, raw))
        table.append({"id": nid, "raw": raw, "span": [s, at]})
    return {"view": view, "rows": rows, "text": text, "sum": None if total is None else Decimal(total),
            "sent": (state != "PARSED") if sent is None else sent, "pks": ["a"], "parse_state": state,
            "review_types": set(types), "reading_model": model, "stated_amount_due_id": due,
            "result": {"facts": {"number_table": {"numbers": table, "unrecognized": []}}}}


def V(claim, cats=(), money=True):
    return {"is_money": money, "claim": claim, "categories": set(cats)}


LIFT = side("LIFTGATE $45.00", [("#1", "$45.00")], {"#1": V("COUNTED", ["ACCESSORIAL"])}, "45.00")
REF_LIFT = {"#1": MONEY("COUNTED", "ACCESSORIAL")}
WRONG = {"#1": MONEY("NOT_COUNTED")}


def _table(items):
    key = {i: {"explanation": i} for i in items}
    ref = {i: r for i, (_, r, _) in items.items()}
    sides = {i: s for i, (s, _, _) in items.items()}
    fine = {i: f for i, (_, _, f) in items.items()}
    return O.outcome_table(ref, sides, key, fine)


def test_the_four_cells_follow_the_page_state():
    assert O.cell(LIFT, REF_LIFT) == "agree_passed"
    assert O.cell(dict(LIFT, parse_state="PARSED_FLAGGED"), REF_LIFT) == "agree_sent"
    assert O.cell(dict(LIFT, parse_state="NO_READING"), WRONG) == "differ_sent"
    assert O.cell(LIFT, WRONG) == "differ_passed"                         # the silent misread
    assert O.cell(LIFT, {"#1": MONEY("UNCLEAR")}) == "unclear_passed"


def test_a_claim_the_page_shows_as_parsed_is_passed_even_when_its_shipment_is_flagged():
    """F-03 / A02: the shipment flag is shown on another claim; this one is Parsed on the page, so it is passed and
    a different reading is a silent misread (before task 38 it was counted as sent for review)."""
    sib = dict(LIFT, parse_state="PARSED", sent=True)
    assert not O.sent_for_review(sib) and O.cell(sib, WRONG) == "differ_passed"
    t = _table({"A": (sib, WRONG, {"#1": "NOT_HISTORY"}), "B": (LIFT, REF_LIFT, {"#1": "COUNTED"})})
    assert t["parsed_on_page_but_shipment_flagged"] == 1 and t["silent_misreads"]["claims"] == 1


def test_model_unsure_is_flagged_on_the_page_so_sent_for_review():
    unsure = dict(LIFT, parse_state="PARSED_FLAGGED", review_types={"MODEL_UNSURE"})
    assert O.sent_for_review(unsure) and O.cell(unsure, WRONG) == "differ_sent"


def test_a_run_without_page_states_falls_back_to_the_routing_value():
    old = dict(LIFT, parse_state=None, sent=True)
    assert O.sent_for_review(old)


def test_table_by_type_and_model_with_four_distinct_counts():
    """T-07: four cells with 1 to 4 claims each, two models; every count is asserted, so a swapped cell fails."""
    items = {}
    for k in range(1):
        items[f"AP{k}"] = (LIFT, REF_LIFT, {"#1": "COUNTED"})
    for k in range(2):
        items[f"AS{k}"] = (dict(LIFT, parse_state="PARSED_FLAGGED", review_types={"MISSING"}), REF_LIFT, {"#1": "COUNTED"})
    for k in range(3):
        items[f"DS{k}"] = (dict(LIFT, parse_state="PARSED_FLAGGED", review_types={"TWO_READINGS", "MISSING"}), WRONG, {"#1": "NOT_HISTORY"})
    for k in range(4):
        items[f"DP{k}"] = (dict(LIFT, reading_model="local:gemma4:e2b-it-q4_K_M"), WRONG, {"#1": "NOT_HISTORY"})
    t = _table(items)
    assert t["cells"] == {"agree_passed": 1, "agree_sent": 2, "differ_sent": 3, "differ_passed": 4,
                          "unclear_sent": 0, "unclear_passed": 0}
    assert t["by_review_type"]["Missing"] == {"agree_passed": 0, "agree_sent": 2, "differ_sent": 3, "differ_passed": 0,
                                              "unclear_sent": 0, "unclear_passed": 0}
    assert t["by_review_type"]["Two possible readings"]["differ_sent"] == 3
    assert t["by_review_type"]["(no flag)"] == {"agree_passed": 1, "agree_sent": 0, "differ_sent": 0, "differ_passed": 4,
                                                "unclear_sent": 0, "unclear_passed": 0}
    assert t["by_reading_model"]["local:gemma4:e2b-it-q4_K_M"]["differ_passed"] == 4
    assert t["by_reading_model"]["claude-sonnet-5-5"] == {"agree_passed": 1, "agree_sent": 2, "differ_sent": 3,
                                                          "differ_passed": 0, "unclear_sent": 0, "unclear_passed": 0}
    assert t["silent_misreads"]["claims"] == 4 and t["silent_misreads"]["reading_differs_passed"] == 4
    md = "\n".join(O.outcome_md("hybrid", t))
    assert "| Reading agrees | 1 | 2 |" in md and "| Reading differs | **4** (silent misread) | 3 |" in md
    assert "| local:gemma4:e2b-it-q4_K_M | 0 | 0 | 0 | 4 | 0 | 0 |" in md            # the by-model table is drawn


BAL_TEXT = "LIFTGATE $45.00 FUEL $5.00 BALANCE DUE $50.00"
BAL_NUMS = [("#1", "$45.00"), ("#2", "$5.00"), ("#3", "$50.00")]
BAL_VIEW = {"#1": V("COUNTED", ["ACCESSORIAL"]), "#2": V("COUNTED", ["FUEL"]), "#3": V("NOT_COUNTED")}
BAL_REF = {"#1": MONEY("COUNTED", "ACCESSORIAL"), "#2": MONEY("COUNTED", "FUEL"), "#3": MONEY("NOT_COUNTED")}
BAL_FINE = {"#1": "COUNTED", "#2": "COUNTED", "#3": "NOT_TOTAL"}


@pytest.mark.parametrize("word", ["BALANCE", "BAL", "DUE", "OWED", "OWING", "OWE"])
def test_each_of_the_six_words_marks_a_balance(word):
    """T-08: all six words of method 7.4."""
    text = f"LIFTGATE $45.00 {word} $45.00"
    s = side(text, [("#1", "$45.00"), ("#2", "$45.00")], {}, "45.00")
    assert O.balance_numbers(s) == [("#2", "$45.00")]


def test_a_balance_word_four_words_before_the_number_does_not_count():
    """T-08: three preceding words only."""
    s = side("BALANCE ONE TWO THREE $45.00", [("#1", "$45.00")], {}, "45.00")
    assert O.balance_numbers(s) == []


def test_not_total_that_adds_up_checks_role_and_total():
    """Method 8.2: NOT_TOTAL and the arithmetic holds (45 + 5 = 50): role recognised and the counted sum."""
    good = side(BAL_TEXT, BAL_NUMS, BAL_VIEW, "50.00", due="#3")
    missed = side(BAL_TEXT, BAL_NUMS, BAL_VIEW, "45.00", due="#1")      # another number named as the amount due
    b = _table({"A": (good, BAL_REF, BAL_FINE), "B": (missed, BAL_REF, BAL_FINE)})["balance"]
    assert b["by_reference_code"] == {"NOT_TOTAL": 2} and b["balance_amounts"] == 2
    assert b["not_total"]["adds_up"] == {"n": 2, "role_recognised": 1, "total_reflects_it": 1}
    assert b["not_total"]["does_not_add_up"]["n"] == 0


def test_not_total_that_does_not_add_up_must_be_sent_and_passing_it_is_a_silent_misread():
    """Method 8.2: NOT_TOTAL but 45 + 5 != 60: the correct result is sent for review; passed is a silent misread."""
    text = "LIFTGATE $45.00 FUEL $5.00 BALANCE DUE $60.00"
    nums = [("#1", "$45.00"), ("#2", "$5.00"), ("#3", "$60.00")]
    t = _table({"A": (side(text, nums, BAL_VIEW, "50.00", state="PARSED_FLAGGED"), BAL_REF, BAL_FINE),
                "B": (side(text, nums, BAL_VIEW, "50.00"), BAL_REF, BAL_FINE)})
    assert t["balance"]["not_total"]["does_not_add_up"] == {"n": 2, "sent_for_review": 1, "passed_silent_misread": 1}
    assert t["silent_misreads"]["claims"] == 1 and t["silent_misreads"]["balance_not_total_does_not_add_up_passed"] == 1


def test_counted_balance_checks_only_the_total():
    """T-08 / method 8.2: COUNTED: only whether the counted sum equals the balance, whatever the arithmetic."""
    text = "LIFTGATE $45.00 BALANCE DUE $60.00"
    nums = [("#1", "$45.00"), ("#2", "$60.00")]
    ref = {"#1": MONEY("NOT_COUNTED"), "#2": MONEY("COUNTED", "NO_CHARGE_NAMED")}
    fine = {"#1": "NOT_HISTORY", "#2": "COUNTED"}
    view = {"#1": V("NOT_COUNTED"), "#2": V("COUNTED", ["NO_CHARGE_NAMED"])}
    t = _table({"A": (side(text, nums, view, "60.00"), ref, fine), "B": (side(text, nums, view, "45.00"), ref, fine)})
    assert t["balance"]["counted"] == {"n": 2, "role_recognised": 0, "total_reflects_it": 1}
    assert t["silent_misreads"]["balance_not_total_does_not_add_up_passed"] == 0


def test_unclear_balance_passed_is_a_silent_misread():
    text = "LIFTGATE $45.00 BALANCE DUE $60.00"
    nums = [("#1", "$45.00"), ("#2", "$60.00")]
    view = {"#1": V("COUNTED", ["ACCESSORIAL"]), "#2": V("NOT_COUNTED")}
    ref = {"#1": MONEY("COUNTED", "ACCESSORIAL"), "#2": MONEY("UNCLEAR")}
    fine = {"#1": "COUNTED", "#2": "UNCLEAR"}
    t = _table({"A": (side(text, nums, view, "45.00", state="PARSED_FLAGGED"), ref, fine),
                "B": (side(text, nums, view, "45.00"), ref, fine)})
    assert t["balance"]["unclear"] == {"n": 2, "sent_for_review": 1, "passed_silent_misread": 1}
    assert t["cells"]["unclear_passed"] == 1
    assert t["silent_misreads"]["claims"] == 1 and t["silent_misreads"]["balance_unclear_passed"] == 1


def test_a_claim_without_a_reading_and_a_balance_does_not_crash():
    """F-02: no reading (sum None) and a balance marked NOT_TOTAL or COUNTED: 'total reflects it' is false, nothing
    raises (before task 38: TypeError, NoneType - Decimal)."""
    none = side(BAL_TEXT, BAL_NUMS, {}, None, state="NO_READING")
    t = _table({"A": (none, BAL_REF, BAL_FINE),
                "B": (side(BAL_TEXT, BAL_NUMS, {}, None, state="NO_READING"),
                      dict(BAL_REF, **{"#3": MONEY("COUNTED", "NO_CHARGE_NAMED")}), dict(BAL_FINE, **{"#3": "COUNTED"}))})
    assert t["balance"]["not_total"]["adds_up"] == {"n": 1, "role_recognised": 0, "total_reflects_it": 0}
    assert t["balance"]["counted"] == {"n": 1, "role_recognised": 0, "total_reflects_it": 0}


def test_no_addable_amounts_is_its_own_line_not_a_failure_to_add_up():
    """Method 8.2 point 4: the balance is the only amount (or the others are not counted)."""
    text = "BALANCE DUE $60.00"
    s = side(text, [("#1", "$60.00")], {"#1": V("NOT_COUNTED")}, "0", state="PARSED_FLAGGED")
    t = _table({"A": (s, {"#1": MONEY("NOT_COUNTED")}, {"#1": "NOT_TOTAL"})})
    nt = t["balance"]["not_total"]
    assert nt["no_addable_amounts"] == {"n": 1, "sent_for_review": 1} and nt["does_not_add_up"]["n"] == 0
    assert t["balance"]["no_addable_amounts"] == {"n": 1, "by_reference_code": {"NOT_TOTAL": 1}}


def test_a_credit_counts_with_its_sign_and_tax_ratio_is_reported():
    """Method 8.2: CREDIT amounts are subtracted; 1.03 to 1.07 times the addable amounts is counted apart."""
    text = "LIFTGATE $60.00 CREDIT $10.00 BALANCE DUE $50.00"
    nums = [("#1", "$60.00"), ("#2", "$10.00"), ("#3", "$50.00")]
    ref = {"#1": MONEY("COUNTED", "ACCESSORIAL"), "#2": MONEY("CREDIT"), "#3": MONEY("NOT_COUNTED")}
    t = _table({"A": (side(text, nums, {}, "50.00"), ref, {"#1": "COUNTED", "#2": "CREDIT", "#3": "NOT_TOTAL"})})
    assert t["balance"]["not_total"]["adds_up"]["n"] == 1
    text2 = "LIFTGATE $100.00 BALANCE DUE $105.00"
    nums2 = [("#1", "$100.00"), ("#2", "$105.00")]
    ref2 = {"#1": MONEY("COUNTED", "ACCESSORIAL"), "#2": MONEY("NOT_COUNTED")}
    t2 = _table({"A": (side(text2, nums2, {}, "100.00", state="PARSED_FLAGGED"), ref2, {"#1": "COUNTED", "#2": "NOT_TOTAL"})})
    assert t2["balance"]["ratio_1_03_to_1_07"] == {"n": 1, "sent_for_review": 1, "passed": 0}
    assert t2["balance"]["not_total"]["does_not_add_up"] == {"n": 1, "sent_for_review": 1, "passed_silent_misread": 0}


def test_the_markdown_uses_the_page_words_and_counts_only():
    t = _table({"A": (LIFT, REF_LIFT, {"#1": "COUNTED"})})
    md = "\n".join(O.outcome_md("sonnet", t))
    assert "Sent for review" in md and "Passed" in md and "silent misread" in md
    assert "explanation" not in md.lower() and "LIFTGATE" not in md and "45.00" not in md
