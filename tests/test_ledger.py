"""Task 30 section 4: the processing ledger built from the roll-up result. Synthetic text and amounts only. One case
per roll-up rule, per SHIP.ROLLUP.* / SHIP.HISTORY.* flag and per non-default switch value (the per-case table of
the task report names these tests), plus the four required properties."""

import copy
import json
from decimal import Decimal

import pytest

from freight_lineitems import ledger as LG
from freight_lineitems.config import RULES
from freight_lineitems.rollup import ResultsHistory, explanation_from_result, rollup

from rollup_helpers import C, DAY1, DAY2, DAY3, T, X, expl

LIFT, FUEL, PT = "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE", "PENDING.PURCHASED_TRANSPORTATION"
INSIDE, DET = "ACCESSORIAL.INSIDE_DELIVERY", "DETENTION_STORAGE.DRIVER_DETENTION"
BD_TEXT = "SURCHARGE $20.00 BALANCE DUE $20.95"


@pytest.fixture
def switch(monkeypatch):
    def set_(**kw):
        for k, v in kw.items():
            monkeypatch.setitem(RULES["rollup"], k, v)
    return set_


def led(*results, history=None, original="100.00"):
    """Roll up, then annotate as the pipeline does; the four properties must hold for every case."""
    sh = rollup("S1", Decimal(original) if original is not None else None,
                [explanation_from_result(r) for r in results], prior_history=history)
    LG.annotate_shipment(sh, {r["record_id"]: r for r in results})
    assert LG.check(sh) == [] and sh["ledger_complete"], sh["ledger_problems"]
    return sh


def entries(sh):
    """(claim, action, amount, trigger, by_code) of every entry after the opening row."""
    return [(e["claim"], e["action"], e["amount"], e["trigger"], e["by_code"]) for e in sh["ledger"][1:]]


def flag(sh, code):
    return next(f for f in sh["flags"] if f["code"] == code)


def entry_ids(sh, action=None, claim=None):
    return [e["entry_id"] for e in sh["ledger"][1:] if (action is None or e["action"] == action)
            and (claim is None or e["claim"] == claim)]


def a_b(text_a, items_a, text_b, items_b, day_b=DAY2):
    return expl(text_a, items_a, 1, DAY1, rid="a"), expl(text_b, items_b, 2, day_b, rid="b")


# ------------------------------------------------------------------ rules
def test_rule1_order_tied_void_is_in_the_later_claim_by_row():
    sh = led(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 5, DAY1, rid="a"),
             expl("LIFTGATE $60.00", [C("#1", [LIFT], "LIFTGATE")], 3, DAY1, rid="b"))
    assert entries(sh) == [("b", "PROCESS", "60.00", None, False), ("a", "VOID", "-60.00", "same_charge", False),
                           ("a", "PROCESS", "50.00", None, False)]
    f = flag(sh, "SHIP.ROLLUP.ORDER_TIED")
    assert f["review_claim"] == ["a"] and f["ledger_entry"] == entry_ids(sh, "VOID")


