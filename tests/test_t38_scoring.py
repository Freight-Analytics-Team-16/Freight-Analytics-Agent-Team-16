"""Task 38: the scoring of the independent check on SYNTHETIC claims run through the real pipeline (the offline run
with stored readings: preparation, checks, flags, roll-up, processing ledger, outputs) and read back by the real
final_check.side_from_dir. No model call, no real data.

Guards (audit ids): A03 (reference New total built from the reference only, through the final roll-up total, and
the shipments left out are counted), A02 / F-03 (the page state is the one scored; a claim Parsed on the page in a
flagged shipment), F-02 (no reading with a balance, on the real path), T-05 (Wilson values by hand and the 2x2
matrix with its edges), T-06 (system_side / system_sides on real outputs, two halves sharing a claim refused)."""

from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch" / "final"))
import final_check as F  # noqa: E402
import outcomes as O  # noqa: E402

from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402
from freight_lineitems.offline import run_offline  # noqa: E402
from freight_lineitems.records import load_csv  # noqa: E402

from helpers import L, N, S  # noqa: E402

HEAD = ["SHIPMENT_GID", "SAP BOL", "PK", "Carrier Invoice", "Descritipion", "Shipment Amount", "Carrier", "Source State",
        "Destination State", "Event Date", "Reason Code"]
LIFT, TAX = "ACCESSORIAL.LIFTGATE", "TAX.GST"
MONEY = lambda claim, cat="": {"is_money": True, "claim": claim, "category": cat}  # noqa: E731


def offline(tmp_path, rows, readings, name="t38"):
    f = tmp_path / f"{name}.csv"
    with f.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEAD)
        w.writerows([[s, "1", pk, "I" + s, text, amt, "SYN", "ON", "ON", f"2022-03-{d:02d} 10:00:00", "SYN"]
                     for s, pk, text, amt, d in rows])
    recs = load_csv(f, prefix=name)
    _, _, _, out = run_offline(recs, readings, name, tmp_path / "runs", prior_history=NO_HISTORY)
    side = F.side_from_dir(out, name)
    key = {f"I{k}": {"explanation": rid} for k, rid in enumerate(sorted(side))}
    return side, key, {v["explanation"]: k for k, v in key.items()}


def test_a03_no_reading_and_a_reference_amount_reach_the_shipment_new_total(tmp_path):
    """A03: the system has no reading (no stored reading: No reading flag), original 100; the reference counts 45.
    The reference New total is 145, the system's 100: not equal (before task 38 the system's failed result was
    kept, the reference roll-up left the claim out, and the shipment was reported as equal)."""
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00 WAS NOT BILLED", "100.00", 1)], {})
    cid = next(iter(side))
    assert side[cid]["parse_state"] == "NO_READING" and side[cid]["new_total"] == "100.00"
    refs = {iid[cid]: {"#1": MONEY("COUNTED", "ACCESSORIAL")}}
    t = F.shipment_totals(refs, side, key)
    assert (t["k"], t["n"], t["skipped_shipments"]) == (0, 1, 0)
    ref_res = F.reading_from_reference(side[cid]["result"], refs[iid[cid]])
    from freight_lineitems.pipeline import shipments_of
    assert shipments_of([ref_res], prior_history=NO_HISTORY)[0]["new_total"] == "145.00"


def test_a03_a_tax_reading_whose_reference_is_fuel_is_rolled_up_as_fuel(tmp_path):
    """A03: the system reads the amount as tax (kind TAX_AMOUNT, code TAX.GST); the reference says FUEL. The
    reference reading has kind CHARGE_AMOUNT and code FUEL.SURCHARGE, never the system's kind."""
    reading = S([N("#1", kind="TAX_AMOUNT", codes=[TAX], ev="FUEL SURCHARGE")], [L("#1", label="FUEL SURCHARGE")])
    side, key, iid = offline(tmp_path, [("S1", "P1", "FUEL SURCHARGE $12.00", "200.00", 1)], {"t38#r0": reading})
    cid = next(iter(side))
    refs = {iid[cid]: {"#1": MONEY("COUNTED", "FUEL")}}
    res = F.reading_from_reference(side[cid]["result"], refs[iid[cid]])
    j = res["facts"]["reading"]["numbers"][0]
    assert (j["kind"], j["charge_codes"]) == ("CHARGE_AMOUNT", ["FUEL.SURCHARGE"])
    t = F.shipment_totals(refs, side, key)
    assert t["n"] == 1 and t["k"] == int(side[cid]["new_total"] == "212.00")


def test_a03_shipments_that_cannot_be_built_are_left_out_and_counted(tmp_path):
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00 AND $5.00", "100.00", 1),
                                        ("S2", "P2", "LIFTGATE $30.00", "100.00", 2),
                                        ("S3", "P3", "LIFTGATE $20.00", "100.00", 3)], {})
    by_ship = {v["shipment_key"]: k for k, v in side.items()}
    refs = {iid[by_ship["S1"]]: {"#1": MONEY("COUNTED", "ACCESSORIAL")},                 # #2 has no reference cell
            iid[by_ship["S2"]]: {"#1": MONEY("UNCLEAR")},
            iid[by_ship["S3"]]: {"#1": MONEY("COUNTED", "ACCESSORIAL")}}
    t = F.shipment_totals(refs, side, key)
    assert t["n"] == 1 and t["excluded"] == {"reference_reading_not_buildable": 1, "reference_unclear": 1}
    assert t["skipped_shipments"] == 2


