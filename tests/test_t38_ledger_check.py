"""Task 38 (audit T-17): ledger.check must find a broken ledger. Every other ledger test asserts check(...) == [] on
a correct one, so a `check` that always returns [] passed the whole suite. Here a small correct ledger is written out
by hand, and each test breaks one property check is there to guard. Synthetic amounts only."""

import copy

import pytest

from freight_lineitems import ledger as LG
from freight_lineitems.terms import PROCESS, VOID


def _row(eid, claim, action, amount, line, run, bal, voids=None):
    return {"entry_id": eid, "claim": claim, "action": action, "amount": amount, "line_id": line, "number_id": "#1",
            "charge": ["ACCESSORIAL.LIFTGATE"], "voids_entry": voids, "trigger": "same_charge" if voids else None,
            "flag": None, "event": None, "by_code": False, "by_reviewer": False, "running_change": run, "balance": bal,
            "state": None if action is None else LG.PROPOSED}


def good():
    """Original 100.00. Claim a posts LIFTGATE 50.00; claim b names the same charge at 60.00, so it voids a's 50.00
    and posts its own. Default change 60.00, new total 160.00."""
    ship = {"original_amount": "100.00", "default_change": "60.00", "new_total": "160.00",
            "lines": [{"line_id": "a:#1", "explanation": "a", "number_id": "#1", "status": LG.SUPERSEDED,
                       "amount": "50.00", "replaced_by": "b:#1"},
                      {"line_id": "b:#1", "explanation": "b", "number_id": "#1", "status": LG.COUNTED, "amount": "60.00"}]}
    opening = _row("L0", None, None, None, None, "0", "100.00") | {"row": "OPENING", "complete": True,
                                                                   "claims_without_reading": []}
    built = {"ledger": [opening,
                        _row("L1", "a", PROCESS, "50.00", "a:#1", "50.00", "150.00"),
                        _row("L2", "b", VOID, "-50.00", "a:#1", "0.00", "100.00", voids="L1"),
                        _row("L3", "b", PROCESS, "60.00", "b:#1", "60.00", "160.00")]}
    return ship, built


def test_t17_the_hand_made_ledger_is_correct():
    """T-17 control: the hand-made ledger satisfies every property, so each violation below comes from its break."""
    assert LG.check(*good()) == []


def test_t17_wrong_opening_balance_is_a_violation():
    """T-17, property 1 (final balance = new total): the opening balance is 90.00 instead of the original 100.00, so
    every balance after it, the last one included, is 10.00 short of the shipment's new total."""
    ship, built = good()
    for r, bal in zip(built["ledger"], ("90.00", "140.00", "90.00", "150.00")):
        r["balance"] = bal
    bad = LG.check(ship, built)
    assert bad and any(v.startswith("1: last balance 150.00") for v in bad), bad


def test_t17_wrong_running_change_is_a_violation():
    """T-17, property 1 (running change = default change): the last running change is 110.00 (the VOID was not
    applied) while the roll-up's default change is 60.00; the balances are left right, so only this check can see it."""
    ship, built = good()
    built["ledger"][2]["running_change"], built["ledger"][3]["running_change"] = "50.00", "110.00"
    bad = LG.check(ship, built)
    assert bad == ["1: change 110.00 != default change 60.00"], bad


def test_t17_final_rollup_not_matching_is_a_violation():
    """T-17, property 3 (active PROCESS lines = COUNTED lines): the roll-up counts b:#1 but the ledger never
    voids a:#1, so the active entries are {a:#1, b:#1}; the totals are made to agree so only property 3 can see it."""
    ship, built = good()
    built["ledger"] = [built["ledger"][0], built["ledger"][1], built["ledger"][3]]
    built["ledger"][2]["running_change"], built["ledger"][2]["balance"] = "110.00", "210.00"
    ship["default_change"], ship["new_total"] = "110.00", "210.00"
    bad = LG.check(ship, built)
    assert bad == ["3: active PROCESS lines differ from COUNTED lines (['a:#1'])"], bad


@pytest.mark.parametrize("how", ["amount", "unknown_entry", "other_line", "twice"])
def test_t17_a_void_that_does_not_cancel_one_earlier_entry_is_a_violation(how):
    """T-17, property 2 (a VOID cancels one earlier active PROCESS of the same line with the opposite amount):
    a VOID of the wrong amount, of an entry that does not exist, of another line, or a second VOID of the same entry."""
    ship, built = good()
    v = built["ledger"][2]
    if how == "amount":
        v["amount"] = "-40.00"
    elif how == "unknown_entry":
        v["voids_entry"] = "L9"
    elif how == "other_line":
        v["line_id"] = "b:#1"
    else:
        built["ledger"].insert(3, copy.deepcopy(v) | {"entry_id": "L2b"})
    bad = LG.check(ship, built)
    assert any(x.startswith("2: ") for x in bad), bad


def test_t17_an_unknown_action_is_a_violation():
    """T-17: only PROCESS and VOID exist after the opening row."""
    ship, built = good()
    built["ledger"][1]["action"] = "ADJUST"
    assert any(x.startswith("action 'ADJUST'") for x in LG.check(ship, built))
