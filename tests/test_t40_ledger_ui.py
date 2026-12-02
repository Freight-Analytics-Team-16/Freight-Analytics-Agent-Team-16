"""Task 40 part 2: the shipment ledger of the claim page, server side (no browser). Synthetic run database only
(tests/ui_synth.py, made-up values). Covered: every operation of POST /api/shipment/<gid>/ledger, the values task 38
(U-01) refuses, how a ledger edit changes a claim's review status, suggestions (never in a total until confirmed),
the log entries with before and after, the override of the original amount on every page and export, the `ledger`
export, malformed bodies. Browser checks of the same: tests/test_t40_ui_browser.py."""

from __future__ import annotations

import io
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from freight_lineitems import review_views as V
from freight_lineitems.config import RULES
from freight_lineitems.review_app import App, ReviewServer
from freight_lineitems.review_data import TERMS, validate_correction

import ui_synth

FUEL, LUMPER = "syn#r006", "syn#r007"                    # one-claim shipments (original 100.00)
FUEL_GID, LUMPER_GID = "PPGTM.00100010", "PPGTM.00100011"
S1, S1_FIRST, S1_LATER = "PPGTM.00100001", "syn#r001", "syn#r002"   # two claims, one suggestion (same charge again)
S13 = "PPGTM.00100099"                                   # three claims, two suggestions


# the roll-up switches of task 40 (config/rules.yaml): nothing is taken out across claims, relations are suggestions.
# tests/conftest.py puts every switch back to its first value for each test, so this module sets them itself, both
# when the run database is built and when a correction recomputes a shipment.
T40_SWITCHES = {"same_charge_later": "add", "balance_due_ratio": "review", "suspected_duplicate": "flag"}


def build_run(path):
    """The synthetic run database under the task-40 switches."""
    with pytest.MonkeyPatch.context() as mp:
        for k, v in T40_SWITCHES.items():
            mp.setitem(RULES["rollup"], k, v)
        return ui_synth.build(path)


@pytest.fixture(autouse=True)
def t40_switches(_rollup_switches_at_their_defaults, monkeypatch):
    for k, v in T40_SWITCHES.items():
        monkeypatch.setitem(RULES["rollup"], k, v)


@pytest.fixture(scope="module")
def run_db(tmp_path_factory):
    return build_run(tmp_path_factory.mktemp("t40") / "run.sqlite")


@pytest.fixture
def app(run_db, tmp_path):
    a = App(run_db, tmp_path / "review.sqlite", "tester")
    yield a
    a.store.close()


def _rows(app, did):
    return app.claim(did, False)["shipment_ledger"]["rows"]


def _lines(app, did):
    return [r for r in _rows(app, did) if r["row"] == "LINE"]


def _line(app, did):
    """The first ledger line of claim `did`."""
    return next(r for r in _lines(app, did) if r["did"] == did)


def _sug(app, did):
    return [r for r in _rows(app, did) if r["row"] == "SUGGESTION"]


def _total(app, gid):
    t = V.table(app.ctx(), "shipments", filters={"shipment": gid})
    return t["rows"][0]["cells"][[c["key"] for c in t["cols"]].index("total")]["t"]


def _op(app, gid, **body):
    return app.ledger(gid, {"mode": "single"} | body)


def _last(app):
    e = app.store.log()[-1]
    return e, json.loads(e["payload"])


# ------------------------------------------------------------------ amount
def test_amount_changes_the_one_state_the_total_and_the_log(app):
    ln = _line(app, FUEL)
    assert (ln["amount"], ln["balance"], ln["in_total"], ln["parser_amount"]) == ("40.00", "140.00", True, "")
    r = _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="57")
    assert r == {"ok": True, "saved": True, "changed": True}
    # one state: the claim's correction, which the reading table shows too
    st = app.store.claim_state(FUEL)
    assert st["status"] == "CORRECTED" and st["correction"] == {"rows": {ln["nid"]: {"value": "57"}}}
    v = app.claim(FUEL, False)
    assert v["review"] == "CORRECTED" and v["rows"][0]["value"] == "57" and v["rows"][0]["changed"]["value"]
    assert v["totals"][2]["v"] == "157.00" == _total(app, FUEL_GID) == v["shipment_ledger"]["new_total"]
    ln = _line(app, FUEL)
    assert (ln["amount"], ln["parser_amount"], ln["balance"], ln["changed"], ln["state"]) == \
        ("57.00", "40.00", "157.00", True, "CHANGED")
    e, p = _last(app)
    assert e["action"] == "LEDGER_AMOUNT_CHANGED" and e["dispute_id"] == FUEL and e["mode"] == "single"
    assert e["detail"] == ("Claim 1 FUEL SURCHARGE 40.00: amount 40.00 to 57.00. New total 140.00 to 157.00. "
                           "Claim 1 is now changed.")
    assert (p["gid"], p["line_id"], p["field"], p["before"], p["after"], p["total_before"], p["total_after"]) == \
        (FUEL_GID, ln["line_id"], "amount", "40.00", "57.00", "140.00", "157.00")
    assert p["status"] == {FUEL: {"before": None, "after": "CORRECTED"}}
    # the same value again changes nothing and writes nothing
    n = len(app.store.log())
    assert _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="57.00") == \
        {"ok": True, "saved": False, "changed": False}
    assert len(app.store.log()) == n