def test_a02_the_scored_state_is_the_page_state_and_a_sibling_claim_stays_passed(tmp_path):
    """A02 / F-03: two LIFTGATE claims of one shipment; the roll-up flag is shown on the later claim only. The earlier
    claim is Parsed on the page, so it is passed (a different reading is a silent misread), while the routing value
    of task 15 still counts it as sent (its shipment is flagged)."""
    rd = {"t38#r0": S([N("#1", codes=[LIFT], ev="LIFTGATE CHARGE")], [L("#1", label="LIFTGATE CHARGE")]),
          "t38#r1": S([N("#1", codes=[LIFT], ev="LIFTGATE FEE")], [L("#1", label="LIFTGATE FEE")])}
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE CHARGE $45.00", "100.00", 1),
                                        ("S1", "P2", "LIFTGATE FEE $45.00 STILL DUE", "100.00", 5)], rd)
    first, later = "t38#r0", "t38#r1"
    assert side[first]["parse_state"] == "PARSED" and side[first]["sent"] is True
    assert side[later]["parse_state"] == "PARSED_FLAGGED"
    refs = {iid[first]: {"#1": MONEY("NOT_COUNTED")}, iid[later]: {"#1": MONEY("COUNTED", "ACCESSORIAL")}}
    fine = {iid[first]: {"#1": "NOT_HISTORY"}, iid[later]: {"#1": "COUNTED"}}
    t = O.outcome_table(refs, side, key, fine)
    assert t["cells"]["differ_passed"] == 1 and t["parsed_on_page_but_shipment_flagged"] == 1
    assert t["silent_misreads"]["claims"] == 1


def test_a02_a_stored_page_state_that_its_flags_contradict_stops_the_scoring(tmp_path):
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00", "100.00", 1)], {})
    out = next((tmp_path / "runs").iterdir())
    recs = [json.loads(x) for x in (out / "records.jsonl").read_text().splitlines()]
    recs[0]["judgment"]["parse_state"] = "PARSED"
    (out / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    with pytest.raises(SystemExit, match="stored as PARSED but its flags give NO_READING"):
        F.side_from_dir(out, "t38")


def test_f02_no_reading_with_a_balance_on_the_real_path(tmp_path):
    """F-02 on real outputs: no reading, a BALANCE DUE amount marked NOT_TOTAL (and COUNTED in a second claim)."""
    side, key, iid = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00 BALANCE DUE $45.00", "100.00", 1),
                                        ("S2", "P2", "DETENTION $30.00 BALANCE DUE $30.00", "100.00", 2)], {})
    a, b = sorted(side)
    refs = {iid[a]: {"#1": MONEY("COUNTED", "ACCESSORIAL"), "#2": MONEY("NOT_COUNTED")},
            iid[b]: {"#1": MONEY("NOT_COUNTED"), "#2": MONEY("COUNTED", "DETENTION_STORAGE")}}
    fine = {iid[a]: {"#1": "COUNTED", "#2": "NOT_TOTAL"}, iid[b]: {"#1": "NOT_HISTORY", "#2": "COUNTED"}}
    assert side[a]["sum"] is None
    t = O.outcome_table(refs, side, key, fine)
    assert t["balance"]["not_total"]["adds_up"] == {"n": 1, "role_recognised": 0, "total_reflects_it": 0}
    assert t["balance"]["counted"]["total_reflects_it"] == 0


def test_t06_two_halves_sharing_a_claim_are_refused(tmp_path, monkeypatch):
    side, _, _ = offline(tmp_path, [("S1", "P1", "LIFTGATE $45.00", "100.00", 1)], {})
    monkeypatch.setattr(F, "system_side", lambda run: side)
    with pytest.raises(SystemExit, match="share 1 explanations|share 1 claims"):
        F.system_sides("h1,h2")


def test_t05_wilson_by_hand_and_the_matrix_edges():
    """T-05: Wilson 95% (z = 1.96) by hand: 1/1 -> [20.65, 100]; 0/40 -> [0, 8.76]; 19/20 -> [76.39, 99.11];
    FN and TN are not swapped; recall met only at >= 95%; zero denominators give no value."""
    assert F.wilson(1, 1) == [20.7, 100.0]                    # by hand: [20.65, 100], shown to one decimal
    assert F.wilson(0, 40) == [0.0, 8.8]                      # [0, 8.76]
    assert F.wilson(19, 20) == [76.4, 99.1]                   # [76.39, 99.11]
    e = lambda sent, diff: {"view": {"#1": {"is_money": True, "claim": "COUNTED" if not diff else "NOT_COUNTED",  # noqa: E731
                                            "categories": {"FUEL"}}},
                            "rows": [((0, 6), "#1", "$10.00")], "sum": Decimal("10.00") if not diff else Decimal(0),
                            "sent": sent, "text": "FUEL $10.00", "pks": ["a"]}
    ref = {"#1": MONEY("COUNTED", "FUEL")}
    sides = {"tp": e(True, True), "fn": e(False, True), "fp": e(True, False), "tn1": e(False, False), "tn2": e(False, False)}
    key = {k: {"explanation": k} for k in sides}
    t = F.final_tables({k: ref for k in sides}, sides, key, {k: "g" for k in sides})
    r = t["routing"]
    assert (r["TP"], r["FP"], r["FN"], r["TN"]) == (1, 1, 1, 2)
    assert r["recall"] == {"value": 50.0, "positives": 2, "ci95": F.wilson(1, 2)}
    assert r["FOR"]["value"] == pytest.approx(33.3) and r["FOR"]["n"] == 3
    assert r["precision"]["value"] == 50.0 and not r["recall_ge_95"] and not r["precision_ge_60"]
    empty = F.final_tables({}, {}, {}, {})["routing"]
    assert empty["recall"]["value"] is None and not empty["recall_ge_95"] and not empty["FOR_le_2"]
