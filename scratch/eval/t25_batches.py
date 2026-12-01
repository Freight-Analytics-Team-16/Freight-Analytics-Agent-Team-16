"""Task 25 section 3.3: simulate several exports by cutting the dev split by Event Date, and roll each export up with
the earlier exports as its history (rollup.ResultsHistory through pipeline.finish_batch prior_history). Stored
readings devFullT19routed-055d, no model call; same replay path as tasks 20-23c (copy flags dropped, finish_batch).

Cuts: explanation Event Dates at the 1/3 and 2/3 quantiles (three exports), and by calendar quarter.
Per cut: explanations and shipments per export, shipments spread over several exports, the SHIP.HISTORY.* flags,
explanations sent to a person, and per spread shipment the sum of its export totals against the single-export total.
Also, single export (no history), the replacement-word flag on dev and on the round-4 mock (both parts).

Output: data/interim/eval/t25/batches.json (git-ignored; ids and counts only). Prints aggregates.
Usage: uv run python scratch/eval/t25_batches.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import compare_variants as cv  # noqa: E402
import confusion as C  # noqa: E402
import t19_eval as T19  # noqa: E402
import t20_r4_eval as R4  # noqa: E402

from freight_lineitems.disposition import flags_from, recommend  # noqa: E402
from freight_lineitems.pipeline import finish_batch  # noqa: E402
from freight_lineitems.rollup import ResultsHistory  # noqa: E402
from freight_lineitems.schemas import Diagnostic  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402

OUT = ROOT / "data" / "interim" / "eval" / "t25"
DEV, R3, NEW = "devFullT19routed-055d", "mockR3T19routed-4079", "20261115-192714-mockR4newT20-ab8a"


def stored(run: str) -> tuple[list[dict], dict]:
    ex = cv.explanations(run)
    recs = cv.records_for(ex[0]["facts"]["source"]["source"])
    for e in ex:
        diags = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"]
        fl = flags_from(diags)
        e["judgment"] = {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
    return ex, recs


def date_of(e: dict) -> str:
    return str(e["facts"]["source"].get("event_date") or "")[:10]


def cut(ex: list[dict], mode: str) -> list[list[dict]]:
    if mode == "tertiles":
        ds = sorted(date_of(e) for e in ex)
        a, b = ds[len(ds) // 3], ds[2 * len(ds) // 3]
        parts = [[e for e in ex if date_of(e) < a], [e for e in ex if a <= date_of(e) < b], [e for e in ex if date_of(e) >= b]]
    else:
        q = lambda d: f"{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}" if d else "none"  # noqa: E731
        keys = sorted({q(date_of(e)) for e in ex})
        parts = [[e for e in ex if q(date_of(e)) == k] for k in keys]
    return [p for p in parts if p]


def run_batches(ex: list[dict], recs: dict, mode: str) -> dict:
    parts = cut(json.loads(json.dumps(ex, default=str)), mode)
    history, out_ships, sent_total, flags = [], {}, 0, Counter()
    per_export = []
    for k, part in enumerate(parts):
        rows = [recs[s["record_id"]] for e in part for s in e["facts"]["source_rows"]]
        h = ResultsHistory(history) if history else None
        res, ships = finish_batch(rows, part, prior_history=h)
        by = {s["shipment_key"]: s for s in ships}
        sent = sum(C.sent(e, by[e["facts"]["source"]["shipment_key"]]) for e in res)
        sent_total += sent
        fl = Counter(f["code"] for s in ships for f in s["flags"] if f["code"].startswith("SHIP.HISTORY."))
        flags += fl
        per_export.append({"export": k + 1, "dates": [min(date_of(e) for e in part), max(date_of(e) for e in part)],
                           "explanations": len(part), "shipments": len(ships), "sent": sent,
                           "history_found": sum(s["prior_history"]["status"] == "FOUND" for s in ships),
                           "history_flags": dict(fl)})
        for s in ships:
            out_ships.setdefault(s["shipment_key"], []).append(s)
        history.append((f"export-{k + 1}", res))
    return {"per_export": per_export, "sent": sent_total, "history_flags": dict(flags), "_ships": out_ships}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ex, recs = stored(DEV)
    _, single_ships = finish_batch([recs[s["record_id"]] for e in json.loads(json.dumps(ex, default=str))
                                    for s in e["facts"]["source_rows"]], json.loads(json.dumps(ex, default=str)), prior_history=NO_HISTORY)
    single = {s["shipment_key"]: s for s in single_ships}
    res = {}
    for mode in ("tertiles", "quarters"):
        r = run_batches(ex, recs, mode)
        spread = {k: v for k, v in r.pop("_ships").items() if len(v) > 1}
        diff = [k for k, v in spread.items()
                if sum(Decimal(s["default_change"]) for s in v) != Decimal(single[k]["default_change"])]
        r["spread_shipments"] = len(spread)
        r["spread_sum_of_export_changes_differs_from_single_export"] = len(diff)
        r["spread_flagged_by_history"] = sum(1 for v in spread.values()
                                             if any(f["code"].startswith("SHIP.HISTORY.") for s in v[1:] for f in s["flags"]))
        netted_eq = netted_n = 0          # the netted other reading against the single-export total
        for k in diff:
            v = spread[k]
            ev = [(i, e) for i, s in enumerate(v) for f in s["flags"] if f["code"].startswith("SHIP.HISTORY.") for e in f["evidence"]]
            if len(ev) != 1:
                continue
            i, e = ev[0]
            netted = sum(Decimal(s["default_change"]) for j, s in enumerate(v) if j != i) + Decimal(e["other_reading_change"])
            netted_n += 1
            netted_eq += abs(netted - Decimal(single[k]["default_change"])) <= Decimal("0.005")
        r["netted_reading_equals_single_export"] = {"k": netted_eq, "n": netted_n}
        res[mode] = r
    # single export: replacement words (dev and round-4 mock), and the round-4 matrices with today's code
    views = {"dev": T19.views(DEV), "r3": T19.views(R3), "new": T19.views(NEW)}
    rw = {p: sum(1 for s in v[1].values() if any(f["code"] == "SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER" for f in s["flags"]))
          for p, v in views.items()}
    rows = R4.event_rows({"r3": (*views["r3"], "mock3#"), "new": (*views["new"], "mock4#")})
    res["single_export"] = {"replacement_without_earlier_shipments": rw,
                            "sent": {p: sum(v[2].values()) for p, v in views.items()},
                            "r4_A": {p: {x: R4.matrix([r for r in rows if r["part"] == p], "A")[x] for x in ("TP", "FP", "FN", "TN")} for p in ("r3", "new")},
                            "r4_B": {p: {x: R4.matrix([r for r in rows if r["part"] == p], "B")[x] for x in ("TP", "FP", "FN", "TN")} for p in ("r3", "new")}}
    (OUT / "batches.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
