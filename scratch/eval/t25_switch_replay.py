"""Task 25 section 3.1: replay every combination of the three roll-up switches (rules.yaml `rollup`) on the stored
readings, without any model call. Same replay path as tasks 20-23c: confusion.system_view -> pipeline.finish_batch.

Runs: dev devFullT19routed-055d (908 explanations); round-4 public mock = round-3 part mockR3T19routed-4079 and the
round-4 new part 20261115-192714-mockR4newT20-ab8a, scored by t20_r4_eval.event_rows / matrix (readings A and B).

Per combination: explanations and shipments sent to a person, explanations whose 'sent' differs from the defaults,
shipments whose default total differs from the defaults (and the explanations in them), switch-related flag counts,
round-4 TP/FP/FN/TN per part, and round-4 shipment new totals equal to the mock truth.
Also `questions`: the dev counts for the three client questions (task 25 section 2 item 1), defaults only.

Output: data/interim/eval/t25/switch_replay.json (git-ignored; ids and counts, no text). Prints aggregates.
Usage: uv run python scratch/eval/t25_switch_replay.py
"""

from __future__ import annotations

import itertools
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import t19_eval as T19  # noqa: E402
import t20_r4_eval as R4  # noqa: E402

from freight_lineitems.config import RULES  # noqa: E402
from freight_lineitems.rollup import SWITCH_VALUES  # noqa: E402

OUT = ROOT / "data" / "interim" / "eval" / "t25"
DEV, R3, NEW = "devFullT19routed-055d", "mockR3T19routed-4079", "20261115-192714-mockR4newT20-ab8a"
SWITCH_FLAGS = ("SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", "SHIP.ROLLUP.SAME_CHARGE_ADDED", "SHIP.ROLLUP.RATIO_SUPERSEDED",
                "SHIP.ROLLUP.RATIO_FOR_REVIEW", "SHIP.ROLLUP.RATIO_ADDED", "SHIP.ROLLUP.ORDER_TIED", "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS")


def combos() -> list[dict]:
    keys = list(SWITCH_VALUES)
    return [dict(zip(keys, v)) for v in itertools.product(*(SWITCH_VALUES[k] for k in keys))]


def label(c: dict) -> str:
    return f"{c['same_charge_later']}/{'notify' if c['notify_on_supersede'] else 'silent'}/ratio-{c['balance_due_ratio']}"


def one(c: dict) -> dict:
    RULES["rollup"].update(c)
    views = {"dev": T19.views(DEV), "r3": T19.views(R3), "new": T19.views(NEW)}
    out = {}
    for name, (ex, ships, sent) in views.items():
        flag_ships = Counter(f["code"] for s in ships.values() for f in s["flags"] if f["code"] in SWITCH_FLAGS)
        flag_attn = Counter(f["code"] for s in ships.values() for f in s["flags"]
                            if f["code"] in SWITCH_FLAGS and f["severity"] == "attention")
        ship_sent = {k: any(sent[e["expl_id"]] for e in s["explanations"] if e["expl_id"] in sent) for k, s in ships.items()}
        out[name] = {"explanations": len(ex), "shipments": len(ships), "sent": sum(sent.values()),
                     "shipments_sent": sum(ship_sent.values()), "flag_shipments": dict(flag_ships),
                     "flag_shipments_attention": dict(flag_attn),
                     "_sent": sent, "_total": {k: s["default_change"] for k, s in ships.items()},
                     "_members": {k: [e["expl_id"] for e in s["explanations"]] for k, s in ships.items()}}
    rows = R4.event_rows({"r3": (*views["r3"], "mock3#"), "new": (*views["new"], "mock4#")})
    for key in ("A", "B"):
        out[f"r4_{key}"] = {p: {x: R4.matrix([r for r in rows if r["part"] == p], key)[x] for x in ("TP", "FP", "FN", "TN")}
                            for p in ("r3", "new")}
    out["r4_shipments"] = R4.shipments(rows, {"r3": (*views["r3"], "mock3#"), "new": (*views["new"], "mock4#")})
    return out