def test_rule2_same_charge_process_then_void_in_the_later_claim():
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]))
    assert entries(sh) == [("a", "PROCESS", "50.00", None, False), ("b", "VOID", "-50.00", "same_charge", False),
                           ("b", "PROCESS", "75.00", None, False)]
    v = sh["ledger"][2]
    assert v["voids_entry"] == "L1" and v["flag"] == "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE" and v["event"] == "E1"
    assert [(e["running_change"], e["balance"]) for e in sh["ledger"]] == [("0", "100.00"), ("50.00", "150.00"),
                                                                          ("0.00", "100.00"), ("75.00", "175.00")]
    f = flag(sh, "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == ["L2"]
    assert f["targets"][0]["line_id"] == "a:#1"                     # targets are not changed


def test_rule2_chain_of_three_claims_voids_each_earlier_one_once():
    sh = led(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
             expl("LIFTGATE $60.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"),
             expl("LIFTGATE $70.00", [C("#1", [LIFT], "LIFTGATE")], 3, DAY3, rid="c"))
    assert [(c, a, x) for c, a, x, _, _ in entries(sh)] == [
        ("a", "PROCESS", "50.00"), ("b", "VOID", "-50.00"), ("b", "PROCESS", "60.00"), ("c", "VOID", "-60.00"),
        ("c", "PROCESS", "70.00")]
    assert flag(sh, "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")["review_claim"] == ["b", "c"]


def test_rule2_other_with_a_different_phrase_is_not_voided_rule7_flag_on_the_later_claim():
    sh = led(*a_b("CV FEE $15.00", [C("#1", ["OTHER"], "CV FEE")], "BOOKING FEE $18.00", [C("#1", ["OTHER"], "BOOKING FEE")]))
    assert [a for _, a, *_ in entries(sh)] == ["PROCESS", "PROCESS"]
    f = flag(sh, "SHIP.ROLLUP.RELATION_UNDECIDED")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == entry_ids(sh, claim="b")


def test_rule3_tax_follows_its_voided_claim():
    sh = led(*a_b("LIFTGATE $50.00 GST $2.50", [C("#1", [LIFT], "LIFTGATE"), T("#2")],
                  "LIFTGATE $60.00 GST $3.00", [C("#1", [LIFT], "LIFTGATE"), T("#2")]))
    assert entries(sh) == [("a", "PROCESS", "50.00", None, False), ("a", "PROCESS", "2.50", None, False),
                           ("b", "VOID", "-50.00", "same_charge", False), ("b", "VOID", "-2.50", "tax_follows", False),
                           ("b", "PROCESS", "60.00", None, False), ("b", "PROCESS", "3.00", None, False)]


def test_rule3_tax_partly_orphaned_is_a_flag_on_the_later_claim_no_extra_entry():
    sh = led(*a_b("LIFTGATE $50.00 FSC $10.00 GST $3.00", [C("#1", [LIFT], "LIFTGATE"), C("#2", [FUEL], "FSC"), T("#3")],
                  "LIFTGATE $55.00", [C("#1", [LIFT], "LIFTGATE")]))
    assert [(c, a, x) for c, a, x, _, _ in entries(sh)] == [
        ("a", "PROCESS", "50.00"), ("a", "PROCESS", "10.00"), ("a", "PROCESS", "3.00"), ("b", "VOID", "-50.00"),
        ("b", "PROCESS", "55.00")]
    f = flag(sh, "SHIP.ROLLUP.TAX_PARTLY_ORPHANED")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == entry_ids(sh, "VOID")


def test_rule4_different_charges_add_and_a_credit_is_a_negative_process():
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "FSC CREDIT $8.00", [C("#1", [FUEL], "FSC", credit=True)]))
    assert entries(sh) == [("a", "PROCESS", "50.00", None, False), ("b", "PROCESS", "-8.00", None, False)]
    assert [(ln["handling"], ln["reason"]) for ln in sh["lines"]] == [("PROCESSED", "added"), ("PROCESSED", "credit")]


def test_rule5_same_amount_earlier_is_a_flag_on_the_later_process():
    sh = led(*a_b("LIFTGATE $45.00", [C("#1", [LIFT], "LIFTGATE")], "INSIDE DELIVERY $45.00", [C("#1", [INSIDE], "INSIDE")]))
    assert [a for _, a, *_ in entries(sh)] == ["PROCESS", "PROCESS"]
    f = flag(sh, "SHIP.ROLLUP.SAME_AMOUNT_EARLIER")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == ["L2"]
    assert sh["ledger"][2]["flag"] == "SHIP.ROLLUP.SAME_AMOUNT_EARLIER" and sh["ledger"][2]["event"] == "E1"


