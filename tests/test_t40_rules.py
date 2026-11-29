"""Task 40 part 1: code never takes an amount out of the shipment total across claims. Synthetic text and amounts only.

What is protected:
 - config/rules.yaml carries the values set before the freeze (the tests of the other files start from each switch's
   first value, tests/conftest.py; this file reads the file itself);
 - under those values every amount a claim asks for is counted, also for an exact repeat (same time, same wording,
   same amount), a replacement word, a later amount 1.03 to 1.07 times the earlier one;
 - every relation is a typed flag (one of the six existing review types) and, where its other reading leaves counted
   lines out, a suggestion that is in no total;
 - the strict case (same wording, same amounts, entered within the window) and the general case are told apart;
 - what does not change: the reading of each number inside one claim, and copies of one dispute on several order rows.
"""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
import yaml

from freight_lineitems import ledger
from freight_lineitems.config import CONFIG_DIR, RULES
from freight_lineitems.flag_types import CODES
from freight_lineitems.terms import FLAG_TYPES, TERMS

from rollup_helpers import C, DAY1, DAY2, X, codes, expl, roll, status

LIFT, PT, DET = "ACCESSORIAL.LIFTGATE", "PENDING.PURCHASED_TRANSPORTATION", "DETENTION_STORAGE.DRIVER_DETENTION"
FILE = yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text())     # the file itself, not the patched RULES
T40 = {"same_charge_later": "add", "balance_due_ratio": "review", "suspected_duplicate": "flag"}


@pytest.fixture(autouse=True)
def t40_switches(monkeypatch):
    for k, v in T40.items():
        monkeypatch.setitem(RULES["rollup"], k, v)


def flag(sh, code):
    return next(f for f in sh["flags"] if f["code"] == code)


def test_rules_yaml_holds_the_values_set_before_the_freeze():
    r = FILE["rollup"]
    assert {k: r[k] for k in T40} == T40
    assert r["duplicate_window_minutes"] == 10
    assert FILE["flags"]["SHIP.ROLLUP.SAME_CHARGE_ADDED"]["severity"] == "attention"
    assert FILE["flags"]["SHIP.ROLLUP.SUSPECTED_DUPLICATE"]["severity"] == "attention"


def test_the_two_codes_use_an_existing_type_and_no_type_was_added():
    assert list(FLAG_TYPES) == ["NO_READING", "SUSPECTED_MALICIOUS", "MODEL_UNSURE", "TWO_READINGS", "MISSING", "INCONSISTENT"]
    for code in ("SHIP.ROLLUP.SAME_CHARGE_ADDED", "SHIP.ROLLUP.SUSPECTED_DUPLICATE", "SHIP.ROLLUP.RATIO_FOR_REVIEW",
                 "SHIP.ROLLUP.SAME_AMOUNT_EARLIER"):
        assert CODES[code]["type"] == "TWO_READINGS"
    assert CODES["SHIP.ROLLUP.SUSPECTED_DUPLICATE"]["reason"].startswith("Suspected duplicate")
    assert CODES["SHIP.ROLLUP.SAME_CHARGE_ADDED"]["reason"].startswith("Possible relation")


def test_the_same_charge_again_counts_both_and_is_a_flag_and_a_suggestion():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    assert status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"} and sh["new_total"] == "225.00"
    f = flag(sh, "SHIP.ROLLUP.SAME_CHARGE_ADDED")
    assert f["severity"] == "attention" and f["review_type"] == "TWO_READINGS" and f["evidence"][0]["same_amount"] is False
    assert sh["recommendation"] == "HUMAN_REVIEW"
    [s] = sh["suggestions"]
    assert s["flag"] == "SHIP.ROLLUP.SAME_CHARGE_ADDED" and s["strength"] == "POSSIBLE" and s["removes"] == ["a:#1"]
    assert s["amount"] == "-50.00" and s["counted"] is False and s["claim"] == "b"


