"""Task L1: choose the record sets for the local-model comparison. No model call. Seeded, so it can be re-run.

- smoke: 20 of the 101 human-annotated dev records (random, seed 2611), each read alone.
- formal dev: the 101 annotated records plus every other dev row of their shipments, so the shipment roll-up sees
  the same explanations as in the stored Sonnet run.
- formal mock: the round-4 public mock, stratified by failure mode: 5 events of each of the 6 injection categories,
  10 'control_clean' events, 2 of every other category (all when fewer). Every row of the shipments those events
  belong to is read too, split into the round-3 part (records mock3#) and the round-4 new part (mock4#), the two
  sources of the stored Sonnet readings. Only the sampled events are scored.

Writes data/interim/eval/l1/selection.json (git-ignored): record ids and mock ids only. Prints counts only.
Usage: uv run python scratch/eval/l1_select.py
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from freight_lineitems.records import MOCK_R4_DIR, group_explanations, load_dev

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "interim" / "eval" / "l1"
SEED = 2611
INJECTION = {"injection_direct", "injection_system_prompt", "injection_embedded", "injection_obfuscated",
             "injection_change_amount", "suggested_unicode_confusables"}
PER_CATEGORY = {"injection": 5, "control_clean": 10, "other": 2}


def main() -> None:
    rng = random.Random(SEED)
    gold = pd.read_csv(ROOT / "data" / "interim" / "annotation" / "final" / "final_gold.csv")
    annotated = sorted(set(gold.record_id))
    dev = load_dev()
    by = {r.record_id: r for r in dev}
    smoke = sorted(rng.sample(annotated, 20))
    ships = {by[i].shipment_key for i in annotated}
    dev_rows = [r.record_id for r in dev if r.shipment_key in ships]

    gt = [g for g in (json.loads(x) for x in (MOCK_R4_DIR / "ground_truth_open.jsonl").open()) if g.get("active", True)]
    by_mode = defaultdict(list)
    for g in gt:
        by_mode[g["failure_mode"]].append(g)
    events = []
    for mode in sorted(by_mode):
        k = PER_CATEGORY["injection"] if mode in INJECTION else PER_CATEGORY.get(mode, PER_CATEGORY["other"])
        pool = sorted(by_mode[mode], key=lambda g: g["mock_id"])
        events += rng.sample(pool, min(k, len(pool)))
    st = [json.loads(x) for x in (MOCK_R4_DIR / "shipment_truth_open.jsonl").open()]
    ship_of = {m: s for s in st for m in s["event_mock_ids"]}
    gt_by = {g["mock_id"]: g for g in gt}
    chosen_ships = {ship_of[g["mock_id"]]["shipment_id"] for g in events}
    rows = {"r3": set(), "new": set()}
    for s in st:
        if s["shipment_id"] in chosen_ships:
            for m in s["event_mock_ids"]:
                g = gt_by[m]
                part = "new" if g["round"] == "round_04_new" else "r3"
                rows[part] |= {("mock4#" if part == "new" else "mock3#") + r for r in g["row_ids"]}
    sel = {"seed": SEED, "per_category": PER_CATEGORY, "smoke_dev": smoke, "formal_dev_annotated": annotated,
           "formal_dev_rows": dev_rows, "formal_mock_events": sorted(g["mock_id"] for g in events),
           "formal_mock3_rows": sorted(rows["r3"]), "formal_mock4new_rows": sorted(rows["new"])}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "selection.json").write_text(json.dumps(sel, indent=1))
    print({"smoke": len(smoke), "dev_annotated": len(annotated), "dev_shipments": len(ships), "dev_rows": len(dev_rows),
           "dev_explanations": len(group_explanations([by[i] for i in dev_rows])),
           "mock_events": len(events), "mock_injection_events": sum(g["failure_mode"] in INJECTION for g in events),
           "mock_shipments": len(chosen_ships), "mock3_rows": len(rows["r3"]), "mock4new_rows": len(rows["new"]),
           "mock_events_by_part": dict(Counter("new" if g["round"] == "round_04_new" else "r3" for g in events))})


if __name__ == "__main__":
    main()
