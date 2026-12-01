"""Task 29: the rebuilt review page. Synthetic run database only (no real rows): server totals with and without
corrections, every kind of correction, undo and discard, the parser's reading untouched, the queue, the log, the
separate review file, the Excel export and the page's local-only rules."""

import hashlib
import io
import json
import re
import sqlite3
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from freight_lineitems import db, review_views as V
from freight_lineitems.checks import diag
from freight_lineitems.config import FLAG_TYPES, RULES, TAXONOMY
from freight_lineitems.disposition import flags_from
from freight_lineitems.pipeline import assemble, finish_batch, prepare
from freight_lineitems.review_app import App, ReviewServer
from freight_lineitems.review_data import TERMS, validate_correction
from freight_lineitems.history_sources import NO_HISTORY

from helpers import L, N, S, record

RUN = "run-t29"
SECRET = "RAW ONLY MARKER"


def _ids(out, value):
    return next(n["id"] for n in out["facts"]["number_table"]["numbers"] if Decimal(str(n["value"])) == Decimal(value))


def _result(rec, items, diags=()):
    """A stored result whose final reading is `items`: (value, kind, status, codes, label, credit)."""
    out = assemble(prepare(rec), None)
    out["facts"]["text_redacted"] = out["facts"]["text_redacted"].replace(SECRET, "<REDACTED>")
    fl = flags_from(list(diags))
    out["judgment"] = {"flags": fl, "recommendation": "HUMAN_REVIEW" if fl else "PASSED_CHECKS",
                       "decisive_flags": [], "diagnostics": [], "return_draft": None}
    if items is None:                                      # no reading (e.g. empty text)
        out["process"] = {"attempts": [], "final": None, "transcript": {"calls": [], "first_user_message": "u"}}
        return out
    nums, lis = [], []
    for value, kind, status, codes, label, credit in items:
        nid = _ids(out, value)
        nums.append(N(nid, kind=kind, status=status, codes=codes, ev=label, credit=credit))
        if kind in ("CHARGE_AMOUNT", "UNSPECIFIED_AMOUNT", "TAX_AMOUNT") and status in ("CLAIMED", "UNPAID"):
            lis.append(L(nid, codes=codes, label=label))
    reading = S(nums, lis)
    out["facts"]["parse_status"] = "PASSED_CHECKS"
    out["facts"]["reading"] = reading
    out["process"] = {"attempts": [{"attempt_no": 1, "raw_submission": reading, "repair_errors": [], "checks_passed": True,
                                    "response_type": "FIRST", "claim": {"signed_sum": "0"}}],
                      "final": {"attempt_no": 1}, "transcript": {"calls": [], "first_user_message": "u"}}
    return out


DET = "DETENTION_STORAGE.DRIVER_DETENTION"
C = "CLAIMED"


