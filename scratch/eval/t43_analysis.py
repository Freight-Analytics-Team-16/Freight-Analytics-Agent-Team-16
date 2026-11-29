"""Task 43 section 4: the numbers of the report, from the reruns and replays of scratch/eval/t43_spaced_rerun.py.

  uv run python scratch/eval/t43_analysis.py

Reads data/interim/eval/t43/ (git-ignored) and the dev annotations (data/interim/annotation/final/final_gold.csv, the
dev split only). Writes data/interim/eval/t43/analysis.json (counts) and data/interim/eval/t43/check_lists.json (the
places with their context, for the by-hand check; git-ignored). Prints counts only.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval")]
T43 = ROOT / "data" / "interim" / "eval" / "t43"
GOLD = ROOT / "data" / "interim" / "annotation" / "final" / "final_gold.csv"
SEND = "HUMAN_REVIEW"


def jl(p: Path) -> dict:
    return {json.loads(x)["record_id"]: json.loads(x) for x in p.read_text().splitlines() if x.strip()}


def two(r: dict) -> set[str]:
    return {f["code"] for f in r["judgment"]["flags"] if f.get("review_type") == "TWO_READINGS"}


def counted(r: dict) -> dict[str, str]:
    """number id -> value of every counted number of the final reading (number table values)."""
    from freight_lineitems.claim import counted_ids
    vals = {n["id"]: n["value"] for n in r["facts"]["number_table"]["numbers"]}
    return {i: vals.get(i) for i in sorted(counted_ids(r["facts"].get("reading")))}


def total(r: dict) -> str | None:
    return (r["facts"].get("claim") or {}).get("signed_sum")


def context(r: dict, d: dict, k: int = 45) -> str:
    t, (a, b) = r["facts"]["text_redacted"], d["span"]
    return t[max(0, a - k):a] + "[[" + t[a:b] + "]]" + t[b:b + k]


def place_rows(results: dict) -> list[dict]:
    rows = []
    for rid, r in results.items():
        for d in r["facts"]["spaced_numbers"]:
            rows.append({"record_id": rid, "place": d["id"], "raw": d["raw"], "category": d["category"],
                         "not_money_kind": d["not_money_kind"],
                         "parts": [(p["text"], p["role"]) for p in d["parts"] or []],
                         "parser_number_ids": d["parser_number_ids"], "number_ids": d["number_ids"],
                         "changes_the_table": changes_table(d), "evidence": d["evidence_phrase"], "reason": d["reason"],
                         "context": context(r, d)})
    return rows


def changes_table(d: dict) -> bool:
    """Whether the decision builds a different number table from the parser's (a join of neighbouring tokens, a split
    of a joined token, a decimal point)."""
    from freight_lineitems.spaced import DECIMAL, JOINS, SPLITS
    if d["category"] in SPLITS:
        return [p["text"] for p in d["parts"]] != [d["raw"]] and len(d["parser_number_ids"]) != len(d["parts"])
    if d["category"] in JOINS:
        return len(d["parser_number_ids"]) > 1 or d["category"] == DECIMAL
    return False


def gold_rows() -> dict[tuple[str, str], dict]:
    with GOLD.open() as f:
        return {(r["record_id"], r["number_id"]): r for r in csv.DictReader(f)}


def group_metrics(results: dict, base: dict | None) -> dict:
    """Per group run: categories, the undecided share, flags, and (with a base) amounts that changed."""
    rows = place_rows(results)
    cats = Counter(str(x["category"]) for x in rows)
    nm = Counter(str(x["not_money_kind"]) for x in rows if x["category"] == "NOT_MONEY")
    undecided = sum(x["category"] in (None, "UNDECIDED") for x in rows)
    out = {"claims": len(results), "places": len(rows), "categories": dict(cats), "not_money_kinds": dict(nm),
           "to_a_person_because_of_the_step": undecided,
           "to_a_person_share": round(undecided / len(rows), 4) if rows else None,
           "decisions_that_change_the_table": sum(x["changes_the_table"] for x in rows),
           "space_flags": dict(Counter(c for r in results.values() for c in two(r) if c.startswith("NUM.SPACE"))),
           "claims_sent_to_a_person": sum(r["judgment"]["recommendation"] == SEND for r in results.values()),
           "readings_called": sum((r["process"].get("t43_reading") == "called") for r in results.values()),
           "format_failures": sum(r["process"].get("t43_format_failures", 0) for r in results.values()),
           "step_calls": Counter(r["process"]["spaced_step"]["n_calls"] for r in results.values())}
    out["step_calls"] = dict(out["step_calls"])
    if base is not None:
        changed, silent = [], []
        for rid, r in results.items():
            b = base.get(rid)
            if b is None:
                continue
            if total(b) != total(r) or counted(b) != counted(r):
                row = {"record_id": rid, "base_total": total(b), "new_total": total(r), "base_counted": counted(b),
                       "new_counted": counted(r), "base_rec": b["judgment"]["recommendation"],
                       "new_rec": r["judgment"]["recommendation"], "new_flags": sorted(
                           f["code"] for f in r["judgment"]["flags"] if f["severity"] in ("attention", "return"))}
                changed.append(row)
                if r["judgment"]["recommendation"] != SEND:
                    silent.append(row)
        out["claims_whose_counted_amounts_changed"] = len(changed)
        out["of_which_not_sent_to_a_person"] = len(silent)
        out["_changed"] = changed
    return out


def replay_diff(base: dict, new: dict, places: set[str]) -> dict:
    """Non-place claims: the reading and every field compared; place claims: what changed."""
    def strip(r):
        return json.dumps({k: v for k, v in r.items()}, sort_keys=True, default=str)
    other = [rid for rid in base if rid not in places]
    diff_other = [rid for rid in other if strip(base[rid]) != strip(new[rid])]
    read_other = [rid for rid in other if json.dumps(base[rid]["facts"]["reading"], sort_keys=True) !=
                  json.dumps(new[rid]["facts"]["reading"], sort_keys=True)]
    b2 = sum(bool(two(base[r])) for r in base)
    n2 = sum(bool(two(new[r])) for r in new)
    return {"claims": len(base), "claims_without_places": len(other),
            "claims_without_places_any_field_different": len(diff_other),
            "claims_without_places_reading_different": len(read_other),
            "claims_with_places": len(places),
            "two_readings_claims_base": b2, "two_readings_claims_new": n2,
            "space_merged_flag_claims_base": sum("NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM" in two(base[r]) for r in base),
            "space_flag_claims_new": sum(any(c.startswith("NUM.SPACE") for c in two(new[r])) for r in new),
            "sent_to_a_person_base": sum(base[r]["judgment"]["recommendation"] == SEND for r in base),
            "sent_to_a_person_new": sum(new[r]["judgment"]["recommendation"] == SEND for r in new),
            "recommendation_changed": sorted(r for r in base if base[r]["judgment"]["recommendation"] !=
                                             new[r]["judgment"]["recommendation"])}


def ship_diff(base_dir: Path, new_dir: Path) -> dict:
    def load(d):
        return {json.loads(x)["shipment_key"]: json.loads(x) for x in (d / "shipments.jsonl").read_text().splitlines() if x.strip()}
    a, b = load(base_dir), load(new_dir)
    keys = [k for k in a if json.dumps(a[k], sort_keys=True, default=str) != json.dumps(b[k], sort_keys=True, default=str)]
    return {"shipments": len(a), "shipments_any_field_different": len(keys), "_keys": keys}


MAIN_RUNS = ROOT.parents[1] / "data" / "interim" / "runs" if (ROOT.parent.name == ".worktrees") else ROOT / "data" / "interim" / "runs"
MOCK_BASE = {"mock3": "20261115-170854-mockR3T19routed-4079", "mock4new": "20261115-192714-mockR4newT20-ab8a"}


def mock_truth() -> dict:
    out = {}
    for f in ("mock_public_r3", "mock_public_r4"):
        for x in (ROOT / "data" / "external" / f / "ground_truth_open.jsonl").read_text().splitlines():
            g = json.loads(x)
            for rid in g["row_ids"]:
                out.setdefault(rid, g["claim"]["current_claim_total"])
    return out


def stored_base(run: str, ids: set[str]) -> dict:
    """A stored run's results for `ids` with today's flags on their stored diagnostics (as the dev replay does)."""
    from freight_lineitems.disposition import flags_from, recommend
    from freight_lineitems.schemas import Diagnostic
    out = {}
    for x in (MAIN_RUNS / run / "records.jsonl").read_text().splitlines():
        e = json.loads(x)
        if e["record_id"] in ids:
            fl = flags_from([Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"])
            e["judgment"] = {**e["judgment"], "flags": fl, **recommend(fl)}
            out[e["record_id"]] = e
    return out


def against_truth(results: dict, truth: dict) -> dict:
    """Mock: total equal to the ground truth, and wrong totals that no person is asked to look at."""
    rows = []
    for rid, r in results.items():
        want, got = truth[rid.split("#", 1)[1]], total(r)
        ok = got is not None and abs(Decimal(str(got)) - Decimal(str(want))) < Decimal("0.005")
        rows.append({"record_id": rid, "truth": want, "total": got, "ok": ok, "rec": r["judgment"]["recommendation"],
                     "categories": [d["category"] for d in (r["facts"].get("spaced_numbers") or [])]})
    return {"claims": len(rows), "total_equals_truth": sum(x["ok"] for x in rows),
            "wrong_and_not_sent_to_a_person": sum((not x["ok"]) and x["rec"] != SEND for x in rows), "_rows": rows}


def main() -> None:
    gold = gold_rows()
    res: dict = {}
    lists: dict = {}
    base_replay = jl(T43 / "replay_base" / "records.jsonl")
    new_replay = jl(T43 / "replay_new" / "records.jsonl")
    for tag in ("sonnet_dev_final", "sonnet_dev_sample", "sonnet_dev_step_final", "sonnet_mock3_step", "sonnet_mock3", "sonnet_mock4new", "local_dev", "local_mock3", "local_mock4new"):
        p = T43 / tag / "results.jsonl"
        if not p.exists():
            continue
        r = jl(p)
        if tag.endswith("_step") or tag.endswith("_step_final"):
            base = None                                   # the step only, no reading
        elif "_dev" in tag:
            base = base_replay                            # the stored dev readings (bec14f3 replay)
        elif tag.startswith("local"):
            base = jl(T43 / f"sonnet_{tag.split('_', 1)[1]}" / "results.jsonl")   # the Sonnet rerun of the same claims
        else:
            base = None
        m = group_metrics(r, base)
        lists[tag] = {"places": place_rows(r), "changed_amounts": m.pop("_changed", [])}
        res[tag] = m
    # dev annotations: every annotated number inside a place, against the category
    ann = []
    for x in lists["sonnet_dev_final"]["places"]:
        for nid in x["parser_number_ids"]:
            g = gold.get((x["record_id"], nid))
            if g:
                ann.append({"record_id": x["record_id"], "number_id": nid, "raw": g["number_raw"], "gold_what": g["what"],
                            "gold_claim": g["claim"], "category": x["category"], "not_money_kind": x["not_money_kind"]})
    agree = sum((a["category"] == "NOT_MONEY") == (a["gold_what"] != "MONEY") for a in ann)
    res["annotations_dev"] = {"annotated_numbers_in_places": len(ann), "money_or_not_agrees": agree,
                              "by_gold_what_and_category": dict(Counter(f"{a['gold_what']} / {a['category']}" for a in ann))}
    lists["annotations_dev"] = ann
    # mock: before (stored Sonnet runs of bec14f3's reading code, today's flags) and after, against the ground truth
    truth = mock_truth()
    res["mock_truth"] = {}
    for s in ("mock3", "mock4new"):
        after = jl(T43 / f"sonnet_{s}" / "results.jsonl")
        groups = {"sonnet_before": stored_base(MOCK_BASE[s], set(after)), "sonnet_after": after}
        if (T43 / f"sonnet_{s}_step").exists():
            groups["sonnet_step_final_skill"] = jl(T43 / f"sonnet_{s}_step" / "results.jsonl")
        if (T43 / "local_before" / f"local_before_{s}.jsonl").exists():
            groups["local_before"] = jl(T43 / "local_before" / f"local_before_{s}.jsonl")
        groups["local_after"] = jl(T43 / f"local_{s}" / "results.jsonl")
        for g, r in groups.items():
            if g == "sonnet_step_final_skill":
                res["mock_truth"][f"{s}/{g}"] = {"categories": dict(Counter(str(d["category"]) for x in r.values()
                                                                             for d in x["facts"]["spaced_numbers"]))}
                continue
            m = against_truth(r, truth)
            lists[f"truth_{s}_{g}"] = m.pop("_rows")
            res["mock_truth"][f"{s}/{g}"] = m
    if (T43 / "local_before" / "local_before_dev.jsonl").exists():
        lb = jl(T43 / "local_before" / "local_before_dev.jsonl")
        la = jl(T43 / "local_dev" / "results.jsonl")
        bad_before = [r for r in lb if (total(lb[r]) != total(base_replay[r])) and lb[r]["judgment"]["recommendation"] != SEND]
        bad_after = [r for r in la if (total(la[r]) != total(base_replay[r])) and la[r]["judgment"]["recommendation"] != SEND]
        res["local_dev_vs_stored_sonnet"] = {
            "claims": len(la), "before_total_differs_not_sent": len(bad_before), "after_total_differs_not_sent": len(bad_after),
            "new_ones": sorted(set(bad_after) - set(bad_before)),
            "sent_to_a_person_before": sum(lb[r]["judgment"]["recommendation"] == SEND for r in lb),
            "sent_to_a_person_after": sum(la[r]["judgment"]["recommendation"] == SEND for r in la)}
    places = set(jl(T43 / "sonnet_dev_final" / "results.jsonl"))
    res["replay_dev"] = replay_diff(base_replay, new_replay, places)
    sd = ship_diff(T43 / "replay_base", T43 / "replay_new")
    lists["shipments_changed"] = sd.pop("_keys")
    res["replay_dev"]["shipments"] = sd
    (T43 / "analysis.json").write_text(json.dumps(res, indent=1, default=str))
    (T43 / "check_lists.json").write_text(json.dumps(lists, indent=1, default=str, ensure_ascii=False))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
