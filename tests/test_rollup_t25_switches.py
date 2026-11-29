"""Task 25 section 3.1: the three roll-up switches in rules.yaml `rollup`. Synthetic text and amounts only. Each switch
is tested at its default (the behaviour before task 25) and at its other value."""

import pytest

from freight_lineitems.config import RULES
from freight_lineitems.rollup import rollup_switches

from rollup_helpers import C, DAY1, DAY2, X, codes, expl, roll, status

LIFT, PT = "ACCESSORIAL.LIFTGATE", "PENDING.PURCHASED_TRANSPORTATION"


@pytest.fixture
def switch(monkeypatch):
    def set_(**kw):
        for k, v in kw.items():
            monkeypatch.setitem(RULES["rollup"], k, v)
    return set_


def same_charge_twice():
    return roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
                expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))


def adjacent_ratio():
    return roll(expl("TRANSPORTATION FEE - $44.00", [C("#1", [PT], "TRANSPORTATION FEE")], 1, DAY1, rid="a"),
                expl("BALANCE DUE $46.20", [C("#1", [], "")], 2, DAY2, rid="b"))


BD_TEXT = "SURCHARGE $20.00 BALANCE DUE $20.95"


def test_defaults_are_the_behaviour_before_task_25():
    assert rollup_switches() == {"same_charge_later": "supersede", "notify_on_supersede": True, "balance_due_ratio": "update",
                                 "suspected_duplicate": "off"}


def test_an_unknown_switch_value_is_refused(switch):
    switch(same_charge_later="sum")
    with pytest.raises(ValueError, match="same_charge_later"):
        same_charge_twice()


def test_same_charge_later_supersede_is_the_default():
    sh = same_charge_twice()
    assert status(sh) == {"a#1": "SUPERSEDED", "b#1": "COUNTED"} and sh["default_change"] == "75.00"
    assert "SHIP.ROLLUP.SAME_CHARGE_ADDED" not in codes(sh)


def test_same_charge_later_add_counts_both_and_gives_the_replaced_total_as_the_other_reading(switch):
    switch(same_charge_later="add")
    sh = same_charge_twice()
    assert status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"} and sh["default_change"] == "125.00"
    assert "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE" not in codes(sh)
    f = next(f for f in sh["flags"] if f["code"] == "SHIP.ROLLUP.SAME_CHARGE_ADDED")
    # task 40: attention (was info): nothing is replaced any more, so the relation must reach a person
    assert f["severity"] == "attention" and f["review_type"] == "TWO_READINGS"
    assert f["evidence"][0]["other_reading_change"] == "75.00"
    assert sh["recommendation"] == "HUMAN_REVIEW"
    assert sh["other_readings_range"]["min_change"] == "75.00" and sh["other_readings_range"]["max_change"] == "125.00"


def test_same_charge_later_add_still_flags_an_equal_amount_as_a_possible_copy(switch):
    switch(same_charge_later="add")
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    # task 40: the pair reaches a person through SAME_CHARGE_ADDED (attention), whose evidence says the amounts are
    # equal; rule 5 (same amount, another charge) no longer adds a second flag for the same pair
    assert sh["default_change"] == "100.00" and "SHIP.ROLLUP.SAME_AMOUNT_EARLIER" not in codes(sh)
    f = next(f for f in sh["flags"] if f["code"] == "SHIP.ROLLUP.SAME_CHARGE_ADDED")
    assert f["evidence"][0]["same_amount"] is True and f["severity"] == "attention"
    assert sh["recommendation"] == "HUMAN_REVIEW"


def test_notify_on_supersede_true_sends_a_replacement_to_a_person():
    assert same_charge_twice()["recommendation"] == "HUMAN_REVIEW"
    assert adjacent_ratio()["recommendation"] == "HUMAN_REVIEW"


def test_notify_on_supersede_false_shows_the_replacement_as_info_and_keeps_the_total(switch):
    switch(notify_on_supersede=False)
    for sh, code in ((same_charge_twice(), "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE"), (adjacent_ratio(), "SHIP.ROLLUP.RATIO_SUPERSEDED")):
        f = next(f for f in sh["flags"] if f["code"] == code)
        assert f["severity"] == "info" and f["severity_before_switch"] == "attention"
        assert sh["recommendation"] == "PASSED_CHECKS"
    assert same_charge_twice()["default_change"] == "75.00" and adjacent_ratio()["default_change"] == "46.20"


def test_notify_on_supersede_false_keeps_order_tied_as_attention(switch):
    switch(notify_on_supersede=False)
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 5, DAY1, rid="a"),
              expl("LIFTGATE $60.00", [C("#1", [LIFT], "LIFTGATE")], 3, DAY1, rid="b"))
    assert "SHIP.ROLLUP.ORDER_TIED" in codes(sh) and sh["recommendation"] == "HUMAN_REVIEW"


def test_balance_due_ratio_update_is_the_default():
    sh = adjacent_ratio()
    assert status(sh) == {"a#1": "SUPERSEDED", "b#1": "COUNTED"} and "SHIP.ROLLUP.RATIO_FOR_REVIEW" not in codes(sh)