@pytest.fixture
def run_db(tmp_path):
    """S1: two detention claims, the later replaces the earlier (same charge). S2: liftgate and a quantity.
    S3: empty text. S4: an amount with no charge name. S5-S9: clean claims for the spot check."""
    recs, res = [], []

    def add(text, sid, items, rid, day=1, diags=(), carrier="C1", pk=None):
        r = record(text, "0", rid=rid, shipment=sid, invoice="I" + sid, pk=pk or ("P" + rid[-2:]))
        r = replace(r, carrier=carrier, row_number=len(recs) + 1, event_date=datetime(2022, 3, day, 10, 0))
        recs.append(r)
        res.append(_result(r, items, diags))

    add("DETENTION $80.00", "S1", [("80.00", "CHARGE_AMOUNT", C, [DET], "DETENTION", False)], "syn#r01", 1)
    add("REVISED DETENTION $120.00", "S1", [("120.00", "CHARGE_AMOUNT", C, [DET], "DETENTION", False)], "syn#r02", 2)
    add("LIFTGATE $15.00 FOR 2 DAYS", "S2", [("15.00", "CHARGE_AMOUNT", C, ["ACCESSORIAL.LIFTGATE"], "LIFTGATE", False),
                                             ("2", "QUANTITY", "NONE", [], "", False)], "syn#r03", 3, carrier="C2")
    add("", "S3", None, "syn#r04", 4, [diag("REC.TEXT.EMPTY", "text", {}, "1")])
    add("BALANCE $33.00", "S4", [("33.00", "UNSPECIFIED_AMOUNT", C, [], "", False)], "syn#r05", 5,
        [diag("ITEM.AMOUNT.UNNAMED", "line_items/0", {}, "4")])
    for k, (txt, val, code) in enumerate([("FUEL SURCHARGE $40.00", "40.00", "FUEL.SURCHARGE"),
                                          (f"LUMPER $63.00 {SECRET}", "63.00", "ACCESSORIAL.LUMPER"),
                                          ("REDELIVERY $95.00", "95.00", "ACCESSORIAL.REDELIVERY"),
                                          ("STORAGE $135.00", "135.00", "DETENTION_STORAGE.TERMINAL_STORAGE"),
                                          ("TONU $150.00", "150.00", "ACCESSORIAL.TRUCK_ORDERED_NOT_USED")]):
        add(txt, f"S{5 + k}", [(val, "CHARGE_AMOUNT", C, [code], txt.split(" $")[0], False)], f"syn#r{6 + k:02d}", 6 + k)
    results, ships = finish_batch(recs, res, prior_history=NO_HISTORY)
    path = tmp_path / "run.sqlite"
    con = db.connect(path)
    db.write_run(con, RUN, "synthetic", recs, results, {"model": "m"}, RULES)
    db.write_shipments(con, RUN, ships)
    con.close()
    return path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tables_dump(path):
    """Every pipeline table's rows, as text, for comparing before and after."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = {t: con.execute(f'SELECT * FROM "{t}" ORDER BY rowid').fetchall()
           for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    return out


@pytest.fixture
def app(run_db, tmp_path):
    a = App(run_db, tmp_path / "run.review.sqlite", "tester")
    yield a
    a.store.close()


def _ship(app, gid):
    return V.table(app.ctx(), "shipments", filters={"shipment": gid})["rows"][0]


def _total(app, gid):
    t = V.table(app.ctx(), "shipments")
    i = [c["key"] for c in t["cols"]].index("total")
    return next(r["cells"][i]["t"] for r in t["rows"] if r["id"] == gid)


def _row(app, did, as_written):
    return next(r for r in app.claim(did, False)["rows"] if r["as_written"] == as_written)


def _stored_total(app, gid):
    return V.money(Decimal(app.data.shipments[gid].stored["new_total"]))


# ------------------------------------------------------------------ totals without corrections
def test_rebuilt_inputs_reproduce_every_stored_shipment(app):
    assert app.data.rollup_inputs_match() == {"compared": 9, "different": 0, "keys": []}


def test_without_corrections_every_total_is_the_stored_one(app):
    for gid in app.data.shipments:
        assert _total(app, gid) == _stored_total(app, gid)
    assert _stored_total(app, "S1") == "220.00"         # 100 + 120: the earlier detention is replaced


def test_parse_status_flag_types_and_targets(app):
    d = app.data.claims
    assert d["syn#r04"].status == "none" and d["syn#r04"].no_reading == "empty"
    assert d["syn#r05"].types == ["MISSING"]
    # task 30: the same-charge flag is about two claims, so it is shown on the later claim (review_claim)
    assert d["syn#r01"].types == [] and d["syn#r02"].types == ["TWO_READINGS"]
    assert d["syn#r06"].status == "ok"
    v = app.claim("syn#r05", False)
    assert v["rows"][0]["flag_points"] == ["charge"] and v["rows"][0]["notes"][0]["label"] == "Missing"
    assert app.claim("syn#r04", False)["top_notes"][0]["label"] == "No reading"
    r1 = _row(app, "syn#r01", "$80.00")
    # task 30: the earlier line stays processed in its own claim (the later claim voids it): Processed, and its
    # PROCESS entry posts 80.00 (the VOID sits in claim 2's block)
    assert (r1["handling_label"], r1["reason_label"], r1["into_total"]) == ("Processed", "Added to the total", "80.00")
    q = _row(app, "syn#r03", "2")
    assert (q["kind_label"], q["handling_label"], q["reason_label"]) == ("Quantity", "Context", "Not an amount asked for")


def test_claims_filter_by_type_matches_the_chips(app):
    t = V.table(app.ctx(), "claims")
    chips = {c["key"]: c["count"] for c in t["chips"]}
    for key, n in chips.items():
        assert V.table(app.ctx(), "claims", ftype=key)["shown"] == n
    assert chips["NO_READING"] == 1 and chips["MISSING"] == 1


def test_ledger_and_totals_block(app):
    v = app.claim("syn#r02", False)
    assert [t["v"] for t in v["totals"]] == ["120.00", "+120.00", "220.00"]
    assert v["totals"][1]["sub"] == "Voided from earlier claims -80.00 · Net change +40.00"
    assert v["totals"][2]["k"] == "3 · Shipment total (proposed)"     # task 31: no claim has a decision yet
    assert v["totals"][2]["sub"] == "Balance after this claim: 220.00 · 0 of 2 claims reviewed"
    assert [(x["action"], x["amount"], x["bal"], x["state"]) for x in v["ledger"]] == [
        ("", "", "100.00", None), ("Process (proposed)", "+80.00", "180.00", "PROPOSED"),
        ("Void (proposed)", "-80.00", "100.00", "PROPOSED"), ("Process (proposed)", "+120.00", "220.00", "PROPOSED")]
    assert [x["mine"] for x in v["ledger"]] == [False, False, True, True]
    b = v["block"]["entries"]
    assert [(e["action"], e["amount"], e["trigger"]) for e in b] == [("VOID", "-80.00", "same_charge"),
                                                                    ("PROCESS", "+120.00", None)]
    assert b[0]["target"] == {"did": "syn#r01", "label": "Claim 1 · $80.00"} and b[0]["charge"] == "DRIVER DETENTION (generic)"
    assert b[0]["notes"][0]["label"] == "Two possible readings" and v["top_notes"] == []
    first = app.claim("syn#r01", False)
    assert first["block"]["voided_later"] == [{"text": "Void proposed by claim 2", "did": "syn#r02", "line": "$80.00",
                                               "amount": "+80.00"}]
    assert first["n_flags"] == 0 and first["totals"][1]["v"] == "+80.00"
    assert first["totals"][2]["sub"] == "Balance after this claim: 180.00 · 0 of 2 claims reviewed"


# ------------------------------------------------------------------ corrections
def _correct(app, did, corr, note=None):
    app.decide(did, {"action": "correct", "correction": corr, "note": note, "mode": "single"})


def _last_log(app):
    return app.store.log()[-1]


def test_correct_value(app):
    nid = _row(app, "syn#r06", "$40.00")["id"]
    _correct(app, "syn#r06", {"rows": {nid: {"value": "45.00"}}}, "typo")
    assert _total(app, "S5") == "145.00"
    v = app.claim("syn#r06", False)
    assert v["ledger"][-1]["bal"] == "145.00" and v["review"] == "CORRECTED"
    assert v["rows"][0]["changed"]["value"] and v["rows"][0]["was"].startswith("Parser read: 40.00")
    e = _last_log(app)
    assert e["action"] == "CORRECTED" and "$40.00: value 40 to 45" in e["detail"] and "Note: typo" in e["detail"]


def test_correct_what_it_is(app):
    nid = _row(app, "syn#r03", "2")["id"]
    _correct(app, "syn#r03", {"rows": {nid: {"kind": "CHARGE_AMOUNT", "reason": "added"}}})
    assert _total(app, "S2") == "117.00"                # 100 + 15 + 2
    assert 'what it is "Quantity" to "Charge amount"' in _last_log(app)["detail"]


def test_correct_charge_is_recomputed_by_the_rollup(app):
    """A different charge on the later detention: the same-charge rule no longer applies, both lines count."""
    nid = _row(app, "syn#r02", "$120.00")["id"]
    _correct(app, "syn#r02", {"rows": {nid: {"charge": "ACCESSORIAL.LIFTGATE"}}})
    assert _total(app, "S1") == "300.00"                # 100 + 80 + 120
    r1 = _row(app, "syn#r01", "$80.00")
    assert (r1["handling"], r1["reason"], r1["forced"]) == ("PROCESSED", "added", None)
    assert 'charge "DETENTION_STORAGE.DRIVER_DETENTION" to "ACCESSORIAL.LIFTGATE"' in _last_log(app)["detail"]


def test_correct_handling_and_reason(app):
    # (task 30: a line a later claim replaced is Processed in its own claim already; counting it again is done by
    # removing the void in the later claim, tested with the processing block)
    nid = _row(app, "syn#r07", "$63.00")["id"]
    _correct(app, "syn#r07", {"rows": {nid: {"reason": "credit"}}})
    assert _total(app, "S6") == "37.00"                 # 100 - 63
    nid = _row(app, "syn#r08", "$95.00")["id"]
    _correct(app, "syn#r08", {"rows": {nid: {"reason": "restated"}}})
    r = _row(app, "syn#r08", "$95.00")
    assert _total(app, "S7") == "100.00" and r["reason_label"] == "Same charge already processed" and r["handling"] == "CONTEXT"
    assert 'handling "Processed: Added to the total" to "Context: Same charge already processed"' in _last_log(app)["detail"]


def test_add_a_line(app):
    _correct(app, "syn#r09", {"added": [{"value": "10", "kind": "CHARGE_AMOUNT", "charge": "FUEL.SURCHARGE",
                                         "reason": "added"}]})
    assert _total(app, "S8") == "245.00"                # 100 + 135 + 10
    v = app.claim("syn#r09", False)
    assert v["rows"][-1]["added"] and v["rows"][-1]["as_written"] == "(added by you)"
    assert [x["bal"] for x in v["ledger"]][-1] == "245.00"
    assert "added line: 10, Charge amount, FUEL.SURCHARGE, Processed: Added to the total" in _last_log(app)["detail"]


def _earlier_untouched(app, run_db, did, before_state, before_log_n):
    """The earlier claim's parser reading, review state and log entries are as they were (byte for byte)."""
    assert app.store.states().get(did) == before_state
    assert [e for e in app.store.log() if e["dispute_id"] == did][:before_log_n] == \
        [e for e in app.store.log() if e["dispute_id"] == did] and \
        len([e for e in app.store.log() if e["dispute_id"] == did]) == before_log_n