def test_a_replacement_word_takes_nothing_out():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("REVISED LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    assert sh["new_total"] == "225.00" and "SUPERSEDED" not in status(sh).values()
    assert flag(sh, "SHIP.ROLLUP.SAME_CHARGE_ADDED")["evidence"][0]["replacement_word"] == "REVISED"


def test_an_exact_repeat_minutes_apart_counts_twice_and_is_the_strict_case():
    """Same wording, same amount, two minutes apart: both count; SUSPECTED_DUPLICATE, one suggestion (strict), and no
    second flag for the same pair."""
    sh = roll(expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY1 + timedelta(minutes=2), rid="b"))
    assert status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"} and sh["default_change"] == "150.00"
    f = flag(sh, "SHIP.ROLLUP.SUSPECTED_DUPLICATE")
    assert f["review_type"] == "TWO_READINGS" and f["severity"] == "attention"
    assert f["evidence"][0]["duplicate_of"] == "a" and f["evidence"][0]["minutes_apart"] == "2.0"
    assert "2.0 minutes" in f["reason"]
    assert not {"SHIP.ROLLUP.SAME_CHARGE_ADDED", "SHIP.ROLLUP.SAME_AMOUNT_EARLIER"} & set(codes(sh))
    ledger.annotate_shipment(sh)             # the output layer adds the words a reviewer reads
    [s] = sh["suggestions"]
    assert s["strength"] == "STRICT" and s["removes"] == ["b:#1"] and s["amount"] == "-75.00" and s["counted"] is False
    assert s["strength_label"] == TERMS["suggestions"]["strength"]["STRICT"]["label"]
    assert s["review_type"] == "TWO_READINGS" and "claim 1" in s["reason"] and "75.00" in s["reason"]


@pytest.mark.parametrize("minutes, strict", [(0, True), (10, True), (10.5, False), (60 * 24, False)])
def test_the_window_decides_strict_or_general(minutes, strict):
    sh = roll(expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY1 + timedelta(minutes=minutes), rid="b"))
    assert sh["default_change"] == "150.00"
    assert ("SHIP.ROLLUP.SUSPECTED_DUPLICATE" in codes(sh)) is strict
    assert ("SHIP.ROLLUP.SAME_CHARGE_ADDED" in codes(sh)) is not strict
    assert [s["strength"] for s in sh["suggestions"]] == ["STRICT" if strict else "POSSIBLE"]


def test_other_wording_or_another_amount_close_in_time_is_not_the_strict_case():
    near = DAY1 + timedelta(minutes=1)
    other_words = roll(expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
                       expl("LIFTGATE FEE $75.00", [C("#1", [LIFT], "LIFTGATE FEE")], 2, near, rid="b"))
    other_amount = roll(expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
                        expl("LIFTGATE $95.00", [C("#1", [LIFT], "LIFTGATE")], 2, near, rid="b"))
    for sh in (other_words, other_amount):
        assert "SHIP.ROLLUP.SUSPECTED_DUPLICATE" not in codes(sh) and "SHIP.ROLLUP.SAME_CHARGE_ADDED" in codes(sh)
        assert sh["lines"][0]["status"] == sh["lines"][1]["status"] == "COUNTED"


def test_suspected_duplicate_off_is_the_behaviour_before_task_40(monkeypatch):
    monkeypatch.setitem(RULES["rollup"], "suspected_duplicate", "off")
    sh = roll(expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY1 + timedelta(minutes=2), rid="b"))
    assert "SHIP.ROLLUP.SUSPECTED_DUPLICATE" not in codes(sh) and "SHIP.ROLLUP.SAME_CHARGE_ADDED" in codes(sh)


def test_a_later_amount_slightly_above_the_earlier_one_counts_both():
    sh = roll(expl("TRANSPORTATION FEE - $44.00", [C("#1", [PT], "TRANSPORTATION FEE")], 1, DAY1, rid="a"),
              expl("BALANCE DUE $46.20", [C("#1", [], "")], 2, DAY2, rid="b"))
    assert status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"} and sh["default_change"] == "90.20"
    f = flag(sh, "SHIP.ROLLUP.RATIO_FOR_REVIEW")
    assert f["review_type"] == "TWO_READINGS"
    s = next(s for s in sh["suggestions"] if s["flag"] == "SHIP.ROLLUP.RATIO_FOR_REVIEW")
    assert s["removes"] == ["a:#1"] and s["amount"] == "-44.00" and s["strength"] == "POSSIBLE"


