"""Task 38: fixes of the review page found by the two audits of commit 32bc9b9 (U-01, U-02, U-03, U-04, U-05, U-09,
U-10, A13). Synthetic run database only (tests/ui_synth.py, made-up values); each test names the audit id it guards.
Browser checks of the same fixes: tests/test_t38_ui_browser.py."""

from __future__ import annotations

import io
import json
import re
import threading
import urllib.error
import urllib.request
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from freight_lineitems import review_views as V
from freight_lineitems.review_app import App, ReviewServer
from freight_lineitems.review_data import TERMS, validate_correction

import ui_synth

FUEL, LUMPER, STORAGE, FUEL2 = "syn#r006", "syn#r007", "syn#r008", "syn#r009"   # clean one-claim shipments
S1_FIRST, S1_LATER = "syn#r001", "syn#r002"                                       # one shipment, two claims


@pytest.fixture(scope="module")
def run_db(tmp_path_factory):
    return ui_synth.build(tmp_path_factory.mktemp("t38") / "run.sqlite")


@pytest.fixture
def app(run_db, tmp_path):
    a = App(run_db, tmp_path / "review.sqlite", "tester")
    yield a
    a.store.close()


def _nid(app, did):
    return app.claim(did, False)["rows"][0]["id"]


def _correct(app, did, value, mode="single"):
    return app.decide(did, {"action": "correct", "mode": mode, "correction": {"rows": {_nid(app, did): {"value": value}}}})


def _total(app, gid):
    t = V.table(app.ctx(), "shipments", filters={"shipment": gid})
    i = [c["key"] for c in t["cols"]].index("total")
    return t["rows"][0]["cells"][i]["t"]


# ------------------------------------------------------------------ U-01: the value a reviewer types
@pytest.mark.parametrize("typed,saved", [("1234.5", "1234.5"), ("1,234.50", "1234.50"), ("0", "0"), (" 7 ", "7"),
                                         ("999,999,999.99", "999999999.99"), ("12.05", "12.05"), (12.5, "12.5"),
                                         (40, None)])           # 40 is the parser's value: no change
def test_u01_plain_and_thousands_notation_are_accepted(app, typed, saved):
    """guards U-01: plain notation and a comma every three digits, at most two decimals."""
    clean, errors = validate_correction(app.data, FUEL, {"rows": {_nid(app, FUEL): {"value": typed}}})
    assert errors == []
    assert (clean["rows"][_nid(app, FUEL)]["value"] if saved is not None else clean) == (saved if saved is not None else {})


@pytest.mark.parametrize("typed,word", [
    ("12,50", "not a valid amount"), ("12,5", "not a valid amount"), ("1,23,456", "not a valid amount"),
    (",123", "not a valid amount"), ("12.345", "not a valid amount"), ("0.004", "not a valid amount"),
    ("1e-9", "not a valid amount"), ("1e30", "not a valid amount"), ("1e999", "not a valid amount"),
    ("1E+2", "not a valid amount"), (1e30, "not a valid amount"), ("1" + "0" * 25, "below 1,000,000,000"),
    ("1000000000", "below 1,000,000,000"), ("1,000,000,000.00", "below 1,000,000,000"), ("1.", "not a valid amount"),
    (".5", "not a valid amount"), ("$12.50", "not a valid amount"), ("NaN", "not a valid amount"),
    ("Infinity", "not a valid amount"), ("abc", "not a valid amount"), ("1 234", "not a valid amount"),
    ("-3", "0 or more"), ("-1,234.50", "0 or more"), (True, "not a number"), ([1], "not a number")])
def test_u01_exponents_decimal_commas_long_decimals_and_huge_values_are_refused(app, typed, word):
    """guards U-01: '12,50' was saved as 1250, '12.345' and '1e30' were accepted."""
    clean, errors = validate_correction(app.data, FUEL, {"rows": {_nid(app, FUEL): {"value": typed}}})
    assert errors and word in " ".join(errors), (typed, errors)
    _, errors = validate_correction(app.data, FUEL, {"added": [{"value": typed}]})
    assert errors and word in " ".join(errors), (typed, errors)