def test_remove_a_void_both_amounts_count(app, run_db):
    before = _tables_dump(run_db)
    st1, n1 = app.store.states().get("syn#r01"), len([e for e in app.store.log() if e["dispute_id"] == "syn#r01"])
    p = app.preview("syn#r02", {"voids": {"remove": ["syn#r01:#1"]}})
    assert p["errors"] == [] and p["view"]["totals"][2]["v"] == "300.00"
    _correct(app, "syn#r02", {"voids": {"remove": ["syn#r01:#1"]}})
    assert _total(app, "S1") == "300.00"
    v = app.claim("syn#r02", False)
    assert [e["action"] for e in v["block"]["entries"]] == ["PROCESS"] and v["block"]["removed"][0]["line_id"] == "syn#r01:#1"
    assert [x["action"] for x in v["ledger"]] == ["", "Process (proposed)", "Processed"] and v["ledger"][-1]["bal"] == "300.00"
    assert "removed the void of claim 1 $80.00" in _last_log(app)["detail"] and _last_log(app)["dispute_id"] == "syn#r02"
    assert app.claim("syn#r01", False)["block"]["voided_later"] == []
    _earlier_untouched(app, run_db, "syn#r01", st1, n1)
    assert _tables_dump(run_db) == before and app.data.rollup_inputs_match()["different"] == 0