def test_rule6a_covered_amount_is_context_without_an_entry():
    r = expl(BD_TEXT, [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1)
    sh = led(r)
    assert entries(sh) == [("syn#r1", "PROCESS", "20.95", None, False)]
    assert {ln["number_id"]: (ln["handling"], ln["reason"]) for ln in sh["lines"]} == {
        "#1": ("CONTEXT", "covered"), "#2": ("PROCESSED", "added")}
    f = flag(sh, "SHIP.ROLLUP.RATIO_SUPERSEDED")
    assert f["review_claim"] == ["syn#r1"] and f["ledger_entry"] == ["L1"]
    assert flag(sh, "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS")["review_claim"] == []


def test_rule6a_amount_counted_by_code_is_marked():
    sh = led(expl(BD_TEXT, [C("#1", [PT], "SURCHARGE"), X("#2")], 1))
    assert entries(sh) == [("syn#r1", "PROCESS", "20.95", None, True)]


def test_rule6b_adjacent_ratio_is_a_void_with_the_ratio_trigger():
    sh = led(*a_b("TRANSPORTATION FEE - $44.00", [C("#1", [PT], "TRANSPORTATION FEE")], "BALANCE DUE $46.20", [C("#1", [], "")]))
    assert entries(sh) == [("a", "PROCESS", "44.00", None, False), ("b", "VOID", "-44.00", "ratio", False),
                           ("b", "PROCESS", "46.20", None, False)]
    f = flag(sh, "SHIP.ROLLUP.RATIO_SUPERSEDED")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == ["L2"]


def test_rule6c_balance_due_unresolved_is_a_flag_only():
    sh = led(expl("SURCHARGE $20.00 BALANCE DUE $40.00", [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1))
    assert [a for _, a, *_ in entries(sh)] == ["PROCESS", "PROCESS"]
    f = flag(sh, "SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED")
    assert f["review_claim"] == [] and f["ledger_entry"] == ["L2"]


def test_rule7_unnamed_later_amount_relation_undecided():
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "PLEASE PAY $80.00", [C("#1", [], "")]))
    assert flag(sh, "SHIP.ROLLUP.RELATION_UNDECIDED")["review_claim"] == ["b"]
    assert [a for _, a, *_ in entries(sh)] == ["PROCESS", "PROCESS"]


def test_rule8_claim_without_reading_has_no_entry_and_the_ledger_says_incomplete():
    sh = led(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
             expl("GARBLED $9.00", [], 2, DAY2, rid="b", usable=False))
    assert entries(sh) == [("a", "PROCESS", "50.00", None, False)]
    assert sh["ledger"][0]["complete"] is False and sh["ledger"][0]["claims_without_reading"] == ["b"]
    assert flag(sh, "SHIP.ROLLUP.INCOMPLETE")["review_claim"] == []


def test_rule9_echo_of_history_amount_is_a_flag_on_the_later_process():
    sh = led(*a_b("EARLIER CLAIM $160.00 FOR PRIOR SERVICE", [X("#1", "CHARGE_AMOUNT", "BILLED", [])],
                  "DETENTION $160.00 REBILL", [C("#1", [DET], "DETENTION")]))
    assert entries(sh) == [("b", "PROCESS", "160.00", None, False)]
    f = flag(sh, "SHIP.ROLLUP.ECHO_OF_HISTORY_AMOUNT")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == ["L1"]


# ------------------------------------------------------------------ switches (non-default values)
def test_switch_same_charge_later_add_no_void_flag_on_the_later_claim(switch):
    switch(same_charge_later="add")
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]))
    assert [a for _, a, *_ in entries(sh)] == ["PROCESS", "PROCESS"]
    f = flag(sh, "SHIP.ROLLUP.SAME_CHARGE_ADDED")
    assert f["review_claim"] == ["b"] and f["ledger_entry"] == ["L2"]


def test_switch_notify_on_supersede_false_same_entries_flag_lowered(switch):
    switch(notify_on_supersede=False)
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]))
    assert [(a, t) for _, a, _, t, _ in entries(sh)] == [("PROCESS", None), ("VOID", "same_charge"), ("PROCESS", None)]
    f = flag(sh, "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")
    assert f["severity"] == "info" and f["review_claim"] == ["b"]