# the spellings task 38 (U-01) refuses: the list of test_u01_exponents_decimal_commas_long_decimals_and_huge_values_
# are_refused in tests/test_t38_ui_fixes.py
U01_REFUSED = [
    ("12,50", "not a valid amount"), ("12,5", "not a valid amount"), ("1,23,456", "not a valid amount"),
    (",123", "not a valid amount"), ("12.345", "not a valid amount"), ("0.004", "not a valid amount"),
    ("1e-9", "not a valid amount"), ("1e30", "not a valid amount"), ("1e999", "not a valid amount"),
    ("1E+2", "not a valid amount"), (1e30, "not a valid amount"), ("1" + "0" * 25, "below 1,000,000,000"),
    ("1000000000", "below 1,000,000,000"), ("1,000,000,000.00", "below 1,000,000,000"), ("1.", "not a valid amount"),
    (".5", "not a valid amount"), ("$12.50", "not a valid amount"), ("NaN", "not a valid amount"),
    ("Infinity", "not a valid amount"), ("abc", "not a valid amount"), ("1 234", "not a valid amount"),
    ("-3", "0 or more"), ("-1,234.50", "0 or more"), (True, "not a number"), ([1], "not a number")]


def _serve(app):
    srv = ReviewServer(app, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _stop(srv):
    srv.shutdown()
    srv.server_close()


def _post(srv, path, body):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=10)
        return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def srv(app):
    s = _serve(app)
    yield s
    _stop(s)


@pytest.mark.parametrize("typed,word", U01_REFUSED)
def test_amount_and_original_refuse_what_u01_refuses(app, srv, typed, word):
    """The ledger's values go through the same check as the reading table's (task 38, U-01): 400, nothing written."""
    ln = _line(app, FUEL)
    _, errors = validate_correction(app.data, FUEL, {"rows": {ln["nid"]: {"value": typed}}})
    assert errors and word in " ".join(errors)                           # the reading table refuses it too
    for body in ({"op": "amount", "line_id": ln["line_id"], "value": typed}, {"op": "original", "value": typed}):
        code, out = _post(srv, f"/api/shipment/{FUEL_GID}/ledger", body)
        assert code == 400 and word in out["error"], (body, code, out)
    assert app.store.log() == [] and app.store.states() == {} and app.store.shipment_states() == {}
    assert _total(app, FUEL_GID) == "140.00"


@pytest.mark.parametrize("typed,shown", [("1234.5", "1,234.50"), ("1,234.50", "1,234.50"), ("0", "0.00"),
                                         (" 7 ", "7.00"), (12.5, "12.50")])
def test_amount_and_original_accept_what_u01_accepts(app, srv, typed, shown):
    ln = _line(app, FUEL)
    code, _ = _post(srv, f"/api/shipment/{FUEL_GID}/ledger", {"op": "amount", "line_id": ln["line_id"], "value": typed})
    assert code == 200 and _line(app, FUEL)["amount"] == shown
    code, _ = _post(srv, f"/api/shipment/{FUEL_GID}/ledger", {"op": "original", "value": typed})
    assert code == 200 and _rows(app, FUEL)[0]["amount"] == shown


def test_a_credit_line_stays_a_credit(app):
    """The typed value is the magnitude: the reason (credit) of the line is not touched."""
    ln = _line(app, FUEL)
    app.decide(FUEL, {"action": "correct", "mode": "single", "correction": {"rows": {ln["nid"]: {"reason": "credit"}}}})
    assert _line(app, FUEL)["amount"] == "-40.00" and _total(app, FUEL_GID) == "60.00"
    _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="25")
    ln = _line(app, FUEL)
    assert (ln["amount"], ln["parser_amount"], ln["raw"]) == ("-25.00", "-40.00", "25") and _total(app, FUEL_GID) == "75.00"
    assert app.store.claim_state(FUEL)["correction"] == {"rows": {ln["nid"]: {"reason": "credit", "value": "25"}}}