def test_add_a_void_of_an_earlier_active_amount(app, run_db):
    # S1 claim 2 replaces claim 1 already; void claim 2's amount from nowhere is refused, then a valid add on a
    # shipment where claim 1 is still active: undo the roll-up void, then add it back as the reviewer's own
    with pytest.raises(ValueError, match="not an active amount"):
        _correct(app, "syn#r02", {"voids": {"add": ["syn#r01:#1"]}})   # already voided by the roll-up
    with pytest.raises(ValueError, match="not a void of this claim"):
        _correct(app, "syn#r01", {"voids": {"remove": ["syn#r02:#1"]}})
    st1, n1 = app.store.states().get("syn#r01"), len([e for e in app.store.log() if e["dispute_id"] == "syn#r01"])
    _correct(app, "syn#r02", {"voids": {"remove": ["syn#r01:#1"], "add": ["syn#r01:#1"]}})
    v = app.claim("syn#r02", False)
    assert [(e["action"], e["trigger"]) for e in v["block"]["entries"]] == [("VOID", "reviewer"), ("PROCESS", None)]
    assert v["block"]["entries"][0]["trigger_label"] == "Voided by the reviewer" and _total(app, "S1") == "220.00"
    assert "added a void of claim 1 $80.00" in _last_log(app)["detail"]
    _earlier_untouched(app, run_db, "syn#r01", st1, n1)


def test_proposed_then_accepted_then_corrected(app, run_db):
    """Task 31 section 3: the pipeline proposes; the page shows the reviewer's decision on top. Totals do not move."""
    before = _tables_dump(run_db)
    v = app.claim("syn#r02", False)
    assert (v["reading_state_label"], v["handling_head"], v["block"]["title"]) == (
        "Proposed by the parser", "Handling (proposed)", "Proposed processing from this claim")
    assert [(e["action_label"], e["state"]) for e in v["block"]["entries"]] == [("Void (proposed)", "PROPOSED"),
                                                                               ("Process (proposed)", "PROPOSED")]
    assert [x["state_label"] for x in v["ledger"]] == ["", "Proposed", "Proposed", "Proposed"]
    assert v["totals"][2]["k"] == "3 · Shipment total (proposed)" and v["totals"][2]["v"] == "220.00"
    assert app.claim("syn#r01", False)["block"]["voided_later"][0]["text"] == "Void proposed by claim 2"
    # accepted: the later claim's entries are accepted, the earlier claim's entry is still a proposal
    app.decide("syn#r02", {"action": "accept", "mode": "single"})
    v = app.claim("syn#r02", False)
    assert (v["reading_state_label"], v["handling_head"], v["block"]["title"]) == (
        "No changes needed (reviewer)", "Handling", "Processing from this claim")
    assert [(e["action_label"], e["state"], e["changed_mark"]) for e in v["block"]["entries"]] == [
        ("Voided", "ACCEPTED", ""), ("Processed", "ACCEPTED", "")]
    assert [(x["action"], x["state"]) for x in v["ledger"]] == [("", None), ("Process (proposed)", "PROPOSED"),
                                                                ("Voided", "ACCEPTED"), ("Processed", "ACCEPTED")]
    assert v["totals"][2]["k"] == "3 · Shipment total (proposed)"
    assert v["totals"][2]["sub"].endswith(" · 1 of 2 claims reviewed") and v["totals"][2]["v"] == "220.00"
    assert app.claim("syn#r01", False)["block"]["voided_later"][0]["text"] == "Voided by claim 2"
    app.decide("syn#r01", {"action": "accept", "mode": "single"})
    v = app.claim("syn#r02", False)
    assert v["totals"][2]["k"] == "3 · Shipment total" and "reviewed" not in v["totals"][2]["sub"]
    assert [x["state"] for x in v["ledger"]] == [None, "ACCEPTED", "ACCEPTED", "ACCEPTED"]
    # corrected: the reviewer's own void replaces the rule's; that entry is changed, the rest accepted
    _correct(app, "syn#r02", {"voids": {"remove": ["syn#r01:#1"], "add": ["syn#r01:#1"]}})
    v = app.claim("syn#r02", False)
    assert v["reading_state_label"] == "Changed by reviewer" and v["block"]["title"] == "Processing from this claim"
    assert [(e["action_label"], e["state"], e["changed_mark"]) for e in v["block"]["entries"]] == [
        ("Voided", "CHANGED", "Changed by reviewer"), ("Processed", "ACCEPTED", "")]
    assert v["totals"][2]["v"] == "220.00"
    assert _tables_dump(run_db) == before                       # the run's stored proposal is unchanged


def test_list_and_export_total_columns_say_proposed(app):
    for name in ("shipments", "claims", "review", "carriers"):
        t = V.table(app.ctx(), name)
        heads = [c["label"] for c in t["_raw"][0] if c["num"] and c["key"] in ("change", "total", "counted")]
        assert heads and all(h.endswith("(proposed)") for h in heads), (name, heads)


def test_context_restated_drops_the_process_and_the_void_it_triggered(app, run_db):
    st1, n1 = app.store.states().get("syn#r01"), len([e for e in app.store.log() if e["dispute_id"] == "syn#r01"])
    nid = _row(app, "syn#r02", "$120.00")["id"]
    _correct(app, "syn#r02", {"rows": {nid: {"reason": "restated"}}})
    v = app.claim("syn#r02", False)
    assert v["block"]["entries"] == [] and _total(app, "S1") == "180.00"           # 100 + 80: the earlier one counts
    assert [x["action"] for x in v["ledger"]] == ["", "Process (proposed)"]
    r = _row(app, "syn#r02", "$120.00")
    assert (r["handling_label"], r["reason_label"]) == ("Context", "Same charge already processed")
    assert app.claim("syn#r01", False)["block"]["voided_later"] == []
    _earlier_untouched(app, run_db, "syn#r01", st1, n1)


