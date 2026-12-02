"""Task 49 (audit E-01, recommendation 4; runbook step 3a): before the freeze and before any model call, check that
the annotation pack's number ids are the number table the frozen parser builds today. The OWNER runs it (it reads the
held-out split and the pack's work folder); no session runs it on the real data. No model call.

For every item of the pack (work/pack/items.jsonl, keyed to its claim by work/key.json), the claim's first record is
prepared exactly as `final_check.py pack` prepared it on 2026-11-27 (pipeline.prepare: redaction, then numbers.parse
with no forced span) and its (number id, as written) pairs are compared with the pack's. Before that (task 50, audit
N01) it checks that the pack is not empty, that its item ids are unique and equal to the key's, that no two key items
name the same claim, and that the claims of the pack (counted from the pack's items through the key) and the claims
of the held-out split are the same set, both ways.

What it can and cannot catch: a change of the parser since the pack was made (a drift that would stop the import of
step 6 after the six runs have been paid for) is found here, before the runs. A table the spaced-number step rebuilds
during a run (task 43) cannot be seen here; the import allows exactly those differences (method section 12).

Prints counts and item ids only, never text or numbers. Exit 0 when every item matches; 1 otherwise.

  FL_ALLOW_TEST_SPLIT=1 uv run python scratch/final/check_pack_numbers.py --owner-allows-held-out-split \
      --work data/interim/final/test
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def integrity(items: list[dict], key_items: dict, split_claims: set[str]) -> dict:
    """Task 50 (audit N01): the pack, the key and the held-out split name the same claims, each once. Counted from
    the items actually in the pack (not from the key alone). Returns counts and item ids only (no claim id, no
    text): the item ids of the pack that are there more than once, only in the pack or only in the key; the item
    ids of the key whose claim another key item also names or that is not in the split; how many claims of the
    split no pack item covers. An empty pack is a problem of its own."""
    ids = Counter(it["item_id"] for it in items)
    twice = sorted(i for i, n in ids.items() if n > 1)
    only_pack, only_key = sorted(set(ids) - set(key_items)), sorted(set(key_items) - set(ids))
    expl = Counter(v["explanation"] for v in key_items.values())
    same_claim = sorted(i for i, v in key_items.items() if expl[v["explanation"]] > 1)
    not_in_split = sorted(i for i, v in key_items.items() if v["explanation"] not in split_claims)
    covered = {key_items[i]["explanation"] for i in ids if i in key_items}
    uncovered = len(split_claims - covered)
    return {"pack_is_empty": not items, "items_in_the_pack_more_than_once": twice,
            "items_only_in_the_pack": only_pack, "items_only_in_the_key": only_key,
            "key_items_whose_claim_another_key_item_names": same_claim,
            "key_items_whose_claim_is_not_in_the_split": not_in_split,
            "claims_of_the_split_no_pack_item_covers": uncovered,
            "ok": bool(items) and not (twice or only_pack or only_key or same_claim or not_in_split or uncovered)}


def check(work: Path, owner_allows: bool) -> dict:
    import final_check as F
    from freight_lineitems.pipeline import prepare
    from freight_lineitems.records import group_explanations
    key = json.loads((work / "key.json").read_text())
    if key.get("split") != "test":
        raise SystemExit(f"refused: {work}/key.json is the pack of split {key.get('split')!r}, not the held-out split")
    items = F._pack_items(work)
    groups = {g[0].record_id: g for g in group_explanations(F.load_split("test", owner_allows))}
    first_of = {iid: v["explanation"] for iid, v in key["items"].items()}
    whole = integrity(items, key["items"], set(groups))
    differ, missing = [], []
    for it in items:
        cid = first_of.get(it["item_id"])
        if cid is None or cid not in groups:
            missing.append(it["item_id"])
            continue
        want = [(n["number_id"], n["as_written"]) for n in it["numbers"]]
        have = [(n["number_id"], n["as_written"]) for n in F.numbers_of(prepare(groups[cid][0]))]
        if have != want:
            differ.append(it["item_id"])
    return {"items": len(items), "numbers": sum(len(i["numbers"]) for i in items), "claims_of_the_split":
            len(groups), "items_matching": len(items) - len(differ) - len(missing),
            "items_differing": sorted(set(differ)), "items_whose_claim_is_not_in_the_split": sorted(set(missing)),
            "pack_key_and_split": whole, "ok": not differ and not missing and whole["ok"]}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--owner-allows-held-out-split", action="store_true")
    ap.add_argument("--work", type=Path, required=True, help="the pack's work folder (key.json, pack/items.jsonl)")
    a = ap.parse_args(argv)
    r = check(a.work.resolve(), a.owner_allows_held_out_split)
    print(json.dumps(r, indent=1))
    if not r["ok"]:
        print("pack check FAILED: the parser no longer builds the pack's number tables, or the pack, the key and the "
              "split do not name the same claims once each; do not freeze or run; report the counts above")
        raise SystemExit(1)
    print(f"pack check OK: {r['items']} items, {r['numbers']} numbers, every number id equal to the parser's table; "
          f"pack, key and split name the same {r['claims_of_the_split']} claims once each")


if __name__ == "__main__":
    main()