# ------------------------------------------------------------------ take out and restore
def test_take_out_keeps_the_line_in_place_and_restore_puts_it_back(app):
    ln = _line(app, FUEL)
    n_rows = len(_rows(app, FUEL))
    _op(app, FUEL_GID, op="exclude", line_id=ln["line_id"])
    assert app.store.claim_state(FUEL)["correction"] == {"rows": {ln["nid"]: {"reason": "removed"}}}   # the one state
    out = _line(app, FUEL)
    assert len(_rows(app, FUEL)) == n_rows                                    # still there, in place
    assert (out["excluded"], out["in_total"], out["amount"], out["balance"], out["state_label"]) == \
        (True, False, "40.00", "", "Not in the total")
    v = app.claim(FUEL, False)
    assert v["rows"][0]["reason"] == "removed" and v["rows"][0]["handling"] == "CONTEXT"
    assert v["rows"][0]["reason_label"] == "Taken out of the total by the reviewer" and v["rows"][0]["into_total"] == "0.00"
    assert v["totals"][2]["v"] == "100.00" == _total(app, FUEL_GID) and v["review"] == "CORRECTED"
    e, p = _last(app)
    assert e["action"] == "LEDGER_LINE_REMOVED" and (p["before"], p["after"]) == ("In the total", "Not in the total")
    assert (p["total_before"], p["total_after"]) == ("140.00", "100.00")
    with pytest.raises(ValueError, match="already out of the total"):
        _op(app, FUEL_GID, op="exclude", line_id=ln["line_id"])
    with pytest.raises(ValueError, match="restore it"):
        _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="5")
    _op(app, FUEL_GID, op="restore", line_id=ln["line_id"])
    back = _line(app, FUEL)
    assert (back["excluded"], back["in_total"], back["balance"]) == (False, True, "140.00")
    assert _total(app, FUEL_GID) == "140.00"
    # nothing of the correction is left: back to no decision (as Undo), not accepted for the reviewer
    st = app.store.claim_state(FUEL)
    assert st["status"] is None and st["correction"] is None and app.claim(FUEL, False)["review"] == "NOT_REVIEWED"
    e, p = _last(app)
    assert e["action"] == "LEDGER_LINE_RESTORED" and e["detail"].endswith(
        "New total 100.00 to 140.00. Claim 1 is back to no decision: no change of it is left.")
    with pytest.raises(ValueError, match="nothing to restore"):
        _op(app, FUEL_GID, op="restore", line_id=ln["line_id"])


def test_restore_puts_back_the_reason_the_line_had_before(app):
    ln = _line(app, FUEL)
    app.decide(FUEL, {"action": "correct", "mode": "single", "correction": {"rows": {ln["nid"]: {"reason": "credit"}}}})
    _op(app, FUEL_GID, op="exclude", line_id=ln["line_id"])
    assert _line(app, FUEL)["amount"] == "-40.00" and _total(app, FUEL_GID) == "100.00"
    _op(app, FUEL_GID, op="restore", line_id=ln["line_id"])
    assert _line(app, FUEL)["amount"] == "-40.00" and _total(app, FUEL_GID) == "60.00"
    assert app.store.claim_state(FUEL)["correction"] == {"rows": {ln["nid"]: {"reason": "credit"}}}


def test_removed_is_a_context_reason_of_the_reading_editor(app):
    """Taking out in the reading table (reason `removed`) is the same state: the ledger shows the line taken out."""
    reasons = {r["key"]: r for r in V.options()["reasons"]}
    assert reasons["removed"]["handling"] == "CONTEXT" and reasons["removed"]["label"].startswith("Taken out")
    ln = _line(app, FUEL)
    clean, errors = validate_correction(app.data, FUEL, {"rows": {ln["nid"]: {"reason": "removed"}}})
    assert errors == [] and clean == {"rows": {ln["nid"]: {"reason": "removed"}}}
    app.decide(FUEL, {"action": "correct", "mode": "single", "correction": clean})
    out = _line(app, FUEL)
    assert out["excluded"] and not out["in_total"] and _total(app, FUEL_GID) == "100.00"
    _op(app, FUEL_GID, op="restore", line_id=ln["line_id"])
    assert _total(app, FUEL_GID) == "140.00" and app.store.claim_state(FUEL)["status"] is None


# ------------------------------------------------------------------ the status rule
def test_status_accepted_becomes_corrected_and_the_log_says_so(app):
    app.decide(FUEL, {"action": "accept", "mode": "single"})
    ln = _line(app, FUEL)
    assert ln["state"] == "ACCEPTED"
    _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="41")
    assert app.store.claim_state(FUEL)["status"] == "CORRECTED"
    e, p = _last(app)
    assert e["detail"].endswith("Claim 1: no changes needed replaced by changed.")
    assert p["status"] == {FUEL: {"before": "ACCEPTED", "after": "CORRECTED"}}


def test_status_on_hold_stays_on_hold_and_the_correction_counts(app):
    app.decide(FUEL, {"action": "hold", "mode": "single"})
    ln = _line(app, FUEL)
    _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="41")
    st = app.store.claim_state(FUEL)
    assert st["status"] == "ON_HOLD" and st["correction"] == {"rows": {ln["nid"]: {"value": "41"}}}
    assert _total(app, FUEL_GID) == "141.00" and app.claim(FUEL, False)["reading_state"] == "CORRECTED"   # U-03
    assert _last(app)[0]["detail"].endswith("Claim 1 stays on hold; its changes count.")
    # undoing the hold keeps the correction made during it
    app.decide(FUEL, {"action": "undo", "mode": "single"})
    assert app.store.claim_state(FUEL)["status"] == "CORRECTED" and _total(app, FUEL_GID) == "141.00"
    # on hold, and the correction emptied: still on hold
    app.decide(FUEL, {"action": "hold", "mode": "single"})
    _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="40")
    st = app.store.claim_state(FUEL)
    assert st["status"] == "ON_HOLD" and st["correction"] is None and _total(app, FUEL_GID) == "140.00"