def test_u01_a_refused_value_is_a_400_with_a_message_and_nothing_is_saved(app):
    """guards U-01 over HTTP: the page shows the message; the review file is unchanged."""
    srv = _serve(app)
    try:
        code, body = _post(srv, f"/api/claim/{FUEL.replace('#', '%23')}/decide",
                           {"action": "correct", "mode": "single", "correction": {"rows": {_nid(app, FUEL): {"value": "12,50"}}}})
        assert code == 400 and "not a valid amount" in body["error"] and "1,234.50" in body["error"]
        assert app.store.log() == [] and app.store.states() == {}
        code, body = _post(srv, f"/api/claim/{FUEL.replace('#', '%23')}/decide",
                           {"action": "correct", "mode": "single", "correction": {"rows": {_nid(app, FUEL): {"value": "1,234.50"}}}})
        assert code == 200
        assert app.store.claim_state(FUEL)["correction"]["rows"][_nid(app, FUEL)]["value"] == "1234.50"
        assert _total(app, "SYNTM.00100010") == "1,334.50"
        assert "value 40 to 1234.50" in app.store.log()[-1]["detail"]
    finally:
        _stop(srv)


# ------------------------------------------------------------------ U-02: undoing a hold restores the state before it
def test_u02_undo_hold_restores_corrected_with_its_correction(app):
    """guards U-02: the saved correction was dropped with the hold, and the log said only 'Was: on hold.'"""
    _correct(app, FUEL, "50")
    corr = app.store.claim_state(FUEL)["correction"]
    assert _total(app, "SYNTM.00100010") == "150.00"
    app.decide(FUEL, {"action": "hold", "mode": "single"})
    app.decide(FUEL, {"action": "undo", "mode": "single"})
    st = app.store.claim_state(FUEL)
    assert st["status"] == "CORRECTED" and st["correction"] == corr
    assert _total(app, "SYNTM.00100010") == "150.00"
    last = app.store.log()[-1]
    assert last["action"] == "DECISION_UNDONE"
    assert last["detail"] == "Was: on hold. Restored to: changed. The saved changes count as before."
    assert json.loads(last["payload"]) == {"was": "ON_HOLD", "restored": "CORRECTED", "now": "CORRECTED"}


def test_u02_undo_hold_restores_accepted_and_no_decision(app):
    """guards U-02: Accepted comes back as Accepted; a hold of an undecided claim goes back to no decision."""
    app.decide(LUMPER, {"action": "accept", "mode": "single"})
    app.decide(LUMPER, {"action": "hold", "mode": "single"})
    app.decide(LUMPER, {"action": "undo", "mode": "single"})
    assert app.store.claim_state(LUMPER)["status"] == "ACCEPTED"
    assert app.store.log()[-1]["detail"] == "Was: on hold. Restored to: no changes needed."
    app.open(STORAGE, "single")
    app.decide(STORAGE, {"action": "hold", "mode": "single"})
    app.decide(STORAGE, {"action": "undo", "mode": "single"})
    assert app.store.claim_state(STORAGE)["status"] is None
    assert app.store.log()[-1]["detail"] == "Was: on hold. Restored to: no decision."
    # undoing Accepted or Corrected still removes the decision (unchanged)
    app.decide(LUMPER, {"action": "undo", "mode": "single"})
    assert app.store.claim_state(LUMPER)["status"] is None
    assert app.store.log()[-1]["detail"] == "Was: no changes needed."


def test_u02_a_hold_logged_before_task_38_falls_back_on_the_kept_correction(app):
    """guards U-02 for review files written before the fix: their PUT_ON_HOLD entries have no `was`."""
    _correct(app, FUEL, "50")
    st = app.store.claim_state(FUEL)
    with app.store.con:                                  # what hold() wrote before task 38
        app.store._set(FUEL, "ON_HOLD", st["correction"], None)
        app.store._log("PUT_ON_HOLD", FUEL, "single", "", {"note": None})
    app.decide(FUEL, {"action": "undo", "mode": "single"})
    assert app.store.claim_state(FUEL)["status"] == "CORRECTED"