def test_switch_balance_due_ratio_review_no_void(switch):
    switch(balance_due_ratio="review")
    adj = led(*a_b("TRANSPORTATION FEE - $44.00", [C("#1", [PT], "TRANSPORTATION FEE")], "BALANCE DUE $46.20", [C("#1", [], "")]))
    assert [a for _, a, *_ in entries(adj)] == ["PROCESS", "PROCESS"]
    assert flag(adj, "SHIP.ROLLUP.RATIO_FOR_REVIEW")["review_claim"] == ["b"]
    one = led(expl(BD_TEXT, [C("#1", [PT], "SURCHARGE"), C("#2", [PT], "SURCHARGE")], 1))
    assert [x for _, _, x, _, _ in entries(one)] == ["20.00", "20.95"]
    assert flag(one, "SHIP.ROLLUP.RATIO_FOR_REVIEW")["review_claim"] == ["syn#r1"]


def test_switch_balance_due_ratio_add_counts_both_by_code(switch):
    switch(balance_due_ratio="add")
    one = led(expl(BD_TEXT, [X("#1", "CHARGE_AMOUNT", "BILLED", [PT]), C("#2", [PT], "SURCHARGE")], 1))
    assert sorted((x, b) for _, _, x, _, b in entries(one)) == [("20.00", True), ("20.95", False)]
    assert flag(one, "SHIP.ROLLUP.RATIO_ADDED")["review_claim"] == ["syn#r1"]
    adj = led(*a_b("TRANSPORTATION FEE - $44.00", [C("#1", [PT], "TRANSPORTATION FEE")], "BALANCE DUE $46.20", [C("#1", [], "")]))
    assert [a for _, a, *_ in entries(adj)] == ["PROCESS", "PROCESS"]
    assert flag(adj, "SHIP.ROLLUP.RATIO_ADDED")["review_claim"] == ["b"]


# ------------------------------------------------------------------ earlier exports (SHIP.HISTORY.*)
def _earlier(*results):
    for r in results:
        r["facts"]["source"]["shipment_key"] = "S1"
    return ResultsHistory([("export-1", list(results))])


def test_history_repeated_explanation_is_a_flag_only():
    first = expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a")
    sh = led(expl("LIFTGATE  $50.00", [C("#1", [LIFT], "LIFTGATE")], 7, DAY1, rid="b"), history=_earlier(first))
    assert entries(sh) == [("b", "PROCESS", "50.00", None, False)]
    assert flag(sh, "SHIP.HISTORY.REPEATED_EXPLANATION")["review_claim"] == []