def test_status_back_to_empty_is_no_decision_not_accepted(app):
    app.decide(FUEL, {"action": "accept", "mode": "single"})
    ln = _line(app, FUEL)
    _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="41")
    _op(app, FUEL_GID, op="amount", line_id=ln["line_id"], value="40")
    st = app.store.claim_state(FUEL)
    assert st["status"] is None and st["correction"] is None
    assert _line(app, FUEL)["state"] == "PROPOSED"


def test_parsed_correctly_drops_the_ledger_corrections_and_the_log_says_so(app):
    ln = _line(app, FUEL)
    _op(app, FUEL_GID, op="exclude", line_id=ln["line_id"])
    app.decide(FUEL, {"action": "accept", "mode": "single", "confirm_undo": True})   # task 40e: confirmed
    assert app.store.claim_state(FUEL)["status"] == "ACCEPTED" and _total(app, FUEL_GID) == "140.00"
    assert _line(app, FUEL)["in_total"]
    assert _last(app)[0]["detail"] == "No changes needed. The 1 change on this claim was undone."


def test_original_and_dismiss_change_no_claim_status(app):
    key = _sug(app, S1_LATER)[0]["key"]
    _op(app, S1, op="original", value="250")
    _op(app, S1, op="suggestion", key=key, decision="dismiss")
    assert app.store.states() == {}
    assert all(json.loads(e["payload"])["status"] == {} for e in app.store.log())


# ------------------------------------------------------------------ the unlocked reading: one draft
def test_an_edit_of_the_unlocked_claim_goes_into_its_draft_and_nothing_is_saved(app):
    ln = _line(app, S1_LATER)
    other = _line(app, S1_FIRST)
    draft = {"rows": {ln["nid"]: {"charge": "FUEL.SURCHARGE"}}}
    r = _op(app, S1, op="amount", line_id=ln["line_id"], value="1,000", draft=draft, claim=S1_LATER)
    assert r["saved"] is False and r["draft"] == {"rows": {ln["nid"]: {"charge": "FUEL.SURCHARGE", "value": "1000"}}}
    r2 = _op(app, S1, op="exclude", line_id=ln["line_id"], draft=r["draft"], claim=S1_LATER)
    assert r2["draft"]["rows"][ln["nid"]]["reason"] == "removed" and r2["saved"] is False
    assert app.store.log() == [] and app.store.states() == {} and app.store.shipment_states() == {}
    # the preview of the draft: the ledger and the calculation block follow it before anything is saved
    pv = app.preview(S1_LATER, r["draft"])["view"]
    assert pv["totals"][2]["v"] == "1,400.00" == pv["shipment_ledger"]["new_total"]
    assert app.claim(S1_LATER, False)["totals"][2]["v"] == "1,850.00"
    # a refused value is refused in the draft too
    with pytest.raises(ValueError, match="not a valid amount"):
        _op(app, S1, op="amount", line_id=ln["line_id"], value="12,50", draft=draft, claim=S1_LATER)
    # a line of another claim is saved at once, draft or not
    r3 = _op(app, S1, op="amount", line_id=other["line_id"], value="200", draft=draft, claim=S1_LATER)
    assert r3 == {"ok": True, "saved": True, "changed": True}
    assert app.store.claim_state(S1_FIRST)["status"] == "CORRECTED" and app.store.claim_state(S1_LATER)["status"] is None
    # a suggestion that names a line of the unlocked claim waits for the draft
    key = _sug(app, S1_LATER)[0]["key"]
    with pytest.raises(ValueError, match="save or discard"):
        _op(app, S1, op="suggestion", key=key, decision="confirm", draft={}, claim=S1_FIRST)


# ------------------------------------------------------------------ suggestions
def _in_total_sum(rows):
    orig = Decimal(rows[0]["amount"].replace(",", ""))
    return orig + sum(Decimal(r["amount"].replace(",", "")) for r in rows if r["row"] in ("LINE", "VOID") and r["in_total"])


def test_a_suggestion_is_never_in_a_total_until_confirmed(app):
    for did in (S1_LATER, app.data.shipments[S13].claim_ids[-1]):
        rows = _rows(app, did)
        sugs = [r for r in rows if r["row"] == "SUGGESTION"]
        assert sugs and all(r["state"] == "OPEN" and r["in_total"] is False and r["balance"] == "" for r in sugs)
        assert all(r["not_counted"] == "Not in the total" and Decimal(r["amount"].replace(",", "")) < 0 for r in sugs)
        total = Decimal(rows[-1]["balance"].replace(",", ""))
        assert rows[-1]["row"] == "TOTAL" and total == _in_total_sum(rows)           # every line, no suggestion
    assert _total(app, S1) == "1,850.00"                                               # 100 + 300 + 1,450