def test_inside_one_claim_the_reading_stands_whatever_it_counts():
    """Not changed by task 40: what each number of a claim is comes from the reading. BALANCE DUE 1.05 times an
    earlier amount of the same text: code takes neither amount out and adds neither."""
    text = "SURCHARGE $20.00 BALANCE DUE $21.00"
    only_due = roll(expl(text, [X("#1"), C("#2", [PT], "SURCHARGE")], 1, DAY1, rid="a"))
    both = roll(expl(text, [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1, DAY1, rid="a"))
    only_first = roll(expl(text, [C("#1", [PT], "SURCHARGE"), X("#2")], 1, DAY1, rid="a"))
    assert only_due["default_change"] == "21.00" and both["default_change"] == "41.00" and only_first["default_change"] == "20.00"
    for sh in (only_due, both, only_first):
        assert all(ln["status"] == "COUNTED" and not ln["added_by_code"] for ln in sh["lines"])
        assert "SHIP.ROLLUP.RATIO_FOR_REVIEW" in codes(sh)
    assert [s["removes"] for s in both["suggestions"]] == [["a:#1"]]      # leave the earlier amount out
    assert only_due["suggestions"] == [] and only_first["suggestions"] == []   # their other reading adds an amount


def test_a_total_a_rate_and_an_amount_already_paid_stay_out_as_the_reading_says():
    sh = roll(expl("DETENTION 2 HRS AT $40.00 = $80.00 PAID $30.00", [
        ("#1", [], "QUANTITY", "NONE", "HRS"), ("#2", [], "RATE", "NONE", "AT"),
        C("#3", [DET], "DETENTION"), ("#4", [DET], "CHARGE_AMOUNT", "PAID", "PAID")], 1, DAY1, rid="a"))
    assert sh["default_change"] == "80.00" and [ln["number_id"] for ln in sh["lines"]] == ["#3"]


def test_a_credit_still_subtracts():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("CREDIT DETENTION $20.00", [("#1", [DET], "CHARGE_AMOUNT", "CLAIMED", "DETENTION", True)], 2, DAY2, rid="b"))
    assert sh["default_change"] == "30.00"


def test_a_suggestion_is_in_no_total_and_every_one_names_counted_lines():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"),
              expl("DETENTION $75.00", [C("#1", [DET], "DETENTION")], 3, DAY2 + timedelta(days=1), rid="c"))
    ledger.annotate_shipment(sh)
    counted = {ln["line_id"]: Decimal(ln["amount"]) for ln in sh["lines"] if ln["status"] == "COUNTED"}
    assert Decimal(sh["default_change"]) == sum(counted.values()) == Decimal("200.00")
    assert {s["flag"] for s in sh["suggestions"]} == {"SHIP.ROLLUP.SAME_CHARGE_ADDED", "SHIP.ROLLUP.SAME_AMOUNT_EARLIER"}
    for s in sh["suggestions"]:
        assert not s["counted"] and set(s["removes"]) <= set(counted)
        assert Decimal(s["amount"]) == -sum(counted[x] for x in s["removes"])
    assert len({s["key"] for s in sh["suggestions"]}) == len(sh["suggestions"])


def test_the_ledger_has_no_void_and_ends_at_the_new_total():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00 UPDATED", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    ledger.annotate_shipment(sh)
    assert [e["action"] for e in sh["ledger"][1:]] == ["PROCESS", "PROCESS"] and ledger.check(sh) == []
    assert sh["ledger"][-1]["balance"] == sh["new_total"] == "225.00"
    [s] = sh["suggestions"]
    assert s["ledger_entry"] == ["L1"] and s["key"] == "SHIP.ROLLUP.SAME_CHARGE_ADDED|a:#1"
    f = flag(sh, "SHIP.ROLLUP.SAME_CHARGE_ADDED")
    assert f["review_claim"] == ["b"]


def test_copies_of_one_dispute_on_several_order_rows_are_still_one_claim():
    """Not changed by task 40: rows with the same shipment, Event Date and wording are one claim, read once."""
    from freight_lineitems.records import group_explanations
    from helpers import record
    rows = [record("LIFTGATE $75.00", "75", rid=f"syn#r{k}", pk=f"P{k}") for k in (1, 2, 3)]
    for k, r in enumerate(rows):
        r.row_number = k + 1
    groups = group_explanations(rows)
    assert [len(g) for g in groups] == [3]
    later = record("LIFTGATE $75.00", "75", rid="syn#r4", pk="P4")
    later.row_number, later.event_date = 4, rows[0].event_date + timedelta(minutes=2)
    assert [len(g) for g in group_explanations(rows + [later])] == [3, 1]     # another entry time: another claim
