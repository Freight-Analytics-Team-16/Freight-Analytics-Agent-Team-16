"""Task 53 (post-test fix, docs/eval/post_val_fix_rules.en.md): R-a and R-b send an uncertain category to a person.
Synthetic texts only. Each rule: one case that flags and one that does not; PENDING and OTHER never raise them; the
number stage (reading, amounts, every other flag) is the same with the switches on and off."""

from __future__ import annotations

import pytest

from freight_lineitems import category_review as CR
from freight_lineitems import config
from freight_lineitems.offline import read_one
from freight_lineitems.pipeline import prepare

from helpers import L, N, S, record

LIFT, PORT, PT = "ACCESSORIAL.LIFTGATE", "DRAYAGE.PORT_FEE", "PENDING.PURCHASED_TRANSPORTATION"
ON = {"unconfirmed_mapping": True, "outside_examples": True}
NEW = set(CR.CODES)


def cfg():
    from freight_lineitems.charge_map import charge_map
    return {"relations": {c: e["relation"] for c, e in charge_map()["codes"].items()},
            "phrasings": {c: list(v.get("phrasings") or []) for c, v in config.CODES.items()},
            "category_of": {c: v["category"] for c, v in config.CODES.items()}}


def run(reading, switches):
    return [(d.code, d.path) for d in CR.review_diagnostics(reading, switches=switches, **cfg())]


def one_amount(code, label, ev="X $50.00"):
    return S([N("#1", codes=[code], ev=ev)], [L("#1", label=label)])


# --- R-a: the mapping is not confirmed
def test_r_a_flags_a_code_without_a_confirmed_client_name():
    assert cfg()["relations"][PORT] == "ONE_TO_MANY"
    assert run(one_amount(PORT, "PORT CONGESTION"), {"unconfirmed_mapping": True}) == [(CR.UNCONFIRMED, "line_items/0")]


def test_r_a_does_not_flag_an_exact_mapping():
    assert cfg()["relations"][LIFT] == "EXACT"
    assert run(one_amount(LIFT, "MYSTERY FEE"), {"unconfirmed_mapping": True}) == []


def test_r_a_flags_a_code_missing_from_the_map():
    out = CR.review_diagnostics(one_amount("ACCESSORIAL.NEW", "NEW"), switches={"unconfirmed_mapping": True},
                                relations={}, phrasings={}, category_of={"ACCESSORIAL.NEW": "ACCESSORIAL"})
    assert [d.code for d in out] == [CR.UNCONFIRMED] and out[0].evidence["relation"] == "NOT_IN_MAP"


# --- R-b: outside the example wordings
def test_r_b_flags_a_label_with_none_of_the_codes_wordings():
    assert run(one_amount(LIFT, "MYSTERY FEE"), {"outside_examples": True}) == [(CR.OUTSIDE, "line_items/0")]


def test_r_b_does_not_flag_a_label_containing_an_example_wording():
    assert run(one_amount(LIFT, "Tailgate-delivery chg."), {"outside_examples": True}) == []


def test_r_b_matches_whole_words_only_and_flags_a_missing_label():
    assert CR.contains_words("DRIVER DETENTION CHG", "DRIVER DETENTION")
    assert not CR.contains_words("LUMPERS", "LUMPER")
    out = CR.review_diagnostics(one_amount(LIFT, None), switches={"outside_examples": True}, **cfg())
    assert [d.code for d in out] == [CR.OUTSIDE] and out[0].evidence["label"] == "no charge name cited"


# --- left out of both rules
def test_pending_and_other_raise_neither_rule():
    pend = one_amount(PT, "MYSTERY FEE")
    other = S([N("#1", codes=["OTHER"], other="CV FEE", ev="CV FEE $5.00")], [L("#1", label="CV FEE")])
    assert run(pend, ON) == [] and run(other, ON) == []


def test_an_amount_with_a_pending_and_a_flagged_code_is_flagged_for_the_other_code_only():
    r = S([N("#1", codes=[PT, PORT], ev="X $5.00")], [L("#1", label="PORT CONGESTION")])
    out = CR.review_diagnostics(r, switches=ON, **cfg())
    assert [(d.code, d.evidence["code"]) for d in out] == [(CR.UNCONFIRMED, PORT)]


def test_switches_off_no_reading_and_items_without_amount_raise_nothing():
    assert run(one_amount(PORT, "MYSTERY FEE"), {"unconfirmed_mapping": False, "outside_examples": False}) == []
    assert run(None, ON) == []
    assert run(S([], [L(None, codes=[PORT], label="MYSTERY")]), ON) == []


def test_switch_values_are_validated():
    assert CR.configured_switches({}) == {"unconfirmed_mapping": False, "outside_examples": False}
    with pytest.raises(ValueError):
        CR.configured_switches({"category_review": {"unconfirmed_mapping": "yes"}})


def test_shipped_defaults_match_the_rules_file():
    """The choice of the rules file section 6 (2026-12-01): R-b alone."""
    import yaml
    shipped = yaml.safe_load((config.CONFIG_DIR / "rules.yaml").read_text())
    assert CR.configured_switches(shipped) == {"unconfirmed_mapping": False, "outside_examples": True}


# --- through the real checks: flags only, number stage unchanged
TEXT = "PORT CONGESTION $40.00 TAILGATE $75.00 PURCHASE FEE $12.00"
READING = S([N("#1", codes=[PORT], ev="PORT CONGESTION $40.00"), N("#2", codes=[LIFT], ev="TAILGATE $75.00"),
             N("#3", codes=[PT], ev="PURCHASE FEE $12.00")],
            [L("#1", label="PORT CONGESTION"), L("#2", label="TAILGATE"), L("#3", label="PURCHASE FEE")])


def judged(monkeypatch, switches):
    monkeypatch.setitem(config.RULES, "category_review", dict(switches))
    return read_one(prepare(record(TEXT, "127.00")), READING)


def test_through_the_checks_the_flag_goes_to_a_person_at_the_charge_point(monkeypatch):
    res = judged(monkeypatch, ON)
    f = next(f for f in res["judgment"]["flags"] if f["code"] == CR.UNCONFIRMED)
    assert (f["severity"], f["review_type"]) == ("attention", "TWO_READINGS")
    assert [(t["scope"], t["line_item"], t["number_id"], t["point"]) for t in f["targets"]] == [("line_item", 0, "#1", "charge")]
    assert "DRAYAGE.PORT_FEE: ONE_TO_MANY" in f["reason"]
    assert res["judgment"]["recommendation"] == "HUMAN_REVIEW"
    assert not any(f["code"] == CR.OUTSIDE for f in res["judgment"]["flags"])     # every label has a wording
    assert not any(t["line_item"] == 2 for f in res["judgment"]["flags"] if f["code"] in NEW for t in f["targets"])


def test_the_number_stage_is_the_same_with_the_switches_on_and_off(monkeypatch):
    off = judged(monkeypatch, {"unconfirmed_mapping": False, "outside_examples": False})
    on = judged(monkeypatch, ON)
    assert on["facts"]["reading"] == off["facts"]["reading"]
    assert on["facts"]["number_table"] == off["facts"]["number_table"]
    assert on["facts"]["claim"] == off["facts"]["claim"]
    strip = lambda r: [f for f in r["judgment"]["flags"] if f["code"] not in NEW]   # noqa: E731
    assert strip(on) == strip(off)
    assert not any(f["code"] in NEW for f in off["judgment"]["flags"])