def test_confirm_takes_the_named_lines_out_and_undo_puts_them_back(app):
    s = _sug(app, S1_LATER)[0]
    assert (s["strength_label"], s["review_type"], s["cls"], s["amount"], s["did"]) == \
        ("Possible relation", "TWO_READINGS", "ft-TWO_READINGS", "-300.00", S1_LATER)
    first = _line(app, S1_FIRST)
    assert s["removes"] == [first["line_id"]]
    _op(app, S1, op="suggestion", key=s["key"], decision="confirm")
    assert _total(app, S1) == "1,550.00"
    assert _line(app, S1_FIRST)["excluded"] and app.store.claim_state(S1_FIRST)["status"] == "CORRECTED"
    assert app.store.claim_state(S1_LATER)["status"] is None                # only the claim that owns the line
    s2 = _sug(app, S1_LATER)[0]
    assert (s2["state"], s2["state_label"], s2["in_total"], s2["amount"]) == \
        ("CONFIRMED", "Confirmed by reviewer", False, "-300.00")
    e, p = _last(app)
    assert e["action"] == "SUGGESTION_CONFIRMED" and e["dispute_id"] == S1_LATER
    assert (p["key"], p["before"], p["after"], p["total_before"], p["total_after"], p["lines"]) == \
        (s["key"], "Suggested", "Confirmed by reviewer", "1,850.00", "1,550.00", [first["line_id"]])
    assert "Taken out of the total: Claim 1 DRIVER DETENTION (generic) 300.00." in e["detail"]
    assert e["detail"].endswith("Claim 1 is now changed.")
    with pytest.raises(ValueError, match="already confirmed"):
        _op(app, S1, op="suggestion", key=s["key"], decision="confirm")
    with pytest.raises(ValueError, match="already has a decision"):
        _op(app, S1, op="suggestion", key=s["key"], decision="dismiss")
    _op(app, S1, op="suggestion", key=s["key"], decision="reopen")
    assert _total(app, S1) == "1,850.00" and _sug(app, S1_LATER)[0]["state"] == "OPEN"
    assert not _line(app, S1_FIRST)["excluded"] and app.store.claim_state(S1_FIRST)["status"] is None
    e, p = _last(app)
    assert e["action"] == "SUGGESTION_REOPENED" and (p["total_before"], p["total_after"]) == ("1,550.00", "1,850.00")
    with pytest.raises(ValueError, match="no decision to undo"):
        _op(app, S1, op="suggestion", key=s["key"], decision="reopen")


def test_undo_of_a_confirmation_puts_back_only_the_lines_it_took_out(app):
    """A line the reviewer took out by hand before confirming stays out when the confirmation is undone."""
    last = app.data.shipments[S13].claim_ids[-1]
    sugs = _sug(app, last)
    wide = max(sugs, key=lambda r: len(r["removes"]))
    if len(wide["removes"]) < 2:
        pytest.skip("no suggestion naming two lines in the synthetic run")
    a, b = wide["removes"][:2]
    _op(app, S13, op="exclude", line_id=a)
    wide = next(r for r in _sug(app, last) if b in r["removes"])
    _op(app, S13, op="suggestion", key=wide["key"], decision="confirm")
    _op(app, S13, op="suggestion", key=wide["key"], decision="reopen")
    out = {r["line_id"]: r["excluded"] for r in _lines(app, last)}
    assert out[a] is True and out[b] is False


def test_dismiss_changes_no_total_and_can_be_undone(app):
    s = _sug(app, S1_LATER)[0]
    _op(app, S1, op="suggestion", key=s["key"], decision="dismiss")
    assert _total(app, S1) == "1,850.00" and app.store.states() == {}
    d = _sug(app, S1_LATER)[0]
    assert (d["state"], d["state_label"], d["in_total"]) == ("DISMISSED", "Dismissed by reviewer", False)
    e, p = _last(app)
    assert e["action"] == "SUGGESTION_DISMISSED" and (p["before"], p["after"]) == ("Suggested", "Dismissed by reviewer")
    assert p["total_before"] == p["total_after"] == "1,850.00"
    _op(app, S1, op="suggestion", key=s["key"], decision="reopen")
    assert _sug(app, S1_LATER)[0]["state"] == "OPEN" and app.store.shipment_states()[S1]["suggestions"] == {}


def test_a_confirmed_suggestion_whose_line_is_restored_is_open_again(app):
    s = _sug(app, S1_LATER)[0]
    _op(app, S1, op="suggestion", key=s["key"], decision="confirm")
    _op(app, S1, op="restore", line_id=s["removes"][0])
    assert _sug(app, S1_LATER)[0]["state"] == "OPEN" and _total(app, S1) == "1,850.00"