def test_balance_due_ratio_review_adjacent_counts_both_and_sends_to_a_person(switch):
    switch(balance_due_ratio="review")
    sh = adjacent_ratio()
    assert status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"} and sh["default_change"] == "90.20"
    assert "SHIP.ROLLUP.RATIO_SUPERSEDED" not in codes(sh) and sh["recommendation"] == "HUMAN_REVIEW"
    f = next(f for f in sh["flags"] if f["code"] == "SHIP.ROLLUP.RATIO_FOR_REVIEW")
    assert f["severity"] == "attention" and f["evidence"][0]["other_reading_change"] == "46.20"


def test_balance_due_ratio_review_in_one_explanation_keeps_the_model_reading(switch):
    switch(balance_due_ratio="review")
    both = roll(expl(BD_TEXT, [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1))
    assert status(both) == {"syn#r1#1": "COUNTED", "syn#r1#2": "COUNTED"} and both["default_change"] == "40.95"
    f = next(f for f in both["flags"] if f["code"] == "SHIP.ROLLUP.RATIO_FOR_REVIEW")
    assert f["evidence"][0]["other_reading_change"] == "20.95"
    assert not {"SHIP.ROLLUP.RATIO_SUPERSEDED", "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS"} & codes(both)
    only_first = roll(expl(BD_TEXT, [C("#1", [PT], "SURCHARGE"), X("#2")], 1))
    assert only_first["default_change"] == "20.00" and not any(ln["added_by_code"] for ln in only_first["lines"])
    assert next(f for f in only_first["flags"] if f["code"] == "SHIP.ROLLUP.RATIO_FOR_REVIEW")["evidence"][0]["other_reading_change"] == "20.95"
    only_due = roll(expl(BD_TEXT, [X("#1", "CHARGE_AMOUNT", "BILLED", [PT]), C("#2", [PT], "SURCHARGE")], 1))
    ev = next(f for f in only_due["flags"] if f["code"] == "SHIP.ROLLUP.RATIO_FOR_REVIEW")["evidence"][0]
    assert only_due["default_change"] == "20.95" and ev["other_reading_change"] == "40.95"   # both counted
    assert ev["other_reading"] == "count the earlier amount as well"


def test_balance_due_ratio_review_flags_a_6c_ratio_relation(switch):
    text = "BALANCE DUE $20.95 ORIGINAL $20.00"          # BALANCE DUE first: rule 6c, relation 'ratio'
    items = [C("#1", [PT], "SURCHARGE"), X("#2", "CHARGE_AMOUNT", "BILLED", [PT])]
    assert codes(roll(expl(text, items, 1))) == set()
    switch(balance_due_ratio="review")
    sh = roll(expl(text, items, 1))
    assert "SHIP.ROLLUP.RATIO_FOR_REVIEW" in codes(sh) and sh["default_change"] == "20.95"


def test_switches_combine_review_wins_over_notify_for_ratio(switch):
    switch(balance_due_ratio="review", notify_on_supersede=False)
    assert adjacent_ratio()["recommendation"] == "HUMAN_REVIEW"


def test_balance_due_ratio_add_counts_both_in_one_explanation(switch):
    switch(balance_due_ratio="add")
    only_due = roll(expl(BD_TEXT, [X("#1", "CHARGE_AMOUNT", "BILLED", [PT]), C("#2", [PT], "SURCHARGE")], 1))
    assert only_due["default_change"] == "40.95" and status(only_due) == {"syn#r1#2": "COUNTED", "syn#r1#1": "COUNTED"}
    assert next(ln for ln in only_due["lines"] if ln["number_id"] == "#1")["added_by_code"]
    f = next(f for f in only_due["flags"] if f["code"] == "SHIP.ROLLUP.RATIO_ADDED")
    assert f["severity"] == "info" and f["evidence"][0]["other_reading_change"] == "20.95"
    assert "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS" in codes(only_due)       # code counted what the model did not
    both = roll(expl(BD_TEXT, [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1))
    assert both["default_change"] == "40.95" and both["recommendation"] == "PASSED_CHECKS"


def test_balance_due_ratio_add_adjacent_counts_both(switch):
    switch(balance_due_ratio="add")
    sh = adjacent_ratio()
    assert status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"} and sh["default_change"] == "90.20"
    assert "SHIP.ROLLUP.RATIO_ADDED" in codes(sh) and "SHIP.ROLLUP.RATIO_SUPERSEDED" not in codes(sh)


def test_the_switches_in_rules_yaml_are_valid():
    """Task 26: the values written in config/rules.yaml (whatever the client answered) are allowed values; the other
    tests run with the defaults (tests/conftest.py)."""
    import yaml
    from freight_lineitems.config import ROOT
    from freight_lineitems.rollup import SWITCH_VALUES
    live = yaml.safe_load((ROOT / "config" / "rules.yaml").read_text())["rollup"]
    for k, allowed in SWITCH_VALUES.items():
        assert live.get(k, allowed[0]) in allowed, f"rules.yaml rollup.{k} = {live.get(k)!r}"