def test_enter_a_reading_by_hand_for_a_claim_without_one(app):
    _correct(app, "syn#r04", {"added": [{"value": "20", "kind": "CHARGE_AMOUNT", "charge": "", "reason": "added"}]})
    assert _total(app, "S3") == "120.00"


def test_invalid_corrections_are_refused(app):
    nid = _row(app, "syn#r03", "2")["id"]
    for corr, word in [({"rows": {nid: {"reason": "added"}}}, "cannot be processed"),
                       ({"rows": {nid: {"charge": "NOT.A.CODE"}}}, "not a code"),
                       ({"rows": {nid: {"value": "-3"}}}, "0 or more"),
                       ({"rows": {"#99": {"value": "1"}}}, "not in the reading"),
                       ({"rows": {nid: {"kind": "MONEY"}}}, "unknown What it is")]:
        _, errors = validate_correction(app.data, "syn#r03", corr)
        assert errors and word in " ".join(errors)
        with pytest.raises(ValueError):
            _correct(app, "syn#r03", corr)
    with pytest.raises(ValueError, match="nothing was changed"):
        _correct(app, "syn#r03", {"rows": {nid: {"value": "2"}}})       # same as the parser


def test_preview_saves_nothing_and_undo_and_accept_restore(app, run_db):
    before = _tables_dump(run_db)
    nid = _row(app, "syn#r06", "$40.00")["id"]
    p = app.preview("syn#r06", {"rows": {nid: {"value": "50"}}})
    assert p["view"]["totals"][2]["v"] == "150.00" and p["errors"] == []
    assert _total(app, "S5") == "140.00" and app.store.log() == []       # discard = never saved
    _correct(app, "syn#r06", {"rows": {nid: {"value": "50"}}})
    assert _total(app, "S5") == "150.00"
    app.decide("syn#r06", {"action": "undo", "mode": "single"})
    assert _total(app, "S5") == "140.00" and app.claim("syn#r06", False)["review"] == "NOT_REVIEWED"
    _correct(app, "syn#r06", {"rows": {nid: {"value": "50"}}})
    app.decide("syn#r06", {"action": "accept", "mode": "single", "confirm_undo": True})   # task 40e: confirmed
    assert _total(app, "S5") == "140.00" and app.claim("syn#r06", False)["review"] == "ACCEPTED"
    app.decide("syn#r06", {"action": "undo", "mode": "single"})
    app.decide("syn#r06", {"action": "hold", "mode": "single", "note": "ask"})
    assert app.claim("syn#r06", False)["review"] == "ON_HOLD"
    assert _tables_dump(run_db) == before


def test_parser_reading_is_byte_identical_after_every_action(app, run_db):
    sha = _sha(run_db)
    readings = _tables_dump(run_db)
    nid = _row(app, "syn#r02", "$120.00")["id"]
    _correct(app, "syn#r02", {"rows": {nid: {"value": "90", "kind": "TAX_AMOUNT", "charge": "TAX.GST", "reason": "credit"}},
                              "added": [{"value": "5", "kind": "CHARGE_AMOUNT", "charge": "", "reason": "added"}]})
    app.store.start(25)
    app.decide("syn#r05", {"action": "accept", "mode": "batch"})
    assert _sha(run_db) == sha and _tables_dump(run_db) == readings
    assert app.data.rollup_inputs_match()["different"] == 0          # the in-memory parser reading is unchanged too


# ------------------------------------------------------------------ queue
def test_queue_is_reproducible_and_a_higher_rate_only_adds(run_db, tmp_path):
    a = App(run_db, tmp_path / "a.sqlite")
    b = App(run_db, tmp_path / "b.sqlite")
    a.store.start(50)
    b.store.start(50)
    qa, qb = a.store.queue(), b.store.queue()
    assert qa == qb
    mand = [q["dispute_id"] for q in qa if q["reason"] != "SPOT_CHECK"]
    assert set(mand) == {"syn#r02", "syn#r04", "syn#r05"}   # task 30: the same-charge flag is on the later claim
    assert [q["reason"] for q in qa][:len(mand)].count("NO_READING") == 1
    amounts = [abs(a.data.queue_amount(d)) for d in mand]
    assert amounts == sorted(amounts, reverse=True)
    spot = [q["dispute_id"] for q in qa if q["reason"] == "SPOT_CHECK"]
    assert len(spot) == 4                                              # ceil(50% of 7 parsed)
    assert a.raise_rate(100)["added"] == 3
    after = a.store.queue()
    assert after[:len(qa)] == qa and len(after) == len(qa) + 3
    with pytest.raises(ValueError, match="only go up"):
        a.store.raise_rate(50)
    with pytest.raises(ValueError, match="already started"):
        a.store.start(25)
    with pytest.raises(ValueError, match="one of"):
        b.store.raise_rate(30)
    assert [e["action"] for e in a.store.log()] == ["REVIEW_STARTED", "RATE_RAISED"]
    assert "Claims added to the queue: 3." in a.store.log()[-1]["detail"]
    a.store.close()
    b.store.close()