def questions(base: dict) -> dict:
    """Dev counts for the client questions, under the defaults (shipments and the explanations in them)."""
    ex, ships, _ = T19.views(DEV)
    q = {}
    for name, code, cases in (("a_same_charge_later", "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", None),
                              ("b_ratio_6a", "SHIP.ROLLUP.RATIO_SUPERSEDED", "balance_due_in_one_explanation"),
                              ("b_ratio_6b", "SHIP.ROLLUP.RATIO_SUPERSEDED", "adjacent_explanations")):
        hit = [s for s in ships.values() if any(f["code"] == code and (cases is None or any(
            ev.get("case") == cases for ev in f["evidence"])) for f in s["flags"])]
        q[name] = {"shipments": len(hit), "explanations": sum(len(s["explanations"]) for s in hit),
                   "shipment_keys": sorted(s["shipment_key"] for s in hit)}
    rel = {"ratio_1.03_1.07": set(), "equal": set(), "other": set()}
    for s in ships.values():           # question a by how the later amount relates to the replaced one
        for f in s["flags"]:
            if f["code"] == "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE":
                for ev in f["evidence"]:
                    by = Decimal(ev["by"]["amount"])
                    for r in ev["replaced"]:
                        a = Decimal(r["amount"])
                        k = ("equal" if abs(by - a) <= Decimal("0.005") else "ratio_1.03_1.07"
                             if a > 0 and Decimal("1.03") <= by / a <= Decimal("1.07") else "other")
                        rel[k].add(s["shipment_key"])
    q["a_same_charge_later"]["by_relation_shipments"] = {k: len(v) for k, v in rel.items()}
    b_all = {s["shipment_key"] for s in ships.values() if any(f["code"] == "SHIP.ROLLUP.RATIO_SUPERSEDED" for f in s["flags"])}
    q["b_ratio_all"] = {"shipments": len(b_all), "explanations": sum(len(ships[k]["explanations"]) for k in b_all),
                        "also_in_a": len(b_all & set(q["a_same_charge_later"]["shipment_keys"]))}
    multi = [s for s in ships.values() if len(s["explanations"]) > 1]
    dated = [s for s in multi if len({(e["event_date"] or "")[:10] for e in s["explanations"]}) > 1]
    months = [s for s in multi if len({(e["event_date"] or "")[:7] for e in s["explanations"]}) > 1]
    copies = [e for e in ex.values() if e["facts"].get("n_rows", 1) > 1]
    q["c_spread"] = {"shipments": len(ships), "multi_explanation_shipments": len(multi),
                     "multi_explanations": sum(len(s["explanations"]) for s in multi),
                     "multi_on_different_days": len(dated), "multi_in_different_months": len(months),
                     "explanations_with_repeated_rows": len(copies),
                     "repeated_rows": sum(e["facts"]["n_rows"] - 1 for e in copies),
                     "event_date_range": [min(e["event_date"] or "9" for s in ships.values() for e in s["explanations"])[:10],
                                          max(e["event_date"] or "" for s in ships.values() for e in s["explanations"])[:10]]}
    return q


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    saved = dict(RULES["rollup"])
    try:
        res = {label(c): one(c) for c in combos()}
    finally:
        RULES["rollup"].clear()
        RULES["rollup"].update(saved)
    base = res[label(combos()[0])]
    for name, r in res.items():
        for part in ("dev", "r3", "new"):
            b, x = base[part], r[part]
            flips = [k for k in x["_sent"] if x["_sent"][k] != b["_sent"][k]]
            moved = [k for k in x["_total"] if x["_total"][k] != b["_total"][k]]
            x["sent_differs_from_default"] = len(flips)
            x["sent_differs_detail"] = dict(Counter(f"{b['_sent'][k]}->{x['_sent'][k]}" for k in flips))
            x["shipments_total_differs"] = len(moved)
            x["explanations_in_total_differs"] = sum(len(x["_members"][k]) for k in moved)
            x["_moved_keys"] = moved
    res_q = questions(base)
    full = {"runs": {"dev": DEV, "r3": R3, "new": NEW}, "combos": res, "questions": res_q}
    (OUT / "switch_replay.json").write_text(json.dumps(full, indent=1, default=str))
    for name, r in res.items():
        print(name)
        for part in ("dev", "r3", "new"):
            x = r[part]
            print(f"  {part}: sent {x['sent']}/{x['explanations']} (differs {x['sent_differs_from_default']} {x['sent_differs_detail']}), "
                  f"shipments sent {x['shipments_sent']}/{x['shipments']}, totals differ {x['shipments_total_differs']} shipments "
                  f"/ {x['explanations_in_total_differs']} explanations; flags {x['flag_shipments_attention']}")
        print("  R4 A", r["r4_A"], "\n  R4 B", r["r4_B"])
        print("  R4 shipments", {k: (v["equal"], v["n"]) for k, v in r["r4_shipments"].items()})
    print(json.dumps({k: {x: y for x, y in v.items() if x != "shipment_keys"} for k, v in res_q.items()}, indent=1))


if __name__ == "__main__":
    main()