# ------------------------------------------------------------------ U-03: on hold, the saved correction is shown
def test_u03_a_claim_on_hold_shows_its_saved_correction_like_corrected(app):
    """guards U-03: on hold, the totals went back to the parser's (285.00 -> 185.00 in the audit), the reading said
    'Proposed by the parser' and the 'Changed by reviewer' marks were gone."""
    _correct(app, FUEL, "50")
    before = app.claim(FUEL, False)
    list_before = _total(app, "SYNTM.00100010")
    assert before["totals"][2]["v"] == "150.00" and before["reading_state"] == "CORRECTED"
    app.decide(FUEL, {"action": "hold", "mode": "single"})
    v = app.claim(FUEL, False)
    assert v["review"] == "ON_HOLD" and v["has_saved_correction"]
    assert [t["v"] for t in v["totals"]] == [t["v"] for t in before["totals"]]
    assert v["reading_state"] == "CORRECTED" and v["reading_state_label"] == "Changed by reviewer"
    assert v["rows"][0]["was"] == before["rows"][0]["was"] and v["rows"][0]["was"].startswith("Parser read: 40.00")
    assert v["rows"][0]["changed"]["value"]
    assert [(e["state"], e["changed_mark"]) for e in v["block"]["entries"]] == \
        [(e["state"], e["changed_mark"]) for e in before["block"]["entries"]]
    assert ("CHANGED", "Changed by reviewer") in [(e["state"], e["changed_mark"]) for e in v["block"]["entries"]]
    # every list agrees with the claim page
    assert _total(app, "SYNTM.00100010") == list_before == "150.00"
    assert V.shipment_page(app.ctx(), "SYNTM.00100010")["total"] == "150.00"


def test_u03_a_claim_on_hold_without_a_correction_stays_a_proposal(app):
    """guards U-03 (the other side): a hold of an undecided claim does not make its reading a reviewer's decision."""
    app.decide(LUMPER, {"action": "hold", "mode": "single"})
    v = app.claim(LUMPER, False)
    assert v["reading_state"] == "PROPOSED" and not v["has_saved_correction"] and v["totals"][2]["v"] == "163.00"


# ------------------------------------------------------------------ U-04: claims on hold keep the review open
def test_u04_review_summary_counts_the_claims_on_hold_and_points_at_them(app):
    """guards U-04: with nothing left to review but claims on hold, the summary gives their number and the first."""
    app.start(0)
    queue = [q["dispute_id"] for q in app.store.queue()]
    assert len(queue) >= 2
    for d in queue[:-1]:
        app.decide(d, {"action": "accept", "mode": "batch"})
    r = app.decide(queue[-1], {"action": "hold", "mode": "batch"})
    assert r["next"] is None
    s = V.review_summary(app.ctx())
    assert s["n_todo"] == 0 and s["next"] is None
    assert s["n_on_hold"] == 1 and s["on_hold_next"] == queue[-1]
    app.decide(queue[-1], {"action": "accept", "mode": "batch"})
    s = V.review_summary(app.ctx())
    assert s["n_on_hold"] == 0 and s["on_hold_next"] is None


# ------------------------------------------------------------------ U-05: one count of reviewed claims
def test_u05_claims_reviewed_is_the_same_on_every_page(app):
    """guards U-05: one claim on hold of two made the Shipments list and shipment page say '1 of 2' and the claim
    page '0 of 2'. On hold counts as reviewed everywhere (task 29)."""
    gid = "SYNTM.00100001"
    app.decide(S1_FIRST, {"action": "hold", "mode": "single"})

    def everywhere():
        t = V.table(app.ctx(), "shipments", filters={"shipment": gid})
        cell = t["rows"][0]["cells"][[c["key"] for c in t["cols"]].index("reviewed")]["t"]
        page = V.shipment_page(app.ctx(), gid)
        subs = [app.claim(d, False)["totals"][2]["sub"] for d in (S1_FIRST, S1_LATER)]
        return cell, page["n_reviewed"], subs
    cell, n, subs = everywhere()
    assert cell == "1 of 2" and n == 1
    assert all(s.endswith(" · 1 of 2 claims reviewed (1 on hold)") for s in subs), subs
    app.decide(S1_LATER, {"action": "accept", "mode": "single"})
    cell, n, subs = everywhere()
    assert cell == "2 of 2" and n == 2
    assert all(s.endswith(" · 2 of 2 claims reviewed (1 on hold)") for s in subs), subs   # still a proposal: on hold
    assert app.ctx().reviewed(gid) == {"n": 2, "on_hold": 1, "m": 2}


# ------------------------------------------------------------------ U-09: the totals are proposals
BANNED = re.compile(r"\b(approv\w*|den(y|ied|ial)|reject\w*|should be paid|pay this|recommend\w*)\b", re.I)