def test_queue_order_does_not_follow_corrections_and_single_review_counts(app):
    app.store.start(25)
    q0 = app.store.queue()
    nid = _row(app, "syn#r05", "$33.00")["id"]
    _correct(app, "syn#r05", {"rows": {nid: {"value": "1000"}}})
    assert app.store.queue() == q0
    s = V.review_summary(app.ctx())
    assert s["n_done"] == 1 and s["counts"]["CORRECTED"] == 1          # reviewed from the Claims list, single
    assert _last_log(app)["mode"] == "single"


def test_review_page_is_empty_before_start_but_shows_single_reviews(app):
    s = V.review_summary(app.ctx())
    assert not s["started"] and s["n_queue"] == 0 and s["plan"]["n_queue"] == 3 + 2   # 25% of 7 parsed -> 2
    app.open("syn#r06", "single")
    app.decide("syn#r06", {"action": "accept", "mode": "single"})
    assert V.review_summary(app.ctx())["n_log"] == 2 and V.table(app.ctx(), "review")["rows"] == []


# ------------------------------------------------------------------ log and review file
def test_full_flow_log(app):
    app.start(25)
    first = app.store.queue()[0]["dispute_id"]
    app.open(first, "batch")
    r = app.decide(first, {"action": "accept", "mode": "batch", "note": "fine"})
    second = r["next"]
    assert second == app.store.queue()[1]["dispute_id"]
    app.open(second, "batch")
    app.decide(second, {"action": "hold", "mode": "batch"})
    app.decide(second, {"action": "undo", "mode": "batch"})
    nid = app.claim(second, True)["rows"][0]["id"] if app.claim(second, True)["rows"] else None
    corr = {"rows": {nid: {"value": "7"}}} if nid else {"added": [{"value": "7"}]}
    app.decide(second, {"action": "correct", "mode": "batch", "correction": corr})
    app.decide(second, {"action": "reopen", "mode": "batch"})
    app.raise_rate(50)
    log = app.store.log()
    assert [e["action"] for e in log] == ["REVIEW_STARTED", "OPENED", "ACCEPTED", "OPENED", "PUT_ON_HOLD",
                                          "DECISION_UNDONE", "CORRECTED", "MAKE_CHANGES", "RATE_RAISED"]
    assert all(e["reviewer_id"] == "reviewer-1" or e["reviewer_id"] == "tester" for e in log)
    assert log[0]["detail"].startswith("Spot-check rate 25%. Queue generated: 5 claims (2 flagged, 1 with no reading, 2 spot check of 7 parsed)")
    assert "Note: fine" in log[2]["detail"] and log[2]["mode"] == "batch" and log[5]["detail"] == "Was: on hold. Restored to: no decision."   # task 38, U-02
    assert log[6]["dispute_id"] == second and log[6]["detail"]
    con = app.store.con
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE review_log SET detail = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM review_log")
    t = V.table(app.ctx(), "log")
    assert t["total"] == 9 and t["rows"][0]["cells"][3]["t"] == "Rate raised"      # newest first


def test_deleting_the_review_file_leaves_the_run_as_it_was(run_db, tmp_path):
    before_sha, before = _sha(run_db), _tables_dump(run_db)
    rf = tmp_path / "x.review.sqlite"
    a = App(run_db, rf)
    a.start(100)
    nid = _row(a, "syn#r06", "$40.00")["id"]
    _correct(a, "syn#r06", {"rows": {nid: {"value": "41"}}})
    a.store.close()
    rf.unlink()
    assert _sha(run_db) == before_sha and _tables_dump(run_db) == before
    b = App(run_db, rf)
    assert b.store.log() == [] and _total(b, "S5") == _stored_total(b, "S5")
    b.store.close()