def test_unknown_key_line_op_and_decision_are_refused(app):
    for body, word in [({"op": "suggestion", "key": "nope", "decision": "confirm"}, "not a suggestion"),
                       ({"op": "suggestion", "key": _sug(app, S1_LATER)[0]["key"], "decision": "approve"}, "decision must be"),
                       ({"op": "exclude", "line_id": "syn#r001:#99"}, "not a line"),
                       ({"op": "exclude", "line_id": "syn#r006:#1"}, "not a line"),       # a line of another shipment
                       ({"op": "pay"}, "op must be"), ({"op": "amount", "line_id": "x", "value": "1", "mode": "bulk"}, "mode")]:
        with pytest.raises(ValueError, match=word):
            _op(app, S1, **body)
    with pytest.raises(LookupError):
        _op(app, "PPGTM.NOPE", op="original_reset")
    assert app.store.log() == []


# ------------------------------------------------------------------ the log
def test_the_log_is_append_only_and_the_shipment_log_lists_every_action(app):
    ln = _line(app, S1_FIRST)
    key = _sug(app, S1_LATER)[0]["key"]
    _op(app, S1, op="amount", line_id=ln["line_id"], value="310")
    _op(app, S1, op="exclude", line_id=ln["line_id"])
    _op(app, S1, op="restore", line_id=ln["line_id"])
    _op(app, S1, op="original", value="120")
    _op(app, S1, op="original_reset")
    _op(app, S1, op="suggestion", key=key, decision="dismiss")
    _op(app, S1, op="suggestion", key=key, decision="reopen")
    _op(app, S1, op="suggestion", key=key, decision="confirm")
    _op(app, FUEL_GID, op="original", value="1")                       # another shipment: not in this one's log
    log = app.claim(S1_LATER, False)["shipment_ledger"]["log"]
    assert [e["action"] for e in log] == ["SUGGESTION_CONFIRMED", "SUGGESTION_REOPENED", "SUGGESTION_DISMISSED",
                                          "ORIGINAL_RESET", "ORIGINAL_CHANGED", "LEDGER_LINE_RESTORED",
                                          "LEDGER_LINE_REMOVED", "LEDGER_AMOUNT_CHANGED"]      # newest first
    assert [e["action_label"] for e in log] == [TERMS["log_action"][e["action"]] for e in log]
    assert all(e["before"] and e["after"] and e["reviewer"] == "tester" and e["at"] for e in log)
    assert [(e["before"], e["after"]) for e in log][3:7] == [("120.00", "100.00"), ("100.00", "120.00"),
                                                            ("Not in the total", "In the total"),
                                                            ("In the total", "Not in the total")]
    amount = log[-1]
    assert (amount["before"], amount["after"], amount["claim"]) == ("300.00", "310.00", "Claim 1")
    for sql in ("UPDATE review_log SET detail = 'x'", "DELETE FROM review_log"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            with app.store.con:
                app.store.con.execute(sql)
    assert len(app.store.log()) == 9


# ------------------------------------------------------------------ Original
def _cell(app, name, gid, key, **kw):
    t = V.table(app.ctx(), name, filters={"shipment": gid}, **kw)
    return t["rows"][0]["cells"][[c["key"] for c in t["cols"]].index(key)]["t"]


def test_original_override_reaches_every_page_list_and_export(app):
    carrier = app.data.shipments[FUEL_GID].carrier
    before = V.carrier_page(app.ctx(), carrier)["original"]
    all_before = V.overview(app.ctx())["original"]
    _op(app, FUEL_GID, op="original", value="1,000.50")
    assert app.store.shipment_states()[FUEL_GID]["original"] == Decimal("1000.50")
    assert app.store.states() == {}                                              # no claim status changes
    # Shipments list, shipment page, claim page, Orders, Carriers
    assert (_cell(app, "shipments", FUEL_GID, "original"), _cell(app, "shipments", FUEL_GID, "total"),
            _cell(app, "shipments", FUEL_GID, "change")) == ("1,000.50", "1,040.50", "40.00")
    page = V.shipment_page(app.ctx(), FUEL_GID)
    assert (page["original"], page["total"]) == ("1,000.50", "1,040.50")
    v = app.claim(FUEL, False)
    assert v["totals"][2]["v"] == "1,040.50" and v["totals"][2]["sub"].startswith("Balance after this claim: 1,040.50")
    rows = v["shipment_ledger"]["rows"]
    assert (rows[0]["row"], rows[0]["amount"], rows[0]["parser_amount"], rows[0]["overridden"], rows[0]["raw"]) == \
        ("ORIGINAL", "1,000.50", "100.00", True, "1000.50")
    assert [r["balance"] for r in rows if r["row"] == "LINE"] == ["1,040.50"] and rows[-1]["balance"] == "1,040.50"
    assert _cell(app, "orders", FUEL_GID, "total") == "1,040.50"
    delta = Decimal("900.50")
    as_dec = lambda x: Decimal(x.replace(",", ""))  # noqa: E731
    assert as_dec(V.carrier_page(app.ctx(), carrier)["original"]) == as_dec(before) + delta
    assert as_dec(V.overview(app.ctx())["original"]) == as_dec(all_before) + delta
    ct = V.table(app.ctx(), "carriers", filters={"carrier": carrier})
    assert as_dec(ct["rows"][0]["cells"][[c["key"] for c in ct["cols"]].index("original")]["t"]) == as_dec(before) + delta
    # the xlsx exports
    for name, col in (("shipments", "New total (proposed)"), ("orders", "Shipment new total (proposed)")):
        ws = load_workbook(io.BytesIO(V.export_xlsx(V.table(app.ctx(), name, filters={"shipment": FUEL_GID})))).active
        head = [c.value for c in ws[1]]
        assert ws.cell(row=2, column=head.index(col) + 1).value == 1040.5
        if name == "shipments":
            assert ws.cell(row=2, column=head.index("Original") + 1).value == 1000.5
    e, p = _last(app)
    assert e["action"] == "ORIGINAL_CHANGED" and e["dispute_id"] is None
    assert e["detail"] == f"Shipment {FUEL_GID}: original amount 100.00 to 1,000.50. New total 140.00 to 1,040.50."
    assert (p["gid"], p["field"], p["before"], p["after"]) == (FUEL_GID, "original", "100.00", "1,000.50")
    # with a correction on top, and reset
    _op(app, FUEL_GID, op="amount", line_id=_line(app, FUEL)["line_id"], value="50")
    assert _cell(app, "shipments", FUEL_GID, "total") == "1,050.50"
    _op(app, FUEL_GID, op="original_reset")
    assert _cell(app, "shipments", FUEL_GID, "total") == "150.00" and not _rows(app, FUEL)[0]["overridden"]
    e, p = _last(app)
    assert e["action"] == "ORIGINAL_RESET" and (p["before"], p["after"]) == ("1,000.50", "100.00")
    assert app.store.shipment_states()[FUEL_GID]["original"] is None
    assert _op(app, FUEL_GID, op="original_reset") == {"ok": True, "saved": False, "changed": False}
    assert _op(app, FUEL_GID, op="original", value="100") == {"ok": True, "saved": False, "changed": False}


# ------------------------------------------------------------------ the ledger export
def test_the_ledger_export_holds_exactly_the_rows_of_the_page_in_order(app):
    key = _sug(app, S1_LATER)[0]["key"]
    _op(app, S1, op="amount", line_id=_line(app, S1_LATER)["line_id"], value="1,400")
    _op(app, S1, op="suggestion", key=key, decision="confirm")
    rows = _rows(app, S1_LATER)
    t = V.table(app.ctx(), "ledger", scope=S1)
    wb = load_workbook(io.BytesIO(V.export_xlsx(t, run_id=app.data.run_id, now="2026-11-29 10:00")))
    ws = wb.active
    head = [c.value for c in ws[1]]
    assert head == ["#", "Claim", "Row", "Line", "Flag types", "Amount", "Parser amount", "Balance", "In the total",
                    "Status", "Amount type", "Charge code"]
    got = [dict(zip(head, (c.value for c in r))) for r in ws.iter_rows(min_row=2)]
    num = lambda x: float(x.replace(",", "")) if x else ""  # noqa: E731
    want = [{"#": r["n"], "Claim": r["where"], "Row": V.LEDGER_KIND[r["row"]], "Line": r["line"],
             "Flag types": ", ".join(f["label"] for f in r["flags"]), "Amount": num(r["amount"]),
             "Parser amount": num(r["parser_amount"]), "Balance": num(r["balance"]),
             "In the total": {True: "Yes", False: "No", None: ""}[r["in_total"]], "Status": r["state_label"],
             "Amount type": r.get("kind_label", ""), "Charge code": r.get("charge_code", "")}
            for r in rows]
    assert [{k: ("" if v is None else v) for k, v in g.items()} for g in got] == want
    kinds = [g["Row"] for g in got]
    assert kinds == ["Original amount", "Claim", "Line", "Claim", "Line", "Suggestion", "New total"]
    assert [g["In the total"] or "" for g in got] == ["Yes", "", "No", "", "Yes", "No", ""]
    assert got[-1]["Balance"] == 1500.0 and got[2]["Amount"] == 300.0 and got[4]["Parser amount"] == 1450.0
    assert got[5]["Status"] == "Confirmed by reviewer" and got[5]["Flag types"] == "Two possible readings"
    # the Notes sheet carries the definition of New total
    notes = {r[0].value: r[1].value for r in wb["Notes"].iter_rows()}
    assert notes["New total"] == TERMS["export_scope"]["new_total"]["definition"]
    with pytest.raises(ValueError, match="unknown shipment"):
        V.table(app.ctx(), "ledger", scope="PPGTM.NOPE")


def test_the_ledger_export_over_http(app, srv):
    r = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/export/ledger?scope={S1}", timeout=10)
    wb = load_workbook(io.BytesIO(r.read()))
    ws = wb.active
    assert ws.max_row == len(_rows(app, S1_LATER)) + 1 and 'filename="ledger.xlsx"' in r.headers["Content-Disposition"]
    assert {"ledger", "Notes", "Parse details", "Audit trail"} == set(wb.sheetnames)
    assert {r["Claim"] for r in _xlsx_rows(wb["Parse details"])} == {"Claim 1", "Claim 2"}


def _xlsx_rows(ws):
    values = list(ws.values)
    return [dict(zip(values[0], r)) for r in values[1:]]


# ------------------------------------------------------------------ flags and colours
def test_ledger_lines_carry_their_flag_types_and_one_colour_definition_per_type():
    for key, t in TERMS["flag_types"].items():
        want = {"fg": "#8E1B12", "bg": "#FBE4E1", "border": "#8E1B12"} if t["red"] else \
            {"fg": "#7A4B00", "bg": "#FFF8EA", "border": "#B26A00"}
        assert t["color"] == want, key


def test_a_flagged_line_has_its_flag_marker_and_the_claims_table_its_type_badges(app):
    ln = _line(app, S1_LATER)
    assert ln["flags"] == [{"type": "TWO_READINGS", "label": "Two possible readings", "cls": "ft-TWO_READINGS"}]
    assert _line(app, S1_FIRST)["flags"] == []
    notes = [n for r in app.claim(S1_LATER, False)["rows"] for n in r["notes"]] + app.claim(S1_LATER, False)["top_notes"]
    assert notes and all(n["cls"] == "ft-" + n["type"] for n in notes)
    t = V.table(app.ctx(), "claims", filters={"claim": f"{S1} · claim 2"})
    cell = t["rows"][0]["cells"][[c["key"] for c in t["cols"]].index("types")]
    assert [x["key"] for x in cell["types"]] == ["TWO_READINGS", "MISSING"]          # the order of review_terms
    assert cell["t"] == ", ".join(x["label"] for x in cell["types"])


# ------------------------------------------------------------------ malformed bodies (task 38, U-10)
MALFORMED = [
    {"op": ["amount"]},
    {"op": {"x": 1}},
    {"op": "amount", "line_id": ["syn#r001:#3"], "value": "1"},
    {"op": "amount", "line_id": {"a": 1}, "value": "1"},
    {"op": "amount", "line_id": "syn#r001:#3", "value": {"a": 1}},
    {"op": "amount", "line_id": "syn#r001:#3", "value": None},
    {"op": "exclude", "line_id": 7},
    {"op": "restore", "line_id": None},
    {"op": "original", "value": ["1"]},
    {"op": "suggestion", "key": ["k"], "decision": "confirm"},
    {"op": "suggestion", "key": "k", "decision": {"x": 1}},
    {"op": "exclude", "line_id": "syn#r001:#3", "mode": ["batch"]},
    {"op": "exclude", "line_id": "syn#r001:#3", "draft": ["x"], "claim": "syn#r001"},
    {"op": "exclude", "line_id": "syn#r001:#3", "draft": {"rows": {"#3": {"reason": ["added"]}}}, "claim": "syn#r001"},
    {"op": "exclude", "line_id": "syn#r001:#3", "draft": {"rows": []}, "claim": {"a": 1}},
]


@pytest.mark.parametrize("body", MALFORMED)
def test_malformed_bodies_get_a_400_and_the_server_stays_up(app, srv, body):
    code, out = _post(srv, f"/api/shipment/{S1}/ledger", body)
    assert code == 400 and out["error"], (code, out)
    assert app.store.log() == [] and app.store.states() == {} and app.store.shipment_states() == {}
    r = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/meta", timeout=10)
    assert r.status == 200


def test_endpoint_answers_404_for_an_unknown_shipment_and_400_for_a_non_object(app, srv):
    assert _post(srv, "/api/shipment/PPGTM.NOPE/ledger", {"op": "original_reset"})[0] == 404
    assert _post(srv, f"/api/shipment/{S1}/ledger", ["x"])[0] == 400
    code, out = _post(srv, f"/api/shipment/{S1}/ledger", {"op": "original", "value": "150", "mode": "batch"})
    assert (code, out) == (200, {"ok": True, "saved": True, "changed": True})
    assert app.store.log()[-1]["mode"] == "batch" and _total(app, S1) == "1,900.00"


def test_no_payment_words_in_the_new_terms():
    import re
    banned = re.compile(r"\b(approv\w*|den(y|ied|ial)|reject\w*|should be paid|pay this|recommend\w*)\b", re.I)
    texts = [TERMS["ledger"]["status_rule"], TERMS["ledger"]["changes_title"], json.dumps(TERMS["suggestions"])]
    texts += [v for k, v in TERMS["log_action"].items() if k.startswith(("LEDGER_", "ORIGINAL_", "SUGGESTION_"))]
    assert not any(banned.search(t) for t in texts) and not any("—" in t for t in texts)
