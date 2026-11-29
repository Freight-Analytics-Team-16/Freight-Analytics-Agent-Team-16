"""Task 25 section 3.3: earlier exports through the prior_history interface (rollup.ResultsHistory) and replacement
words (rules.yaml history.replacement_words). Synthetic text and amounts only."""

from decimal import Decimal

import pytest

from freight_lineitems.config import RULES
from freight_lineitems.rollup import ResultsHistory, explanation_from_result, replacement_word, rollup

from rollup_helpers import C, DAY1, DAY2, DAY3, codes, expl, roll, status

LIFT, FUEL = "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE"


def roll_with(history, *results, original="100.00"):
    return rollup("S1", Decimal(original), [explanation_from_result(r) for r in results], prior_history=history)


def earlier(*results, label="export-1"):
    for r in results:
        r["facts"]["source"]["shipment_key"] = "S1"
    return ResultsHistory([(label, list(results))])


def flag(sh, code):
    return next(f for f in sh["flags"] if f["code"] == code)


@pytest.mark.parametrize("text,word", [("LIFTGATE $50.00 REVISED", "REVISED"), ("FSC $12.00 REV  CHG", "REV CHG"),
                                       ("UPDATED CLAIM LIFTGATE $50", "UPDATED"), ("RATE CORRECTION $20.00", None),
                                       ("REPLACE CLAIM WITH $5", None), ("LIFTGATE $50.00", None)])
def test_replacement_words_are_generic_and_skip_charge_names(text, word):
    assert replacement_word(text) == word


def test_history_from_earlier_exports_has_three_states():
    h = earlier(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"))
    found = h.lookup("S1")
    assert found["status"] == "FOUND" and found["items"][0]["lines"][0]["amount"] == "50.00"
    assert h.lookup("S9")["status"] == "CHECKED_NONE"
    assert roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1))["prior_history"]["status"] == "NOT_PROVIDED"


def test_an_explanation_exported_again_is_flagged_and_its_other_reading_leaves_it_out():
    first = expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a")
    again = expl("LIFTGATE  $50.00", [C("#1", [LIFT], "LIFTGATE")], 7, DAY1, rid="b")
    sh = roll_with(earlier(first), again)
    f = flag(sh, "SHIP.HISTORY.REPEATED_EXPLANATION")
    assert sh["default_change"] == "50.00" and f["evidence"][0]["other_reading_change"] == "0.00"
    assert sh["recommendation"] == "HUMAN_REVIEW" and "SHIP.HISTORY.SAME_CHARGE_EARLIER_EXPORT" not in codes(sh)


def test_same_charge_in_an_earlier_export_without_a_replacement_word():
    sh = roll_with(earlier(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a")),
                   expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"))
    f = flag(sh, "SHIP.HISTORY.SAME_CHARGE_EARLIER_EXPORT")
    assert sh["default_change"] == "75.00" and f["evidence"][0]["other_reading_change"] == "25.00"
    assert f["evidence"][0]["earlier"][0]["amount"] == "50.00" and sh["recommendation"] == "HUMAN_REVIEW"


def test_a_replacement_word_names_the_earlier_export_it_replaces():
    sh = roll_with(earlier(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a")),
                   expl("LIFTGATE $75.00 REVISED", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"))
    f = flag(sh, "SHIP.HISTORY.REPLACES_EARLIER_EXPORT")
    assert f["evidence"][0]["replacement_word"] == "REVISED" and "SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER" not in codes(sh)


def test_replaces_earlier_export_follows_the_notify_switch(monkeypatch):
    monkeypatch.setitem(RULES["rollup"], "notify_on_supersede", False)
    sh = roll_with(earlier(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a")),
                   expl("LIFTGATE $75.00 REVISED", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"))
    assert flag(sh, "SHIP.HISTORY.REPLACES_EARLIER_EXPORT")["severity"] == "info" and sh["recommendation"] == "PASSED_CHECKS"


def test_a_replacement_word_without_any_earlier_line_goes_to_a_person():
    sh = roll(expl("LIFTGATE $75.00 REVISED", [C("#1", [LIFT], "LIFTGATE")], 1))
    f = flag(sh, "SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER")
    assert f["severity"] == "attention" and f["evidence"][0]["history"] == "NOT_PROVIDED"
    other_charge = roll_with(earlier(expl("FSC $10.00", [C("#1", [FUEL], "FSC")], 1, DAY1, rid="a")),
                             expl("LIFTGATE $75.00 REVISED", [C("#1", [LIFT], "LIFTGATE")], 1, DAY2, rid="b"))
    assert "SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER" in codes(other_charge)


def test_a_replacement_word_with_the_earlier_line_in_the_same_export_raises_nothing_new():
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00 REBILL", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    assert status(sh) == {"a#1": "SUPERSEDED", "b#1": "COUNTED"}
    assert flag(sh, "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")["evidence"][0]["replacement_word"] == "REBILL"
    assert not any(c.startswith("SHIP.HISTORY.") for c in codes(sh))


def test_a_replacement_word_no_longer_supersedes_when_same_charge_later_is_add(monkeypatch):
    """Task 40: with same_charge_later = add code never takes the earlier amount out, also when the later text has a
    replacement word (task 25 let the word supersede). Both count; the word is in the flag's evidence."""
    monkeypatch.setitem(RULES["rollup"], "same_charge_later", "add")
    sh = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
              expl("LIFTGATE $75.00 UPDATED", [C("#1", [LIFT], "LIFTGATE")], 2, DAY2, rid="b"))
    assert sh["default_change"] == "125.00" and status(sh) == {"a#1": "COUNTED", "b#1": "COUNTED"}
    assert flag(sh, "SHIP.ROLLUP.SAME_CHARGE_ADDED")["evidence"][0]["replacement_word"] == "UPDATED"
    assert "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE" not in codes(sh)
    plain = roll(expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a"),
                 expl("LIFTGATE $75.00", [C("#1", [LIFT], "LIFTGATE")], 2, DAY3, rid="b"))
    assert plain["default_change"] == "125.00"


def test_from_runs_reads_stored_results(tmp_path, monkeypatch):
    import json
    import freight_lineitems.config as cfg
    run = tmp_path / "runA"
    run.mkdir()
    r = expl("LIFTGATE $50.00", [C("#1", [LIFT], "LIFTGATE")], 1, DAY1, rid="a")
    r["facts"]["source"]["shipment_key"] = "S1"
    (run / "records.jsonl").write_text(json.dumps(r, default=str) + "\n")
    monkeypatch.setattr(cfg, "RUNS_DIR", tmp_path)
    h = ResultsHistory.from_runs(["runA"])
    assert h.lookup("S1")["status"] == "FOUND" and h.lookup("S1")["source"] == "earlier exports: runA"