def test_u09_the_totals_note_says_proposed_and_not_payment_decisions():
    """guards U-09: the sentence shown next to the totals (browser check: test_t38_ui_browser.py)."""
    note = TERMS["proposal"]["totals_note"]
    assert "proposed by the parser" in note and "not payment decisions" in note
    assert note.count(".") == 1 and not BANNED.search(note)


# ------------------------------------------------------------------ U-10: malformed bodies are a 400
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


MALFORMED = [
    ("decide", {"action": "correct", "correction": {"rows": {"#1": {"reason": ["added"]}}}}),
    ("decide", {"action": "correct", "correction": {"voids": {"add": [{"a": 1}]}}}),
    ("preview", {"correction": {"voids": {"add": [{"a": 1}]}}}),
    ("preview", {"correction": {"rows": {"#1": {"reason": ["added"]}}}}),
    ("decide", {"action": "correct", "correction": {"rows": {"#1": {"kind": ["X"]}}}}),
    ("decide", {"action": "correct", "correction": {"rows": {"#1": {"charge": {"a": 1}}}}}),
    ("decide", {"action": "correct", "correction": {"voids": {"remove": [{"a": 1}]}}}),
    ("decide", {"action": "correct", "correction": {"added": [{"value": "1", "kind": [1]}]}}),
    ("decide", {"action": ["accept"]}),
    ("decide", {"action": "accept", "mode": {"x": 1}}),
    ("decide", {"action": "accept", "note": ["x"]}),
    ("open", {"mode": ["batch"]}),
]


@pytest.mark.parametrize("op,body", MALFORMED)
def test_u10_malformed_bodies_get_a_400_with_a_message(app, op, body):
    """guards U-10: these bodies raised an uncaught TypeError: the connection dropped with no HTTP answer."""
    srv = _serve(app)
    try:
        code, out = _post(srv, f"/api/claim/{S1_LATER.replace('#', '%23')}/{op}", body)
        assert code == 400 and out["error"], (code, out)
        assert app.store.log() == [] and app.store.states() == {}           # nothing written
        r = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/meta", timeout=10)
        assert r.status == 200                                             # the server still answers
    finally:
        _stop(srv)


def test_u10_the_two_audit_bodies_say_malformed(app):
    """guards U-10: the two bodies of the audit, with the message the page shows."""
    srv = _serve(app)
    try:
        for body in MALFORMED[:2]:
            code, out = _post(srv, f"/api/claim/{S1_LATER.replace('#', '%23')}/decide", body[1])
            assert code == 400 and out["error"].startswith("malformed request"), out
    finally:
        _stop(srv)


# ------------------------------------------------------------------ A13: Excel column widths
def _export(app, name, **kw):
    t = V.table(app.ctx(), name, **kw)
    return t, load_workbook(io.BytesIO(V.export_xlsx(t, run_id=app.data.run_id, now="2026-11-28 10:00")))


@pytest.mark.parametrize("name", ["shipments", "claims", "carriers", "orders", "review", "log"])
def test_a13_data_sheet_columns_fit_ids_amounts_and_text(app, name):
    """guards A13: the data sheets kept Excel's narrow default width; ids, heads and amounts were cut off."""
    app.start(100)
    _correct(app, FUEL, "1,234.50", "batch")
    app.decide(LUMPER, {"action": "hold", "mode": "batch"})
    t, wb = _export(app, name)
    ws = wb.active
    cols, rows = t["_raw"]
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == ws.dimensions
    for j, c in enumerate(cols, start=1):
        letter = ws.cell(row=1, column=j).column_letter
        width = ws.column_dimensions[letter].width
        texts = [c["text"](r) for r in rows]
        longest = max(map(len, texts), default=0)
        assert ws.cell(row=1, column=j).alignment.wrap_text, c["label"]           # the head wraps at spaces
        assert width >= max(len(w) for w in c["label"].split()), (c["label"], width)
        if c["kind"] == "text":
            assert width <= 62, (c["label"], width)
            if longest > 60:
                assert all(ws.cell(row=i, column=j).alignment.wrap_text for i in range(2, len(rows) + 2))
        else:
            assert width >= min(longest, 45), (c["label"], width, longest)         # ids and amounts in full
        if c["num"] and c["key"] in ("original", "change", "total", "counted"):
            for i, r in enumerate(rows, start=2):
                cell = ws.cell(row=i, column=j)
                assert isinstance(cell.value, (int, float)) and cell.number_format == "#,##0.00", (c["label"], cell.value)
