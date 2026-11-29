"""Task 31 section 6: the cross-batch history is a required argument of every shipment computation, and every
recomputation (after a failed database write, the offline replay of a stored run, the review page's rebuild and its
recomputation after a correction) gets the same history relations and flags as the first computation. Synthetic
text and amounts only; no model call."""

import copy
import json
import sqlite3
from dataclasses import replace
from datetime import datetime

import pytest

from freight_lineitems import db, pipeline
from freight_lineitems.agent import Session
from freight_lineitems.history_sources import NO_HISTORY, StoredHistory, require_history, stored_relation_suggestions
from freight_lineitems.offline import run_offline
from freight_lineitems.review_app import App
from freight_lineitems.rollup import ResultsHistory

from helpers import L, N, S, record

LIFT, DET, FUEL, LUMP = ("ACCESSORIAL.LIFTGATE", "DETENTION_STORAGE.DRIVER_DETENTION", "FUEL.SURCHARGE",
                         "ACCESSORIAL.LUMPER")
BAD_ID = "syn#n04"


def _reading(code, label):
    return S([N("#1", codes=[code], ev=label)], [L("#1", label=label)])


def _rec(text, rid, sid, day):
    r = record(text, "0", rid=rid, shipment=sid, invoice="I" + sid, pk="P" + rid[-2:])
    return replace(r, row_number=int(rid[-2:]), event_date=datetime(2022, 3, day, 10, 0))


def _read(rec, reading):
    prep = pipeline.prepare(rec)
    sess = Session(ctx=prep["ctx"], llm_input=prep["llm_input"])
    sess.submit(json.loads(json.dumps(reading)))
    return pipeline.assemble(prep, {"session": sess, "transcript": {"calls": [], "events": [], "first_user_message": None},
                                    "routing": {"layout": "offline"}})


EARLIER = [("LIFTGATE $50.00", "syn#e01", "S1", 1, LIFT, "LIFTGATE"),
           ("DETENTION $80.00", "syn#e02", "S2", 1, DET, "DETENTION")]
NOW = [("REVISED LIFTGATE $60.00", "syn#n01", "S1", 9, LIFT, "LIFTGATE"),
       ("DETENTION $90.00", "syn#n02", "S2", 9, DET, "DETENTION"),
       ("FUEL SURCHARGE $40.00", "syn#n03", "S3", 9, FUEL, "FUEL SURCHARGE"),
       ("LUMPER $63.00", BAD_ID, "S4", 9, LUMP, "LUMPER")]


@pytest.fixture
def batch():
    earlier = [_read(_rec(t, rid, sid, d), _reading(c, lab)) for t, rid, sid, d, c, lab in EARLIER]
    history = ResultsHistory([("export-0", earlier)])
    recs = [_rec(t, rid, sid, d) for t, rid, sid, d, *_ in NOW]
    readings = {rid: _reading(c, lab) for _, rid, _, _, c, lab in NOW}
    results, ships = pipeline.finish_batch(recs, [_read(r, readings[r.record_id]) for r in recs], prior_history=history)
    return recs, readings, history, results, ships


def _rel(evidence):
    """A finding without its totals (a correction changes the totals, not the relation)."""
    return [{k: v for k, v in ev.items() if not k.startswith("other_reading_")} for ev in evidence]


def _hist(sh):
    """The history relations and flags of one shipment, JSON-normalised."""
    return json.loads(json.dumps([sh["prior_history"],
                                  sorted((f["code"], json.dumps(_rel(f["evidence"]), sort_keys=True, default=str))
                                         for f in sh["flags"] if f["code"].startswith("SHIP.HISTORY."))], default=str))


def _sig(ships, full=True):
    out = {}
    for sh in ships:
        h = _hist(sh)
        out[sh["shipment_key"]] = h + ([sh["new_total"], [[ln["line_id"], ln["status"]] for ln in sh["lines"]],
                                        sorted(f["code"] for f in sh["flags"])] if full else [])
    return json.loads(json.dumps(out, default=str))


def test_the_history_must_be_given(batch):
    recs, _, _, results, _ = batch
    with pytest.raises(TypeError):
        pipeline.shipments_of(results)                                   # left out: an error, not "no history"
    with pytest.raises(TypeError):
        pipeline.finish_batch(recs, results)
    with pytest.raises(TypeError, match="explicitly"):
        pipeline.shipments_of(results, prior_history=None)
    assert require_history(NO_HISTORY) is NO_HISTORY


