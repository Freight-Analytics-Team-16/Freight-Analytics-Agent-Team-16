"""Task 30: a synthetic run database for screenshots and the walk-through description (no real rows).

  uv run python scratch/ui/t30_synthetic_demo.py <out.sqlite>

Shipment SYN-1: three claims. Claim 1 asks for detention and liftgate; claim 2 restates the detention at a higher
amount (the roll-up voids claim 1's detention); claim 3 asks for fuel with GST. Shipment SYN-2: one claim with a
BALANCE DUE 4% above an earlier amount (rule 6a: covered). Everything is made up.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from helpers import L, N, S, record  # noqa: E402

from freight_lineitems import db  # noqa: E402
from freight_lineitems.config import RULES  # noqa: E402
from freight_lineitems.disposition import flags_from  # noqa: E402
from freight_lineitems.pipeline import assemble, finish_batch, prepare  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402

DET, LIFT, FUEL, PT = ("DETENTION_STORAGE.DRIVER_DETENTION", "ACCESSORIAL.LIFTGATE", "FUEL.SURCHARGE",
                       "PENDING.PURCHASED_TRANSPORTATION")


def result(rec, items):
    out = assemble(prepare(rec), None)
    nums, lis = [], []
    for value, kind, status, codes, label in items:
        nid = next(n["id"] for n in out["facts"]["number_table"]["numbers"] if Decimal(str(n["value"])) == Decimal(value))
        nums.append(N(nid, kind=kind, status=status, codes=codes, ev=label))
        if status == "CLAIMED" and kind in ("CHARGE_AMOUNT", "UNSPECIFIED_AMOUNT", "TAX_AMOUNT"):
            lis.append(L(nid, codes=codes, label=label))
    reading = S(nums, lis)
    out["facts"]["parse_status"], out["facts"]["reading"] = "PASSED_CHECKS", reading
    out["judgment"] = {"flags": flags_from([]), "recommendation": "PASSED_CHECKS", "decisive_flags": [],
                       "diagnostics": [], "return_draft": None}
    out["process"] = {"attempts": [{"attempt_no": 1, "raw_submission": reading, "repair_errors": [], "checks_passed": True,
                                    "response_type": "FIRST", "claim": {"signed_sum": "0"}}],
                      "final": {"attempt_no": 1}, "transcript": {"calls": [], "first_user_message": "u"}}
    return out


def main(path: Path) -> None:
    recs, res = [], []
    C = "CLAIMED"

    def add(text, sid, items, rid, day):
        r = record(text, "0", rid=rid, shipment=sid, invoice="INV-" + sid, pk="PK-" + rid[-2:])
        r = replace(r, carrier="CARRIER-A", row_number=len(recs) + 1, event_date=datetime(2022, 3, day, 10, 0),
                    shipment_amount=Decimal("1000.00"))
        recs.append(r)
        res.append(result(r, items))
    add("DETENTION 2 HRS $150.00 LIFTGATE $75.00", "SYN-1",
        [("2", "QUANTITY", "NONE", [], ""), ("150.00", "CHARGE_AMOUNT", C, [DET], "DETENTION"),
         ("75.00", "CHARGE_AMOUNT", C, [LIFT], "LIFTGATE")], "syn#c01", 1)
    add("REVISED DETENTION 3 HRS $225.00", "SYN-1",
        [("3", "QUANTITY", "NONE", [], ""), ("225.00", "CHARGE_AMOUNT", C, [DET], "DETENTION")], "syn#c02", 2)
    add("FUEL SURCHARGE $40.00 GST $2.00", "SYN-1",
        [("40.00", "CHARGE_AMOUNT", C, [FUEL], "FUEL SURCHARGE"), ("2.00", "TAX_AMOUNT", C, ["TAX.GST"], "GST")],
        "syn#c03", 3)
    add("SURCHARGE $20.00 BALANCE DUE $20.95", "SYN-2",
        [("20.00", "CHARGE_AMOUNT", C, [PT], "SURCHARGE"), ("20.95", "CHARGE_AMOUNT", C, [PT], "SURCHARGE")],
        "syn#c04", 4)
    results, ships = finish_batch(recs, res, prior_history=NO_HISTORY)
    path.unlink(missing_ok=True)
    con = db.connect(path)
    db.write_run(con, "run-synthetic", "synthetic", recs, results, {"model": "none"}, RULES)
    db.write_shipments(con, "run-synthetic", ships)
    con.close()
    print(path, [s["new_total"] for s in ships])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