def test_review_file_of_another_run_is_refused(run_db, tmp_path):
    rf = tmp_path / "r.sqlite"
    con = sqlite3.connect(rf)
    con.execute("CREATE TABLE review_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.execute("INSERT INTO review_meta VALUES ('run_id', 'other-run')")
    con.commit()
    con.close()
    with pytest.raises(ValueError, match="belongs to run"):
        App(run_db, rf)


# ------------------------------------------------------------------ export
@pytest.mark.parametrize("name,kw", [
    ("shipments", {}), ("shipments", {"filters": {"carrier": "c2"}}), ("shipments", {"q": "S1"}),
    ("shipments", {"sort": "total", "direction": -1}), ("claims", {"tab": "flag"}), ("claims", {"ftype": "MISSING"}),
    ("claims", {"sort": "text", "direction": 1, "filters": {"text": "$"}}), ("carriers", {}), ("orders", {}),
    ("shipment_claims", {"scope": "S1"}), ("carrier_claims", {"scope": "C1"}), ("carrier_shipments", {"scope": "C2"}),
    ("log", {}), ("review", {})])
def test_export_holds_the_rows_of_the_page(app, name, kw):
    app.start(100)
    app.decide("syn#r05", {"action": "accept", "mode": "batch"})
    t = V.table(app.ctx(), name, **kw)
    ws = load_workbook(io.BytesIO(V.export_xlsx(t))).active
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == [c["label"] for c in t["_raw"][0]]     # task 37: the page's columns plus export-only ones
    assert [c["label"] for c in t["cols"]] == [c["label"] for c in t["_raw"][0] if c["page"]]
    at = {c["label"]: j for j, c in enumerate(t["_raw"][0])}
    assert len(rows) - 1 == t["shown"] == len(t["rows"])
    for xr, pr in zip(rows[1:], t["rows"]):
        for cell, col in zip(pr["cells"], t["cols"]):
            x = xr[at[col["label"]]]
            shown = cell["t"]
            if isinstance(x, (int, float)):
                assert col["num"] and Decimal(shown.replace(",", "")) == Decimal(str(x))
            else:
                assert (x or "") in (shown, "'" + shown) or (x or "").lstrip("'") == shown
    text = json.dumps(rows, default=str)
    assert SECRET not in text


def test_export_never_holds_the_raw_text(app):
    for name in ("claims", "shipment_claims", "review", "log"):
        t = V.table(app.ctx(), name, scope="S6" if name == "shipment_claims" else None)
        data = V.export_xlsx(t)
        ws = load_workbook(io.BytesIO(data)).active
        assert SECRET not in json.dumps(list(ws.iter_rows(values_only=True)), default=str)


# ------------------------------------------------------------------ configuration
def test_terms_cover_every_kind_type_and_reason():
    from freight_lineitems.claim import COUNTED_KINDS
    assert {k for k, v in TERMS["kinds"].items() if v["money"]} == {getattr(k, "value", k) for k in COUNTED_KINDS}
    assert set(TERMS["flag_types"]) == set(FLAG_TYPES["types"])
    assert [c["label"] for c in TERMS["columns"]] == ["As written", "Value", "What it is", "Charge", "Handling", "Reason"]
    assert {v["label"] for v in TERMS["kinds"].values()} == {"Charge amount", "Unnamed amount", "Tax", "Total", "Rate",
                                                             "Quantity", "Reference", "Stated amount due"}
    assert {k: v["handling"] for k, v in TERMS["reasons"].items()} == {
        "added": "PROCESSED", "credit": "PROCESSED", "history": "CONTEXT", "covered": "CONTEXT",
        "restated": "CONTEXT", "removed": "CONTEXT", "not_asked": "CONTEXT"}
    assert all(v.get("definition") for grp in ("kinds", "reasons", "flag_types", "handling") for v in TERMS[grp].values())
    assert [o["key"] for o in V.options()["charges"]] == list(TAXONOMY["codes"])


# ------------------------------------------------------------------ the page and the server
@pytest.fixture
def server(app):
    srv = ReviewServer(app, 0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _get(srv, path, host=None):
    port = srv.server_address[1]
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Host": host or f"127.0.0.1:{port}"})
    return urllib.request.urlopen(req)


def _post(srv, path, body, ctype="application/json"):
    port = srv.server_address[1]
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": ctype})
    return urllib.request.urlopen(req)


def test_binds_to_loopback_and_answers_local_hosts_only(server):
    assert server.server_address[0] == "127.0.0.1"
    with pytest.raises(urllib.error.HTTPError) as e:
        _get(server, "/api/meta", host="attacker.example")
    assert e.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(server, "/api/review/start", {"rate": 25}, ctype="text/plain")
    assert e.value.code == 415


def test_page_loads_nothing_from_elsewhere_and_has_no_cjk(server):
    r = _get(server, "/")
    csp = r.headers["Content-Security-Policy"]
    html = r.read().decode()
    assert "default-src 'none'" in csp and "font-src 'none'" in csp
    assert not re.search(r"https?://|//fonts|<link|src=\"", html)
    assert not re.search(r"[\u3400-\u9fff]", html)
    assert "googleapis" not in html


def test_http_round_trip_start_decide_export(server):
    s = json.loads(_post(server, "/api/review/start", {"rate": 25}).read())
    assert s["started"] and s["n_queue"] == 5
    nxt = json.loads(_post(server, f"/api/claim/{s['next'].replace('#', '%23')}/decide",
                           {"action": "accept", "mode": "batch"}).read())["next"]
    assert nxt
    r = _get(server, "/api/export/claims?tab=flag")
    assert r.headers["Content-Type"].startswith("application/vnd.openxmlformats")
    ws = load_workbook(io.BytesIO(r.read())).active
    assert ws.max_row - 1 == json.loads(_get(server, "/api/table/claims?tab=flag").read())["shown"]
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(server, "/api/review/rate", {"rate": 10})
    assert e.value.code == 400


def test_dictionary_is_served_and_cannot_be_changed(server):
    d = json.loads(_get(server, "/api/dictionary").read())
    assert d["locked"] == "Locked" and len(d["sections"][0]["items"]) == 37
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(server, "/api/dictionary", {"charge:LINEHAUL.BASE": {"definition": "x"}})
    assert e.value.code == 404


def test_claim_page_over_http_shows_the_processing_block_and_a_void_removal_preview(server):
    v = json.loads(_get(server, "/api/claim/syn%23r02").read())
    assert [e["action"] for e in v["block"]["entries"]] == ["VOID", "PROCESS"]
    p = json.loads(_post(server, "/api/claim/syn%23r02/preview", {"correction": {"voids": {"remove": ["syn#r01:#1"]}}}).read())
    assert p["errors"] == [] and p["view"]["totals"][2]["v"] == "300.00" and p["view"]["void_choices"]["removable"] == ["syn#r01:#1"]


# ------------------------------------------------------------------ task 34
def test_a_shipment_with_only_its_own_flag_is_flagged(app):
    """Task 34: a shipment's own typed flag makes it 'With flagged claims' even when no claim carries a flag."""
    ctx = app.ctx()
    gid = next(g for g in app.data.shipments if V.table(ctx, "shipments", filters={"shipment": g})["rows"]
               and ctx.ship_row(g)["status"] == "ok")
    app.data.shipments[gid].stored.setdefault("flags", []).append({"code": "SHIP.SYN.ONLY", "review_type": "TWO_READINGS"})
    try:
        ctx = app.ctx()
        assert ctx.ship_row(gid)["status"] == "flag"
        flagged = V.table(ctx, "shipments", tab="flag")
        assert gid in [r["id"] for r in flagged["rows"]]
        assert dict((x["key"], x["count"]) for x in flagged["tabs"])["flag"] == flagged["shown"]
    finally:
        app.data.shipments[gid].stored["flags"].pop()


def test_paging_gives_one_page_and_the_export_keeps_every_row(app):
    full = V.table(app.ctx(), "claims")
    page = V.table(app.ctx(), "claims", offset=2, limit=3)
    assert page["shown"] == full["shown"] and len(page["rows"]) == 3 and page["offset"] == 2
    assert [r["id"] for r in page["rows"]] == [r["id"] for r in full["rows"]][2:5]
    assert len(page["_raw"][1]) == full["shown"]          # what the export writes: every row that passes


def test_column_kinds_and_multi_values(app):
    t = V.table(app.ctx(), "shipments")
    kinds = {c["key"]: c["kind"] for c in t["cols"]}
    assert kinds["original"] == "num" and kinds["shipment"] == "id" and kinds["pk"] == "multi"
    assert {c["key"] for c in t["cols"] if c["bold"]} == {"total"}
    for r in t["rows"]:
        cell = r["cells"][[c["key"] for c in t["cols"]].index("pk")]
        assert cell.get("vals", []) == ([] if cell["t"] == "none" else cell["t"].split(", "))


def test_overview_counts_orders_and_carriers(app):
    o = V.overview(app.ctx())
    rows = V.table(app.ctx(), "orders")["rows"]
    assert o["n_orders"] == len(rows)
    assert o["n_order_shipments"] + o["n_no_order"] == o["n_shipments"]
    assert o["n_carriers"] == V.table(app.ctx(), "carriers")["shown"]


# ------------------------------------------------------------------ task 36
def test_every_export_has_a_notes_sheet_and_the_data_sheet_first(app):
    from freight_lineitems.review_data import TERMS
    for name in ("shipments", "claims", "carriers", "orders", "shipment_claims", "log"):
        scope = "S1" if name == "shipment_claims" else None
        t = V.table(app.ctx(), name, scope=scope)
        wb = load_workbook(io.BytesIO(V.export_xlsx(t, run_id=RUN, now="2026-11-28 21:30")))
        assert wb.sheetnames == [t["name"][:31], "Notes"]
        notes = [[c.value for c in r] for r in wb["Notes"].iter_rows()]
        assert notes == [["Scope", TERMS["export_scope"]["note"]],
                         ["New total", TERMS["export_scope"]["new_total"]["definition"]],
                         ["Exported", f"2026-11-28 21:30 UTC from run {RUN}"]]
        data = wb[t["name"][:31]]
        assert [c.value for c in data[1]] == [c["label"] for c in t["_raw"][0]]
        assert data.max_row - 1 == t["shown"]


def test_new_total_columns_carry_the_definition(app):
    from freight_lineitems.review_data import TERMS
    d = TERMS["export_scope"]["new_total"]["definition"]
    for name, key in (("shipments", "total"), ("orders", "total"), ("carrier_shipments", "total")):
        t = V.table(app.ctx(), name, scope="C1" if name == "carrier_shipments" else None)
        assert next(c for c in t["cols"] if c["key"] == key)["define"] == d
        assert all(c["define"] is None for c in t["cols"] if c["key"] != key)


def test_bill_id_is_off_every_list_page_but_in_the_export_and_find(app):
    """Task 37 section 4: no Bill ID column on any list page (Orders included); the Excel export keeps it, with the
    same values; Find still finds a shipment by its bill ID; the shipment page's line and the claim page keep it."""
    for name, scope in (("shipments", None), ("orders", None), ("carrier_shipments", "C1"), ("claims", None),
                        ("carriers", None), ("shipment_claims", "S1"), ("carrier_claims", "C1"), ("review", None)):
        t = V.table(app.ctx(), name, scope=scope)
        assert "Bill ID" not in [c["label"] for c in t["cols"]], name
        if any(c["key"] == "bill" for c in t["_raw"][0]):
            ws = load_workbook(io.BytesIO(V.export_xlsx(t))).active
            head = [c.value for c in ws[1]]
            j = head.index("Bill ID")
            bills = [r[j] or "" for r in ws.iter_rows(min_row=2, values_only=True)]
            assert bills == [c["text"](r) for c in t["_raw"][0] if c["key"] == "bill" for r in t["_raw"][1]]
    one = sorted(app.data.shipments.values(), key=lambda sh: sh.gid)[0]
    one.orders = list(one.orders) + [("SYN-PK-9", "SYNBILL-77")]     # a synthetic bill ID on one shipment
    found = V.table(app.ctx(), "shipments", q="synbill-77")
    assert [r["id"] for r in found["rows"]] == [one.gid]
    ws = load_workbook(io.BytesIO(V.export_xlsx(V.table(app.ctx(), "orders")))).active
    assert "SYNBILL-77" in [c for r in ws.iter_rows(min_row=2, values_only=True) for c in r]