def test_the_synthetic_batch_has_history_relations(batch):
    """The history source matters here: without it the relations and flags are different."""
    *_, results, ships = batch
    codes = {sh["shipment_key"]: {c for c, _ in _hist(sh)[1]} for sh in ships}
    assert "SHIP.HISTORY.REPLACES_EARLIER_EXPORT" in codes["S1"]
    assert "SHIP.HISTORY.SAME_CHARGE_EARLIER_EXPORT" in codes["S2"]
    assert {sh["shipment_key"]: sh["prior_history"]["status"] for sh in ships} == {
        "S1": "FOUND", "S2": "FOUND", "S3": "CHECKED_NONE", "S4": "CHECKED_NONE"}
    without = pipeline.shipments_of(copy.deepcopy(results), prior_history=NO_HISTORY)
    assert _sig(without) != _sig(ships)


def test_stored_history_restores_each_shipment_and_not_provided_stays_not_provided(batch):
    *_, ships = batch
    stored = json.loads(json.dumps(ships, default=str))
    h = StoredHistory(stored)
    for sh in stored:
        assert h.lookup(sh["shipment_key"]) == sh["prior_history"]
    assert h.lookup("S-unknown")["status"] == "NOT_PROVIDED"
    none = StoredHistory([{"shipment_key": "S1", "prior_history": {"status": "NOT_PROVIDED", "items": [], "source": None}}])
    assert none.lookup("S1") == NO_HISTORY.lookup("S1")
    assert stored_relation_suggestions([{"shipment_key": "S1", "relation_suggestions": [{"x": 1}]},
                                        {"shipment_key": "S2", "relation_suggestions": []}]) == {"S1": [{"x": 1}]}


def test_recomputation_after_a_failed_database_write_keeps_the_history(batch, tmp_path, monkeypatch):
    recs, _, history, results, ships = batch
    first = _sig(ships)
    real = db._ins

    def flaky(con, table, row):
        if table == "number_reading" and BAD_ID in str(row.get("attempt_id")):
            raise sqlite3.IntegrityError("synthetic write failure")
        return real(con, table, row)
    monkeypatch.setattr(db, "_ins", flaky)
    res2, ships2 = copy.deepcopy(results), copy.deepcopy(ships)
    counts = pipeline.write_outputs(tmp_path, "run-w", "w", recs, res2, ships2, {"model": "m"},
                                    prior_history=history, relation_suggestions=None)
    assert counts["stored_after_write_failure"] == [BAD_ID]          # the recomputation did run
    again = _sig(ships2)
    assert {k: v for k, v in again.items() if k != "S4"} == {k: v for k, v in first.items() if k != "S4"}
    assert _sig(ships2, full=False) == _sig(ships, full=False)        # S4: its history too
    stored = [json.loads(x) for x in (tmp_path / "shipments.jsonl").read_text().splitlines()]
    assert _sig(stored, full=False) == _sig(ships, full=False)


def test_offline_replay_of_a_stored_run_keeps_the_history(batch, tmp_path):
    recs, readings, _, _, ships = batch
    stored = json.loads(json.dumps(ships, default=str))
    _, _, replayed, _ = run_offline(recs, readings, "replay", tmp_path, prior_history=StoredHistory(stored),
                                    relation_suggestions=stored_relation_suggestions(stored))
    assert _sig(replayed) == _sig(ships)


@pytest.fixture
def stored_run(batch, tmp_path):
    recs, _, history, results, ships = batch
    pipeline.write_outputs(tmp_path, "run-s", "s", recs, copy.deepcopy(results), copy.deepcopy(ships), {"model": "m"},
                           prior_history=history, relation_suggestions=None)
    app = App(tmp_path / "run.sqlite", tmp_path / "run.review.sqlite", "tester")
    yield app, ships
    app.store.close()


def test_review_page_rebuild_keeps_the_history(stored_run):
    app, ships = stored_run
    assert app.data.rollup_inputs_match()["different"] == 0
    first = _sig(ships, full=False)
    for gid, sh in app.data.shipments.items():
        res = pipeline.shipments_of([app.data.claims[d].rollup_input for d in sh.claim_ids],
                                    prior_history=app.data.history, relation_suggestions=app.data.relation_suggestions)[0]
        assert _hist(res) == first[gid]


def test_recomputation_after_a_correction_keeps_the_history(stored_run):
    app, ships = stored_run
    first = _sig(ships, full=False)
    for did in ("syn#n01", "syn#n02"):
        gid = app.data.claims[did].gid
        corr = {did: {"added": [{"value": "5.00", "kind": "CHARGE_AMOUNT", "charge": FUEL, "reason": "added"}]}}
        v = app.data.shipment_view(gid, corr)
        assert v["recomputed"] and v["new_total"] != app.data.shipments[gid].stored["new_total"]
        assert _hist(v["result"]) == first[gid]
