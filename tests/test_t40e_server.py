"""Task 40e, server side (no browser): a reviewer decides whether a claim needs a change now, not whether the parse is
right. Synthetic run database only (tests/ui_synth.py, made-up values). Covered: the reviewer name per request; Make
changes (`reopen`) in every status; Save changes with `stay`; the CORRECTED record's before / after and its detail;
No changes needed on a claim with changes (confirmation, each undo recorded); the ledger sent by the claim page
(`claim`, `unlocked`); the audit trail of a claim; review files written before this task; no old word anywhere a
person reads."""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest
from openpyxl import load_workbook

from freight_lineitems import review_views as V
from freight_lineitems.config import RULES
from freight_lineitems.review_app import App, ReviewServer

import ui_synth

FUEL, LUMPER = "syn#r006", "syn#r007"                    # one-claim shipments (original 100.00)
FUEL_GID = "SYNTM.00100010"
S1, S1_FIRST, S1_LATER = "SYNTM.00100001", "syn#r001", "syn#r002"   # two claims; one suggestion, of claim 2
T40_SWITCHES = {"same_charge_later": "add", "balance_due_ratio": "review", "suspected_duplicate": "flag"}
OLD_WORDS = ("Parsed correctly", "Parsed incorrectly", "accepted", "Accepted", "corrected", "Corrected", "correction")


@pytest.fixture(autouse=True)
def t40_switches(_rollup_switches_at_their_defaults, monkeypatch):
    for k, v in T40_SWITCHES.items():
        monkeypatch.setitem(RULES["rollup"], k, v)