def test_history_same_charge_and_replaces_earlier_export_are_flags_on_the_process():
    h = _earlier(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"))
    same = led(expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"), history=h)
    assert flag(same, "SHIP.HISTORY.SAME_CHARGE_EARLIER_EXPORT")["ledger_entry"] == ["L1"]
    rep = led(expl("LIFTGATE $75.00 REVISED", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"), history=h)
    f = flag(rep, "SHIP.HISTORY.REPLACES_EARLIER_EXPORT")
    assert f["ledger_entry"] == ["L1"] and f["review_claim"] == [] and len(entries(rep)) == 1


def test_history_replacement_without_earlier_is_a_flag_only():
    sh = led(expl("LIFTGATE $75.00 REVISED", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"))
    assert flag(sh, "SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER")["review_claim"] == []
    assert entries(sh) == [("b", "PROCESS", "75.00", None, False)]


# ------------------------------------------------------------------ properties, numbers, outputs
def test_same_input_gives_byte_identical_ledgers():
    rs = a_b("LIFTGATE $50.00 GST $2.50", [C("#1", [LIFT], "LIFTGATE"), T("#2")],
             "LIFTGATE $60.00 GST $3.00", [C("#1", [LIFT], "LIFTGATE"), T("#2")])
    one, two = led(*copy.deepcopy(rs)), led(*copy.deepcopy(rs))
    assert json.dumps(one, sort_keys=True, default=str) == json.dumps(two, sort_keys=True, default=str)


def test_missing_original_amount_keeps_the_running_change_and_leaves_the_balance_empty():
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]),
             original=None)
    assert sh["ledger"][-1]["running_change"] == sh["default_change"] == "75.00"
    assert all(e["balance"] is None for e in sh["ledger"])


def test_what_a_ledger_cannot_express_is_reported_not_forced():
    sh = led(*a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]))
    bad = copy.deepcopy(sh)
    bad["lines"][0]["replaced_by"] = "a:#9"                       # replaced from its own claim: not a later claim
    b = LG.build(bad)
    assert not b["ledger_complete"] and "replacement" in b["ledger_problems"][0]
    bad = copy.deepcopy(sh)
    bad["lines"][0]["status"], bad["lines"][0]["replaced_by"] = "NOT_COUNTED", "b:#1"
    assert "rule 6a" in LG.build(bad)["ledger_problems"][0]


def test_number_rows_history_not_asked_and_the_stated_amount_due():
    r = expl("LIFTGATE $50.00 PAID $30.00 BALANCE $50.00", [C("#1", [LIFT], "LIFTGATE"), X("#2", "CHARGE_AMOUNT", "PAID"),
                                                            X("#3")], 1, due="#3")
    sh = led(r)
    rows = {x["number_id"]: x for x in LG.number_rows("syn#r1", r["facts"]["reading"], sh["lines"], "#3", {"#1", "#2", "#3"})}
    assert (rows["#2"]["handling"], rows["#2"]["reason"]) == ("CONTEXT", "history")
    assert (rows["#3"]["reason"], rows["#3"]["what"]) == ("not_asked", "STATED_AMOUNT_DUE")
    processed = {x["number_id"]: x for x in LG.number_rows("syn#r1", r["facts"]["reading"], sh["lines"], "#1", {"#1"})}
    assert processed["#1"]["what"] == "CHARGE_AMOUNT" and processed["#1"]["stated_amount_due"]
    unknown = {x["number_id"]: x for x in LG.number_rows("syn#r1", r["facts"]["reading"], sh["lines"], "#3", {"#1"})}
    assert unknown["#3"]["what"] == "TOTAL" and not unknown["#3"]["stated_amount_due"]


def test_annotate_results_parse_state_follows_the_later_claim():
    rs = list(a_b("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]))
    sh = led(*rs)
    LG.annotate_results(rs, [sh])
    assert [r["judgment"]["parse_state"] for r in rs] == ["PARSED", "PARSED_FLAGGED"]
    assert rs[0]["facts"]["number_handling"][0] == {"number_id": "#1", "handling": "PROCESSED", "reason": "added",
                                                    "what": "CHARGE_AMOUNT", "stated_amount_due": False}
    bad = expl("GARBLED $9.00", [], 2, DAY2, rid="c", usable=False)
    LG.annotate_results([bad], [led(bad)])
    assert bad["judgment"]["parse_state"] == "NO_READING" and bad["facts"]["number_handling"] == []


def test_reviewer_adjustments_remove_add_void_and_force():
    sh = led(*a_b("LIFTGATE $50.00 FSC $10.00", [C("#1", [LIFT], "LIFTGATE"), C("#2", [FUEL], "FSC")],
                  "LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")]))
    assert LG.build(sh)["change"] == Decimal("85.00")
    removed = LG.build(sh, {"void_remove": ["a:#1"]})
    assert removed["change"] == Decimal("135.00") and not any(e["action"] == "VOID" for e in removed["ledger"])
    added = LG.build(sh, {"void_add": [("b", "a:#2")]})
    v = [e for e in added["ledger"] if e["action"] == "VOID"]
    assert added["change"] == Decimal("75.00") and [e["trigger"] for e in v] == ["same_charge", "reviewer"]
    assert v[1]["by_reviewer"] and v[1]["voids_entry"] == added["process_entry"]["a:#2"]
    out = LG.build(sh, {"force_out": ["b:#1"]})                   # the later amount kept as context: its void goes too
    assert out["change"] == Decimal("60.00") and not any(e["action"] == "VOID" for e in out["ledger"])
    forced = LG.build(sh, {"force_in": {"b:#9": {"line_id": "b:#9", "number_id": "#9", "amount": "5", "codes": []}}})
    assert forced["change"] == Decimal("90.00") and forced["ledger"][-1]["by_reviewer"]
    twice = LG.build(sh, {"void_add": [("b", "a:#1")]})           # already voided by the roll-up: refused, reported
    assert not twice["ledger_complete"]
