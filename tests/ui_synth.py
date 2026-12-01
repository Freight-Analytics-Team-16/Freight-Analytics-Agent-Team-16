"""Task 34: a synthetic run database for the browser tests of the review page (tests/test_ui_browser.py). Made-up
carriers, shipments, orders and text only, with the lengths real ones have (ids like PPGTM.00123456, several orders
on one shipment, amounts in the thousands, long carrier text), so wrapping and column widths are tested on realistic
values. No real row is used.

  build(path) -> path of the written run.sqlite (run id RUN)
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from freight_lineitems import db
from freight_lineitems.checks import diag
from freight_lineitems.config import RULES
from freight_lineitems.disposition import flags_from
from freight_lineitems.history_sources import NO_HISTORY
from freight_lineitems.pipeline import assemble, finish_batch, prepare

from helpers import L, N, S, record

RUN = "run-t34-synthetic"
C = "CLAIMED"
DET, LIFT, FUEL, LUMP, STOR = ("DETENTION_STORAGE.DRIVER_DETENTION", "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE",
                               "ACCESSORIAL.LUMPER", "DETENTION_STORAGE.TERMINAL_STORAGE")


def _ids(out, value):
    return next(n["id"] for n in out["facts"]["number_table"]["numbers"] if Decimal(str(n["value"])) == Decimal(value))


def _result(rec, items, diags=()):
    out = assemble(prepare(rec), None)
    fl = flags_from(list(diags))
    out["judgment"] = {"flags": fl, "recommendation": "HUMAN_REVIEW" if fl else "PASSED_CHECKS",
                       "decisive_flags": [], "diagnostics": [], "return_draft": None}
    if items is None:
        out["process"] = {"attempts": [], "final": None, "transcript": {"calls": [], "first_user_message": "u"}}
        return out
    nums, lis = [], []
    for value, kind, status, codes, label in items:
        nid = _ids(out, value)
        nums.append(N(nid, kind=kind, status=status, codes=codes, ev=label))
        if kind in ("CHARGE_AMOUNT", "UNSPECIFIED_AMOUNT", "TAX_AMOUNT") and status in ("CLAIMED", "UNPAID"):
            lis.append(L(nid, codes=codes, label=label))
    reading = S(nums, lis)
    out["facts"]["parse_status"] = "PASSED_CHECKS"
    out["facts"]["reading"] = reading
    out["process"] = {"attempts": [{"attempt_no": 1, "raw_submission": reading, "repair_errors": [], "checks_passed": True,
                                    "response_type": "FIRST", "claim": {"signed_sum": "0"}}],
                      "final": {"attempt_no": 1}, "transcript": {"calls": [], "first_user_message": "u"}}
    return out


def build(path: Path, full_size: bool = False) -> Path:
    """The synthetic run database of the UI tests (66 claims on 63 shipments). `full_size` (task 40b): 750 more
    shipments, 92 of them with two claims for the same charge, so the run has the size of the development split
    (908 claims on 813 shipments) and the full-size timing tests can run without the git-ignored data."""
    recs, res = [], []

    def add(text, sid, items, day, carrier, pk, diags=()):
        k = len(recs) + 1
        r = record(text, "0", rid=f"syn#r{k:03d}", shipment=sid, invoice="40" + sid[-6:] + "1", pk=pk)
        r = replace(r, carrier=carrier, row_number=k, event_date=datetime(2022, 3, day, 10, 0))
        recs.append(r)
        res.append(_result(r, items, diags))

    # S1: two claims, the later restates detention at a higher amount (the roll-up voids the first)
    add("DETENTION 4 HRS @ $75.00 = $300.00 PER CUSTOMER REQUEST AT DELIVERY", "PPGTM.00100001",
        [("300.00", "CHARGE_AMOUNT", C, [DET], "DETENTION")], 1, "PPGTM.SYNA", "PPGTM.20220301-0001")
    add("REVISED DETENTION $1,450.00 AFTER RECOUNT OF WAITING TIME AT CONSIGNEE DOCK", "PPGTM.00100001",
        [("1450.00", "CHARGE_AMOUNT", C, [DET], "DETENTION")], 2, "PPGTM.SYNA", "PPGTM.20220302-0002")
    # S2: liftgate and a quantity (context)
    add("LIFTGATE $125.00 FOR 2 DELIVERIES TO RESIDENTIAL ADDRESS", "PPGTM.00100002",
        [("125.00", "CHARGE_AMOUNT", C, [LIFT], "LIFTGATE"), ("2", "QUANTITY", "NONE", [], "")], 3, "PPGTM.SYNB",
        "PPGTM.20220303-0003")
    # S3: empty text (no reading)
    add("", "PPGTM.00100003", None, 4, "PPGTM.SYNB", "PPGTM.20220304-0004", [diag("REC.TEXT.EMPTY", "text", {}, "1")])
    # S4: an amount with no charge name (missing)
    add("BALANCE $2,333.00 PLEASE REMIT", "PPGTM.00100004", [("2333.00", "UNSPECIFIED_AMOUNT", C, [], "")], 5,
        "PPGTM.SYNA", "PPGTM.20220305-0005", [diag("ITEM.AMOUNT.UNNAMED", "line_items/0", {}, "4")])
    # S5-S12: clean claims for the spot check, three carriers
    for k, (txt, val, code) in enumerate([("FUEL SURCHARGE $40.00", "40.00", FUEL),
                                          ("LUMPER $63.00 RECEIPT ATTACHED", "63.00", LUMP),
                                          ("STORAGE $13,535.00 FOR 31 DAYS AT TERMINAL", "13535.00", STOR),
                                          ("FUEL SURCHARGE $1,240.75", "1240.75", FUEL),
                                          ("LIFTGATE $95.00", "95.00", LIFT),
                                          ("LUMPER $310.00", "310.00", LUMP),
                                          ("DETENTION $225.00", "225.00", DET),
                                          ("FUEL SURCHARGE $18.20", "18.20", FUEL)]):
        carrier = ("PPGTM.SYNA", "PPGTM.SYNB", "PPGTM.SYNC")[k % 3]
        add(txt, f"PPGTM.0010{k + 10:04d}", [(val, "CHARGE_AMOUNT", C, [code], txt.split(" $")[0])], 6 + k, carrier,
            f"PPGTM.2022031{k}-00{k + 10}")
    # S13: one shipment with three orders (multi-value cells)
    for j in range(3):
        add(f"LUMPER ${100 + j}.00 ORDER {j + 1} OF 3", "PPGTM.00100099",
            [(f"{100 + j}.00", "CHARGE_AMOUNT", C, [LUMP], "LUMPER")], 20 + j, "PPGTM.SYNC", f"PPGTM.20220320-00{90 + j}")
    # S14-S63: fifty more clean single-claim shipments, so every list has more than one page of 50 rows
    for k in range(50):
        amt = f"{(k + 1) * 37 % 900 + 25}.{k % 100:02d}"
        add(f"LUMPER ${amt} AT DELIVERY", f"PPGTM.0020{k:04d}", [(amt, "CHARGE_AMOUNT", C, [LUMP], "LUMPER")],
            1 + k % 28, ("PPGTM.SYNA", "PPGTM.SYNB", "PPGTM.SYNC")[k % 3], f"PPGTM.202204{k % 28 + 1:02d}-1{k:03d}")
    if full_size:
        codes = (LUMP, FUEL, LIFT, DET, STOR)
        for k in range(750):
            sid, carrier = f"PPGTM.0030{k:04d}", f"PPGTM.SY{chr(65 + k % 23)}{chr(65 + k % 7)}"
            code = codes[k % 5]
            name = code.split(".")[-1].replace("_", " ")
            amt = f"{(k + 3) * 41 % 1900 + 15}.{(k * 7) % 100:02d}"
            add(f"{name} ${amt} AT DELIVERY PER BOL", sid, [(amt, "CHARGE_AMOUNT", C, [code], name)], 1 + k % 28, carrier,
                f"PPGTM.202205{k % 28 + 1:02d}-2{k:04d}")
            if k < 92:                           # the same charge again a day later, another amount
                amt2 = f"{(k + 3) * 41 % 1900 + 40}.{(k * 7) % 100:02d}"
                add(f"{name} ${amt2} SECOND NOTICE", sid, [(amt2, "CHARGE_AMOUNT", C, [code], name)], 2 + k % 27, carrier,
                    f"PPGTM.202205{k % 28 + 1:02d}-3{k:04d}")
    # full size: the roll-up switches as config/rules.yaml has them (tests/conftest.py puts every switch back to its
    # first value for each test; the full-size run is the page as a reviewer gets it, with suggestions)
    saved = dict(RULES["rollup"])
    if full_size:
        import yaml
        from freight_lineitems.config import CONFIG_DIR
        RULES["rollup"].update(yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text())["rollup"])
    try:
        results, ships = finish_batch(recs, res, prior_history=NO_HISTORY)
    finally:
        RULES["rollup"].clear()
        RULES["rollup"].update(saved)
    con = db.connect(path)
    db.write_run(con, RUN, "synthetic", recs, results, {"model": "m"}, RULES)
    db.write_shipments(con, RUN, ships)
    con.close()
    return path