@pytest.fixture(scope="module")
def run_db(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        for k, v in T40_SWITCHES.items():
            mp.setitem(RULES["rollup"], k, v)
        return ui_synth.build(tmp_path_factory.mktemp("t40e") / "run.sqlite")


@pytest.fixture
def app(run_db, tmp_path):
    a = App(run_db, tmp_path / "review.sqlite", "tester")
    yield a
    a.store.close()


@pytest.fixture
def srv(app):
    s = ReviewServer(app, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def _url(srv, path):
    return f"http://127.0.0.1:{srv.server_address[1]}{urllib.parse.quote(path, safe='/?=&')}"


def _get(srv, path):
    return urllib.request.urlopen(_url(srv, path)).read()


def _post(srv, path, body):
    req = urllib.request.Request(_url(srv, path), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def _line(app, did):
    return next(r for r in app.claim(did, False)["shipment_ledger"]["rows"] if r["row"] == "LINE" and r["did"] == did)


def _sug(app, did):
    return next(r for r in app.claim(did, False)["shipment_ledger"]["rows"] if r["row"] == "SUGGESTION")


def _nid(app, did):
    return app.claim(did, False)["rows"][0]["id"]


def _correct(app, did, value, **kw):
    return app.decide(did, {"action": "correct", "mode": "single",
                            "correction": {"rows": {_nid(app, did): {"value": value}}}} | kw)


def _total(app, did):
    return app.claim(did, False)["shipment_ledger"]["new_total"]


def _log(app):
    return [e | {"p": json.loads(e["payload"]) if e["payload"] else {}} for e in app.store.log()]


# ------------------------------------------------------------------ the reviewer name
def test_the_reviewer_name_of_each_request_is_stored_with_its_records(app, srv):
    assert _post(srv, f"/api/claim/{FUEL}/open", {"mode": "single", "reviewer": "  Ana M. "})[0] == 200
    assert _post(srv, f"/api/claim/{FUEL}/decide", {"action": "hold", "reviewer": "Ben_2"})[0] == 200
    assert app.store.claim_state(FUEL)["reviewer_id"] == "Ben_2"
    assert _post(srv, f"/api/claim/{FUEL}/decide", {"action": "undo"})[0] == 200          # no name: the default
    ln = _line(app, FUEL)
    assert _post(srv, f"/api/shipment/{FUEL_GID}/ledger", {"op": "exclude", "line_id": ln["line_id"],
                                                           "reviewer": "Ana M."})[0] == 200
    assert [(e["action"], e["reviewer_id"]) for e in _log(app)] == [
        ("OPENED", "Ana M."), ("PUT_ON_HOLD", "Ben_2"), ("DECISION_UNDONE", "tester"), ("LEDGER_LINE_REMOVED", "Ana M.")]
    assert app.store.reviewer_id == "tester"                 # restored after every request


@pytest.mark.parametrize("name", ["", "   ", "x" * 41, "a@b.c", "<b>", "Ana;", 7, ["Ana"], "Zoë"])
def test_an_invalid_reviewer_name_is_a_400_and_nothing_is_written(app, srv, name):
    for path, body in ((f"/api/claim/{FUEL}/open", {"mode": "single"}), (f"/api/claim/{FUEL}/decide", {"action": "hold"}),
                       (f"/api/shipment/{FUEL_GID}/ledger", {"op": "original", "value": "90"}),
                       ("/api/review/start", {"rate": 0})):
        code, r = _post(srv, path, body | {"reviewer": name})
        assert code == 400 and "reviewer" in r["error"], (path, name, r)
    assert app.store.log() == [] and app.store.reviewer_id == "tester"


# ------------------------------------------------------------------ decide
def test_make_changes_writes_one_record_in_every_status(app):
    seen = []
    for prepare, was in ((None, "no decision"), ({"action": "accept"}, "no changes needed"),
                         ({"action": "undo"}, "no decision"), ({"action": "hold"}, "on hold"),
                         ("correct", "changed")):
        if prepare == "correct":
            _correct(app, FUEL, "45")
        elif prepare:
            app.decide(FUEL, prepare)
        before, st = len(app.store.log()), app.store.claim_state(FUEL)
        app.decide(FUEL, {"action": "reopen", "mode": "single"})
        log = _log(app)
        assert len(log) == before + 1 and app.store.claim_state(FUEL) == st      # one record, nothing else changes
        e = log[-1]
        assert (e["action"], e["detail"]) == ("MAKE_CHANGES", f"Make changes chosen. Was: {was}.")
        assert e["p"] == {"was": st["status"], "now": st["status"]}
        seen.append(st["status"])
    assert seen == [None, "ACCEPTED", None, "ON_HOLD", "CORRECTED"]
    assert not [e for e in _log(app) if e["action"] == "REOPENED"]


def test_save_changes_with_stay_keeps_the_page_on_the_claim(app):
    app.start(100)
    q = [x["dispute_id"] for x in app.store.queue()]
    did = next(d for d in q if app.claim(d, False)["rows"])
    body = {"action": "correct", "mode": "batch", "correction": {"rows": {_nid(app, did): {"value": "7"}}}}
    assert app.decide(did, body | {"stay": True})["next"] is None
    assert app.store.claim_state(did)["status"] == "CORRECTED"
    assert app.decide(did, body | {"correction": {"rows": {_nid(app, did): {"value": "8"}}}})["next"] is not None


def test_the_saved_record_keeps_before_and_after_and_its_detail_lists_only_what_is_new(app):
    v = app.claim(S1_LATER, False)
    a, b = [r["id"] for r in v["rows"]][:2] if len(v["rows"]) > 1 else (v["rows"][0]["id"], None)
    app.decide(S1_LATER, {"action": "correct", "correction": {"rows": {a: {"value": "11"}}}, "note": "first"})
    e1 = _log(app)[-1]
    s1 = e1["p"]["changes_after"]
    assert e1["p"]["changes_before"] == [] and len(s1) == 1 and "to 11" in s1[0]
    assert e1["detail"] == s1[0] + ". Note: first" and (e1["p"]["was"], e1["p"]["now"]) == (None, "CORRECTED")
    # a second save with the first change kept and one more: only the new one is in the detail
    kind = {"reason": "history"}
    app.decide(S1_LATER, {"action": "correct", "correction": {"rows": {a: {"value": "11"} | kind}}})
    e2 = _log(app)[-1]
    assert e2["p"]["changes_before"] == s1 and e2["p"]["changes_after"] != s1
    assert e2["detail"] == e2["p"]["changes_after"][0] and "handling" in e2["detail"]
    # a save that puts everything back but another value: the old sentence is replaced, not "back to the parser"
    app.decide(S1_LATER, {"action": "correct", "correction": {"rows": {a: {"value": "12"}}}})
    e3 = _log(app)[-1]
    assert e3["p"]["changes_before"] == e2["p"]["changes_after"] and "to 12" in e3["detail"]
    assert "back to the parser's value" not in e3["detail"]
    if b is not None:
        app.decide(S1_LATER, {"action": "correct", "correction": {"rows": {b: {"value": "13"}}}})
        e4 = _log(app)[-1]
        assert e4["detail"] == (e4["p"]["changes_after"][0] + "; back to the parser's value: "
                                + e3["p"]["changes_after"][0])
    with pytest.raises(ValueError, match="nothing was changed; use No changes needed instead"):
        app.decide(S1_LATER, {"action": "correct", "correction": {}})


def test_a_gone_change_is_recorded_as_back_to_the_parsers_value(app):
    st = app.store
    st.correct(FUEL, "single", {"rows": {"n1": {"value": "45"}}}, ["$40.00: value 40 to 45", "$9: value 9 to 8"])
    st.correct(FUEL, "single", {"rows": {"n1": {"value": "45"}}}, ["$40.00: value 40 to 45", "added line: 3"],
               before=["$40.00: value 40 to 45", "$9: value 9 to 8"])
    e = _log(app)[-1]
    assert e["detail"] == "added line: 3; back to the parser's value: $9: value 9 to 8"
    assert e["p"]["changes_before"] == ["$40.00: value 40 to 45", "$9: value 9 to 8"]


def test_no_changes_needed_on_a_claim_with_changes_needs_confirmation_and_records_every_undo(app):
    parser_total = _total(app, S1_LATER)
    key = _sug(app, S1_LATER)["key"]
    app.ledger(S1, {"op": "suggestion", "key": key, "decision": "confirm", "claim": S1_LATER, "unlocked": True})
    _correct(app, S1_LATER, "11")
    v = app.claim(S1_LATER, False)
    assert v["n_changes"] == 2 == len(v["changes"]) and v["changes"][1].startswith("Suggestion confirmed: ")
    assert "to 11" in v["changes"][0] and _total(app, S1_LATER) != parser_total
    n, states = len(app.store.log()), (app.store.states(), app.store.shipment_states())
    with pytest.raises(ValueError, match=r"^This will undo the 2 changes on this claim"):
        app.decide(S1_LATER, {"action": "accept", "mode": "single"})
    with pytest.raises(ValueError, match=r"^This will undo the 2 changes on this claim"):
        app.decide(S1_LATER, {"action": "accept", "mode": "single", "confirm_undo": "yes"})
    assert len(app.store.log()) == n and (app.store.states(), app.store.shipment_states()) == states
    app.decide(S1_LATER, {"action": "accept", "mode": "single", "confirm_undo": True, "reviewer": "Ana"})
    log = _log(app)[n:]
    assert [(e["action"], e["reviewer_id"]) for e in log] == [("SUGGESTION_REOPENED", "Ana"), ("ACCEPTED", "Ana")]
    assert log[-1]["detail"] == "No changes needed. The 2 changes on this claim were undone."
    assert log[-1]["p"]["undone"] == v["changes"] and (log[-1]["p"]["was"], log[-1]["p"]["now"]) == ("CORRECTED", "ACCEPTED")
    v = app.claim(S1_LATER, False)
    assert (v["review"], v["n_changes"], v["changes"], v["saved_correction"]) == ("ACCEPTED", 0, [], None)
    assert _total(app, S1_LATER) == parser_total and _sug(app, S1_LATER)["state"] == "OPEN"
    assert _line(app, S1_FIRST)["in_total"]


def test_a_dismissed_suggestion_alone_is_a_change_and_a_claim_without_changes_needs_no_confirmation(app):
    app.decide(FUEL, {"action": "accept", "mode": "single"})
    e = _log(app)[-1]
    assert e["detail"] == "No changes needed." and e["p"]["undone"] == []
    key = _sug(app, S1_LATER)["key"]
    app.ledger(S1, {"op": "suggestion", "key": key, "decision": "dismiss", "claim": S1_LATER, "unlocked": True})
    v = app.claim(S1_LATER, False)
    assert v["n_changes"] == 1 and v["changes"][0].startswith("Suggestion dismissed: ")
    with pytest.raises(ValueError, match=r"^This will undo the 1 change on this claim"):
        app.decide(S1_LATER, {"action": "accept"})
    app.decide(S1_LATER, {"action": "accept", "confirm_undo": True})
    assert [e["action"] for e in _log(app)[-2:]] == ["SUGGESTION_REOPENED", "ACCEPTED"]
    assert _log(app)[-1]["detail"] == "No changes needed. The 1 change on this claim was undone."
    assert _sug(app, S1_LATER)["state"] == "OPEN"


def test_undo_of_a_changed_claim_records_what_it_dropped(app):
    _correct(app, FUEL, "45")
    changes = app.claim(FUEL, False)["changes"]
    app.decide(FUEL, {"action": "undo"})
    e = _log(app)[-1]
    assert e["detail"] == f"Was: changed. The saved changes of this claim were undone: {changes[0]}."
    assert e["p"] == {"was": "CORRECTED", "now": None, "undone": changes}
    assert app.claim(FUEL, False)["n_changes"] == 0


# ------------------------------------------------------------------ the ledger sent by the claim page
def test_the_ledger_of_a_locked_claim_page_changes_nothing(app):
    ln = _line(app, FUEL)
    for body in ({"op": "amount", "line_id": ln["line_id"], "value": "41"}, {"op": "exclude", "line_id": ln["line_id"]},
                 {"op": "original", "value": "90"}, {"op": "original_reset"}):
        for lock in ({}, {"unlocked": False}, {"unlocked": "true"}):
            with pytest.raises(ValueError, match=r"^This claim is locked\. Choose Make changes first\.$"):
                app.ledger(FUEL_GID, body | {"claim": FUEL} | lock)
    with pytest.raises(ValueError, match="claim must be a claim of this shipment"):
        app.ledger(FUEL_GID, {"op": "original", "value": "90", "claim": LUMPER, "unlocked": True})
    assert app.store.log() == []


def test_a_line_or_suggestion_of_another_claim_is_refused_on_this_claims_page(app):
    other = _line(app, S1_FIRST)
    page = {"claim": S1_LATER, "unlocked": True}
    for body in ({"op": "amount", "line_id": other["line_id"], "value": "1"}, {"op": "exclude", "line_id": other["line_id"]},
                 {"op": "restore", "line_id": other["line_id"]}):
        with pytest.raises(ValueError, match=r"^This line belongs to another claim\. Open that claim to change it\.$"):
            app.ledger(S1, body | page)
    key = _sug(app, S1_LATER)["key"]
    for decision in ("confirm", "dismiss", "reopen"):
        with pytest.raises(ValueError, match=r"^This suggestion belongs to another claim\. Open that claim to change it\.$"):
            app.ledger(S1, {"op": "suggestion", "key": key, "decision": decision, "claim": S1_FIRST, "unlocked": True})
    assert app.store.log() == []


def test_an_own_line_is_saved_at_once_even_with_a_draft_and_an_own_suggestion_can_be_confirmed(app):
    ln = _line(app, S1_LATER)
    page = {"claim": S1_LATER, "unlocked": True}
    r = app.ledger(S1, {"op": "amount", "line_id": ln["line_id"], "value": "77",
                        "draft": {"rows": {ln["nid"]: {"value": "5"}}}} | page)
    assert r == {"ok": True, "saved": True, "changed": True}
    assert app.store.claim_state(S1_LATER)["correction"] == {"rows": {ln["nid"]: {"value": "77"}}}
    assert _log(app)[-1]["action"] == "LEDGER_AMOUNT_CHANGED"
    key = _sug(app, S1_LATER)["key"]
    assert app.ledger(S1, {"op": "suggestion", "key": key, "decision": "confirm"} | page)["saved"]
    assert _sug(app, S1_LATER)["state"] == "CONFIRMED" and not _line(app, S1_FIRST)["in_total"]
    assert app.ledger(S1, {"op": "original", "value": "1"} | page)["saved"]
    assert app.ledger(S1, {"op": "original_reset"} | page)["saved"]
    # a caller of task 40 (draft and claim, no `unlocked`): the edit of the open claim's line goes into the draft
    r = app.ledger(S1, {"op": "amount", "line_id": ln["line_id"], "value": "78", "claim": S1_LATER,
                        "draft": {"rows": {ln["nid"]: {"value": "77"}}}})
    assert r["saved"] is False and r["draft"] == {"rows": {ln["nid"]: {"value": "78"}}}


# ------------------------------------------------------------------ the audit trail
def _mixed(app):
    """A scenario that touches every action, under several reviewer names."""
    app.start(25, "Ana")
    app.raise_rate(100, "Ana")
    for d in (S1_FIRST, S1_LATER, FUEL, LUMPER):
        app.open(d, "single", "Ana")
    page = {"claim": S1_LATER, "unlocked": True, "reviewer": "Ben"}
    ln, key = _line(app, S1_LATER), _sug(app, S1_LATER)["key"]
    app.decide(S1_LATER, {"action": "reopen", "reviewer": "Ben"})
    app.ledger(S1, {"op": "amount", "line_id": ln["line_id"], "value": "77"} | page)
    app.ledger(S1, {"op": "suggestion", "key": key, "decision": "confirm"} | page)
    app.ledger(S1, {"op": "suggestion", "key": key, "decision": "reopen"} | page)
    app.ledger(S1, {"op": "suggestion", "key": key, "decision": "dismiss"} | page)
    app.ledger(S1, {"op": "exclude", "line_id": ln["line_id"]} | page)
    app.ledger(S1, {"op": "restore", "line_id": ln["line_id"]} | page)
    app.ledger(S1, {"op": "original", "value": "5"} | page)
    app.ledger(S1, {"op": "original_reset"} | page)
    _correct(app, S1_LATER, "78", reviewer="Ben", note="checked with the carrier")
    app.decide(S1_LATER, {"action": "hold", "reviewer": "Cy", "note": "waiting"})
    app.decide(S1_LATER, {"action": "undo", "reviewer": "Cy"})
    app.decide(S1_LATER, {"action": "accept", "confirm_undo": True, "reviewer": "Cy"})
    app.decide(S1_LATER, {"action": "undo", "reviewer": "Cy"})
    app.decide(FUEL, {"action": "accept", "reviewer": "Ana"})
    fl = _line(app, FUEL)                                   # the ledger replaces No changes needed by Changed
    app.ledger(FUEL_GID, {"op": "amount", "line_id": fl["line_id"], "value": "41", "claim": FUEL, "unlocked": True})
    app.decide(FUEL, {"action": "undo"})
    _correct(app, LUMPER, "9")
    app.decide(LUMPER, {"action": "hold"})
    app.decide(LUMPER, {"action": "undo"})


def test_the_audit_trail_is_the_claims_log_rows_one_to_one(app):
    _mixed(app)
    log = _log(app)
    audit = app.claim(S1_LATER, False)["audit"]
    assert [a["seq"] for a in audit] == sorted({a["seq"] for a in audit}, reverse=True)       # newest first, no doubles
    mine = {e["seq"] for e in log if e["dispute_id"] == S1_LATER or S1_LATER in (e["p"].get("status") or {})
            or str(e["p"].get("line_id", "")).startswith(S1_LATER + ":")}
    assert {a["seq"] for a in audit} == mine and len(mine) >= 14
    by = {e["seq"]: e for e in log}
    for a in audit:
        e = by[a["seq"]]
        assert (a["who"], a["action"], a["at"]) == (e["reviewer_id"], e["action"], e["at"].replace("T", " ")[:19])
        assert a["action_label"] == V.LA[a["action"]] and a["what"] == V.reword(e["detail"])
        assert set(a) == {"seq", "at", "who", "action", "action_label", "what", "before", "after"}
    got = [(a["action"], a["who"], a["before"], a["after"]) for a in reversed(audit)]
    assert got[0] == ("OPENED", "Ana", "", "") and audit[-1]["action_label"] == "Opened"
    assert got[1] == ("MAKE_CHANGES", "Ben", "No decision", "No decision")
    assert got[2][:2] == ("LEDGER_AMOUNT_CHANGED", "Ben") and got[2][3] == "77.00"
    assert ("SUGGESTION_CONFIRMED", "Ben", "Suggested", "Confirmed by reviewer") in got
    assert ("SUGGESTION_REOPENED", "Ben", "Confirmed by reviewer", "Suggested") in got
    assert ("SUGGESTION_DISMISSED", "Ben", "Suggested", "Dismissed by reviewer") in got
    assert ("LEDGER_LINE_REMOVED", "Ben", "In the total", "Not in the total") in got
    assert ("LEDGER_LINE_RESTORED", "Ben", "Not in the total", "In the total") in got
    saved = next(g for g in got if g[0] == "CORRECTED")
    assert saved[1] == "Ben" and "to 77" in saved[2] and "to 78" in saved[3]
    assert ("PUT_ON_HOLD", "Cy", "Changed", "On hold") in got
    assert ("DECISION_UNDONE", "Cy", "On hold", "Changed") in got
    assert ("ACCEPTED", "Cy", "Changed", "No changes needed") in got
    assert got[-1] == ("DECISION_UNDONE", "Cy", "No changes needed", "No decision")
    # the original amount is the shipment's, not this claim's: not in the claim's trail, still in the shipment's log
    assert not [a for a in audit if a["action"].startswith("ORIGINAL")]
    assert [x for x in app.claim(S1_LATER, False)["shipment_ledger"]["log"] if x["action"] == "ORIGINAL_RESET"]
    # a claim whose line another claim's suggestion took out has that record in its own trail
    first = app.claim(S1_FIRST, False)["audit"]
    assert {a["action"] for a in first} >= {"OPENED", "SUGGESTION_CONFIRMED", "SUGGESTION_REOPENED"}
    fuel = [(a["action"], a["before"], a["after"]) for a in reversed(app.claim(FUEL, False)["audit"])]
    assert fuel[1] == ("ACCEPTED", "No decision", "No changes needed")
    assert fuel[-1][0] == "DECISION_UNDONE" and "undone" in app.claim(FUEL, False)["audit"][0]["what"]


# ------------------------------------------------------------------ review files written before task 40e
OLD_4A0787B = [      # (action, claim, detail, payload) as commit 4a0787b wrote them
    ("ACCEPTED", FUEL, "Parser reading accepted.", {"note": None}),
    ("ACCEPTED", FUEL, "Parser reading accepted. The saved correction was dropped. Note: ok", {"note": "ok"}),
    ("DECISION_UNDONE", FUEL, "Was: accepted.", {"was": "ACCEPTED"}),
    ("DECISION_UNDONE", FUEL, "Was: corrected.", {"was": "CORRECTED"}),
    ("DECISION_UNDONE", FUEL, "Was: on hold. Restored to: corrected. The saved correction counts as before.",
     {"was": "ON_HOLD", "restored": "CORRECTED"}),
    ("DECISION_UNDONE", FUEL, "Was: on hold. Restored to: accepted.", {"was": "ON_HOLD", "restored": "ACCEPTED"}),
    ("REOPENED", FUEL, "Was: corrected.", None),
    ("LEDGER_AMOUNT_CHANGED", FUEL, "Claim 1 FUEL SURCHARGE 40.00: amount 40.00 to 41.00. New total 140.00 to 141.00. "
     "Claim 1: accepted replaced by corrected.", {"gid": FUEL_GID, "status": {FUEL: {"before": "ACCEPTED", "after": "CORRECTED"}}}),
    ("LEDGER_AMOUNT_CHANGED", FUEL, "Claim 1 FUEL SURCHARGE 40.00: amount 40.00 to 41.00. Claim 1 is now corrected.",
     {"gid": FUEL_GID, "status": {}}),
    ("LEDGER_AMOUNT_CHANGED", FUEL, "x. Claim 12 stays on hold; its correction counts.", {"gid": FUEL_GID}),
    ("LEDGER_LINE_RESTORED", FUEL, "x. Claim 1 stays on hold; nothing of its correction is left.", {"gid": FUEL_GID}),
    ("LEDGER_LINE_RESTORED", FUEL, "x. Claim 1 is back to no decision: nothing of its correction is left.",
     {"gid": FUEL_GID}),
    ("CORRECTED", FUEL, "$40.00: value 40 to 45. Note: typo", {"correction": {}, "note": "typo"}),
]
OLD_BEC14F3 = [      # the sentences commit bec14f3 could write (before the ledger of task 40)
    ("ACCEPTED", LUMPER, "Parser reading accepted.", {"note": None}),
    ("ACCEPTED", LUMPER, "Parser reading accepted. The saved correction was dropped.", {"note": None}),
    ("ACCEPTED", LUMPER, "No reading confirmed: the text has nothing to read.", {"note": None}),
    ("ACCEPTED", LUMPER, "Kept without a reading.", {"note": None}),
    ("PUT_ON_HOLD", LUMPER, "", {"note": None, "was": "CORRECTED"}),
    ("DECISION_UNDONE", LUMPER, "Was: on hold. Restored to: corrected. The saved correction counts as before.",
     {"was": "ON_HOLD", "restored": "CORRECTED"}),
    ("DECISION_UNDONE", LUMPER, "Was: on hold. Restored to: no decision.", {"was": "ON_HOLD", "restored": None}),
    ("DECISION_UNDONE", LUMPER, "Was: accepted.", {"was": "ACCEPTED"}),
    ("DECISION_UNDONE", LUMPER, "Was: corrected.", {"was": "CORRECTED"}),
    ("REOPENED", LUMPER, "Was: corrected.", None),
]


def _words(x):
    """Every string a person reads in a JSON answer: the values, not the keys."""
    if isinstance(x, dict):
        for v in x.values():
            yield from _words(v)
    elif isinstance(x, list):
        for v in x:
            yield from _words(v)
    elif isinstance(x, str):
        yield x


def _cells(data: bytes):
    for ws in load_workbook(io.BytesIO(data)).worksheets:
        for row in ws.iter_rows(values_only=True):
            for c in row:
                if isinstance(c, str):
                    yield c


def _old(words):
    return sorted({(w, s) for s in words for w in OLD_WORDS if w in s})


@pytest.mark.parametrize("rows", [OLD_4A0787B, OLD_BEC14F3], ids=["4a0787b", "bec14f3"])
def test_a_review_file_written_before_this_task_shows_only_the_new_words(app, rows):
    con = app.store.con
    with con:
        for action, did, detail, payload in rows:
            con.execute("INSERT INTO review_log (at, reviewer_id, action, dispute_id, mode, detail, payload) "
                        "VALUES ('2026-11-28T10:00:00+00:00', 'reviewer-1', ?, ?, 'single', ?, ?)",
                        (action, did, detail, json.dumps(payload) if payload is not None else None))
        for did, status in ((FUEL, "ACCEPTED"), (LUMPER, "CORRECTED")):
            corr = json.dumps({"rows": {_nid(app, did): {"value": "45"}}}) if status == "CORRECTED" else None
            con.execute("INSERT INTO review_claim VALUES (?, ?, ?, NULL, 'reviewer-1', '2026-11-28T10:00:00+00:00')",
                        (did, status, corr))
    assert all(any(w in r[2] for w in OLD_WORDS) for r in rows[:2])          # the stored text is the old one
    did = rows[0][1]
    t = V.table(app.ctx(), "log")
    shown = [c["t"] for r in t["rows"] for c in r["cells"]]
    assert len(t["rows"]) == len(rows) and _old(shown) == []
    assert _old(_cells(V.export_xlsx(t, run_id="r"))) == []
    v = app.claim(did, False)
    assert len(v["audit"]) == len(rows)
    assert _old(_words({k: v[k] for k in ("audit", "review_label", "reading_state_label", "reading_state_definition",
                                          "changes")})) == []
    assert _old(_words([{k: x[k] for k in ("detail", "action_label", "before", "after")}
                        for x in v["shipment_ledger"]["log"]])) == []
    assert _old(c["t"] for tn in ("claims", "review") for r in V.table(app.ctx(), tn)["rows"] for c in r["cells"]
                if c.get("badge")) == []
    what = {a["what"] for a in v["audit"]}
    assert "Was: changed." in what and "Was: no changes needed." in what
    assert {a["action_label"] for a in v["audit"] if a["action"] == "REOPENED"} == {"Make changes chosen"}
    old_undo = next(a for a in v["audit"] if a["what"].startswith("Was: on hold. Restored to: changed."))
    assert (old_undo["before"], old_undo["after"]) == ("On hold", "Changed")
    # every stored sentence is reworded as a whole: nothing is left half old
    for _, _, detail, _ in rows:
        assert _old([V.reword(detail)]) == []
    assert V.reword("Claim 12: accepted replaced by corrected.") == "Claim 12: no changes needed replaced by changed."
    assert V.reword("Claim 3 is now corrected.") == "Claim 3 is now changed."
    assert V.reword("$40.00: value 40 to 45") == "$40.00: value 40 to 45" and V.reword(None) == ""
    assert con.execute("SELECT detail FROM review_log ORDER BY seq").fetchone()[0] == rows[0][2]   # nothing rewritten


# ------------------------------------------------------------------ no old word anywhere a person reads
# What the scan does not read, and why:
#  - JSON keys (`saved_correction`, `has_saved_correction`, `correction`, `n_spot_corrected`) and status CODES
#    (ACCEPTED, CORRECTED: upper case, never shown) are internal names; only values are scanned.
#  - EXEMPT_KEYS: values that are not the page's words about a decision: the carrier's own text (`segments`, `text`
#    of other claims, `as_written`, `line`, which quotes it), the names and definitions of charges (`charge`,
#    `charge_name`, `charge_hover`, `charges`, `charge_definitions`: "base-rate correction" is a charge), the charge
#    map's relations (`relations`, same reason), the client's answers about our definitions (`confirmation_choices`,
#    `client_status`), the stored correction itself (`saved_correction`, `correction`: data, not words) and the
#    reviewer's own note (`note`).
#  - /api/dictionary is not scanned: it lists the charge taxonomy and the client's accessorial names (charge names).
EXEMPT_KEYS = {"segments", "as_written", "line", "charge", "charge_name", "charge_hover", "charges",
               "charge_definitions", "relations", "confirmation_choices", "client_status", "saved_correction",
               "correction", "note", "others"}


def _read(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in EXEMPT_KEYS:
                yield from _read(v)
    elif isinstance(x, list):
        for v in x:
            yield from _read(v)
    elif isinstance(x, str):
        yield x


def test_no_old_word_in_anything_the_server_gives_the_page_or_an_export(app, srv):
    _mixed(app)
    assert {e["action"] for e in app.store.log()} >= {
        "REVIEW_STARTED", "RATE_RAISED", "OPENED", "ACCEPTED", "CORRECTED", "PUT_ON_HOLD", "DECISION_UNDONE", "MAKE_CHANGES",
        "LEDGER_AMOUNT_CHANGED", "LEDGER_LINE_REMOVED", "LEDGER_LINE_RESTORED", "ORIGINAL_CHANGED", "ORIGINAL_RESET",
        "SUGGESTION_CONFIRMED", "SUGGESTION_DISMISSED", "SUGGESTION_REOPENED"}
    _correct(app, FUEL, "45")                               # so the lists show Changed, No changes needed, On hold
    app.decide(LUMPER, {"action": "accept", "confirm_undo": True})
    app.decide(S1_FIRST, {"action": "hold"})
    paths = ["/api/meta", "/api/table/log", "/api/table/review", "/api/table/claims", "/api/review",
             f"/api/table/ledger?scope={S1}", f"/api/table/shipment_claims?scope={S1}", f"/api/shipment/{S1}"]
    paths += [f"/api/claim/{d}" for d in (S1_FIRST, S1_LATER, FUEL, LUMPER)]
    for path in paths:
        assert _old(_read(json.loads(_get(srv, path)))) == [], path
    for name in ("shipments", "claims", "carriers", "orders", "review", "log"):
        assert _old(_cells(_get(srv, f"/api/export/{name}"))) == [], name
    for name in ("ledger", "shipment_claims"):
        assert _old(_cells(_get(srv, f"/api/export/{name}?scope={S1}"))) == [], name
    # the messages of refused requests are read by a person too
    code, r = _post(srv, f"/api/claim/{FUEL}/decide", {"action": "accept"})
    assert code == 400 and r["error"].startswith("This will undo the 1 change on this claim") and _old([r["error"]]) == []
    code, r = _post(srv, f"/api/claim/{LUMPER}/decide", {"action": "accept"})
    assert code == 400 and _old([r["error"]]) == []
    code, r = _post(srv, f"/api/claim/{LUMPER}/decide", {"action": "correct", "correction": {}})
    assert code == 400 and r["error"] == "nothing was changed; use No changes needed instead"
    # the labels are the new ones, from the one terms file
    meta = json.loads(_get(srv, "/api/meta"))["terms"]
    assert (meta["review_status"]["ACCEPTED"], meta["review_status"]["CORRECTED"]) == ("No changes needed", "Changed")
    assert meta["log_action"]["MAKE_CHANGES"] == meta["log_action"]["REOPENED"] == "Make changes chosen"
    assert meta["log_action"]["CORRECTED"] == "Changes saved" and meta["log_action"]["ACCEPTED"] == "No changes needed"
    assert meta["ledger"]["status_rule"].startswith("On this page the claim is locked until you choose Make changes.")


# ------------------------------------------------------------------ task 40g: the issues of a claim by place
def _first_claim_with_rows(app):
    return next((did, v) for did in app.data.claims for v in [app.claim(did, False)] if v["rows"])


def test_40g_a_joined_amount_and_the_models_doubt_about_the_same_reading_are_one_sentence_in_that_numbers_section(app):
    """Task 40g: the flag "joined from digit groups" and the model's own doubt about the value of the same number are
    said once, in the section of that number, in a reviewer's words; the flags themselves stay (counts and lists)."""
    did, v0 = _first_claim_with_rows(app)
    c, row = app.data.claims[did], v0["rows"][0]
    n0 = len(c.flags)
    tgt = [{"number_id": row["id"], "point": "value", "scope": None}]
    c.flags.append({"type": "TWO_READINGS", "code": "NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM", "reason": "This amount was joined from digit groups separated by spaces. It may be two numbers.",
                    "level": "claim", "targets": tgt, "entries": [], "other": None})
    c.flags.append({"type": "MODEL_UNSURE", "code": "RUN.AGENT.UNCERTAINTY_REPORTED", "reason": "The model was unsure here: synthetic note",
                    "level": "claim", "targets": tgt, "entries": [], "other": None})
    try:
        v = app.claim(did, False)
        sec = [x for x in v["sections"] if x["key"] == row["id"]]
        assert len(sec) == 1 and sec[0]["title"] == row["read_text"]
        texts = [it["text"] for it in sec[0]["items"]]
        joined = [t for t in texts if t.startswith("Could be read as " + row["read_text"])]
        assert len(joined) == 1 and joined[0].endswith("read as " + row["read_text"] + ".")
        assert not any(it["type"] == "MODEL_UNSURE" for it in sec[0]["items"])          # not said a second time
        assert not any(w in " ".join(texts) for w in ("joined from digit groups", "space-merged", "rules cannot tell", "Nothing is voided"))
        assert len(c.flags) == n0 + 2 and len([x for x in v["issues"] if x["code"] in ("NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM", "RUN.AGENT.UNCERTAINTY_REPORTED")]) == 2
        assert next(r for r in v["rows"] if r["id"] == row["id"])["section"] == sec[0]["n"]
    finally:
        del c.flags[n0:]


def test_40g_a_suggestion_and_the_relation_flags_of_its_amount_are_one_item_with_the_default_and_both_buttons_explained(app):
    """Task 40g: where a claim's amount has a suggestion (it may update or repeat an earlier amount), the section of
    that amount says it once: counted by default, Confirm takes out the named earlier amount, Dismiss means it is not."""
    found = 0
    for did in app.data.claims:
        v = app.claim(did, False)
        for x in v["sections"]:
            sug = [it for it in x["items"] if it["suggestion"]]
            if not sug:
                continue
            found += 1
            assert x["key"] != "claim" and len(sug) == len({it["suggestion"]["key"] for it in sug})
            for it in sug:
                amt = it["suggestion"]["amount"].lstrip("-")
                assert "It is counted in the total." in it["text"] and "press Confirm to take out" in it["text"] and amt in it["text"] and "Press Dismiss if it is not" in it["text"]
            # the relation flags of this place that have no suggestion of their own are not repeated beside it
            plain = {t for k, t in V.TERMS["issues"]["plain"].items() if k in V.RELATION_FLAGS}
            assert not any(it["text"] in plain for it in x["items"])
        # the ledger rows carry at most one mark each, and only marks of sections that exist
        marks = [r["mark"] for r in v["shipment_ledger"]["rows"] if r["row"] in ("CLAIM", "LINE") and r.get("did") == did and r.get("mark")]
        assert set(marks) <= {x["n"] for x in v["sections"]} and len(marks) == len(set(marks))
    assert found >= 1
