"""Task 40 verification: the dev split replayed (stored readings, no model call; the test split is never opened) with
the rules of task 40, compared with the same replay made with the code of commit bec14f3.

  uv run python scratch/eval/t38_replay_compare.py --replay-to <folder>      # in a checkout of each commit
  uv run python scratch/eval/t40_replay_compare.py <base folder> <new folder> [--out result.json]

Prints and writes counts only (shipment and claim ids, amounts as numbers; no carrier text):
 - New total: shipments changed, the distribution of the change, and for every changed shipment whether the change
   equals the amounts bec14f3 took out (lines SUPERSEDED or NOT_COUNTED there and COUNTED now);
 - flags by code, severity and review type, on both sides;
 - claims and shipments sent to a person (claims: parse_state PARSED_FLAGGED or NO_READING; shipments:
   recommendation other than PASSED_CHECKS), and which moved;
 - every line bec14f3 voided (VOID entries of its ledger): the flag and the suggestion that now stand for it;
 - the reading part: every field of every claim's facts except the fields the roll-up writes, compared value by value.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

# what the roll-up and the ledger write onto a claim's result (everything else is the reading and its checks)
ROLLUP_FIELDS_OF_A_CLAIM = ("number_handling",)


def load(folder: Path) -> tuple[dict, dict]:
    ships = {s["shipment_key"]: s for s in map(json.loads, (folder / "shipments.jsonl").open())}
    recs = {r["record_id"]: r for r in map(json.loads, (folder / "records.jsonl").open())}
    return ships, recs


def flag_counts(ships: dict, recs: dict) -> dict:
    c = Counter()
    for s in ships.values():
        for f in s["flags"]:
            c[f"{f['code']} | {f['severity']} | {f.get('review_type')}"] += len(f.get("evidence") or [1])
    for r in recs.values():
        for f in r["judgment"]["flags"]:
            c[f"{f['code']} | {f['severity']} | {f.get('review_type')}"] += len(f.get("evidence") or [1])
    return dict(sorted(c.items()))


def bucket(x: Decimal) -> str:
    for lim in (25, 50, 100, 250, 500, 1000, 5000):
        if x <= lim:
            return f"<= {lim}"
    return "> 5000"


def compare(base: Path, new: Path) -> dict:
    bs, br = load(base)
    ns, nr = load(new)
    assert bs.keys() == ns.keys() and br.keys() == nr.keys()
    changed, dist, unexplained = [], Counter(), []
    for k in bs:
        b, n = bs[k], ns[k]
        if b["new_total"] == n["new_total"]:
            continue
        d = Decimal(n["new_total"]) - Decimal(b["new_total"])
        was_out = {ln["line_id"]: Decimal(ln["amount"]) for ln in b["lines"] if ln["status"] != "COUNTED"}
        now_in = {ln["line_id"] for ln in n["lines"] if ln["status"] == "COUNTED"}
        # 6a at bec14f3 could also count the BALANCE DUE amount although the model did not (added_by_code)
        by_code = sum((Decimal(ln["amount"]) for ln in b["lines"] if ln.get("added_by_code") and ln["status"] == "COUNTED"
                       and ln["line_id"] not in now_in), Decimal(0))
        expect = sum((a for lid, a in was_out.items() if lid in now_in), Decimal(0)) - by_code
        changed.append({"shipment": k, "base": b["new_total"], "new": n["new_total"], "change": str(d)})
        dist[bucket(abs(d))] += 1
        if d != expect:
            unexplained.append({"shipment": k, "change": str(d), "amounts_taken_out_at_base": str(expect)})
    # the lines bec14f3 voided
    voids = []
    for k, b in bs.items():
        n = ns[k]
        nline = {ln["line_id"]: ln for ln in n["lines"]}
        for e in b["ledger"]:
            if e.get("action") != "VOID":
                continue
            lid = e["line_id"]
            # a suggestion stands for the voided line when it names that line, or the line that replaced it at base
            # (a suspected duplicate suggests taking the later claim's amount out, not the earlier one)
            by = next((ln.get("replaced_by") for ln in b["lines"] if ln["line_id"] == lid), None)
            sugg = [s for s in n.get("suggestions") or [] if lid in s["removes"] or by in s["removes"]]
            flags = sorted({f["code"] for f in n["flags"] if f.get("review_type") and any(
                lid in json.dumps(ev) for ev in f.get("evidence") or [])})
            voids.append({"shipment": k, "line": lid, "trigger_at_base": e["trigger"], "amount": str(-Decimal(e["amount"])),
                          "status_now": nline[lid]["status"] if lid in nline else "MISSING", "flags_now": flags,
                          "suggestions_now": [{"flag": s["flag"], "strength": s["strength"]} for s in sugg]})
    not_counted = []
    for k, b in bs.items():
        nline = {ln["line_id"]: ln for ln in ns[k]["lines"]}
        for ln in b["lines"]:
            if ln["status"] == "NOT_COUNTED":
                lid = ln["line_id"]
                not_counted.append({"shipment": k, "line": lid, "amount": ln["amount"],
                                    "status_now": nline[lid]["status"] if lid in nline else "MISSING",
                                    "flags_now": sorted({f["code"] for f in ns[k]["flags"] if f.get("review_type") and any(
                                        lid.rsplit(":", 1)[0] in json.dumps(ev) for ev in f.get("evidence") or [])})})
    sent = lambda recs: {d for d, r in recs.items() if r["judgment"].get("parse_state") != "PARSED"}  # noqa: E731
    ship_sent = lambda ships: {k for k, s in ships.items() if s["recommendation"] != "PASSED_CHECKS"}  # noqa: E731
    reading_diff = Counter()
    for d in br:
        fb, fn = br[d]["facts"], nr[d]["facts"]
        for key in fb.keys() | fn.keys():
            if key in ROLLUP_FIELDS_OF_A_CLAIM:
                continue
            if fb.get(key) != fn.get(key):
                reading_diff[key] += 1
        jb, jn = br[d]["judgment"], nr[d]["judgment"]
        for key in ("flags", "recommendation", "diagnostics"):       # the claim's own flags (not the shipment's)
            if jb.get(key) != jn.get(key):
                reading_diff["judgment." + key] += 1
        if br[d].get("process") != nr[d].get("process"):
            reading_diff["process"] += 1
    return {
        "shipments": len(bs), "claims": len(br),
        "new_total": {"shipments_changed": len(changed), "sum_of_changes": str(sum((Decimal(c["change"]) for c in changed), Decimal(0))),
                      "all_changes_positive": all(Decimal(c["change"]) > 0 for c in changed),
                      "distribution_of_abs_change": dict(dist), "not_equal_to_amounts_taken_out_at_base": unexplained,
                      "changed": changed},
        "line_status": {"base": dict(Counter(ln["status"] for s in bs.values() for ln in s["lines"])),
                        "new": dict(Counter(ln["status"] for s in ns.values() for ln in s["lines"]))},
        "flags": {"base": flag_counts(bs, br), "new": flag_counts(ns, nr)},
        "sent_to_a_person": {
            "claims_base": len(sent(br)), "claims_new": len(sent(nr)), "claims_in": sorted(sent(nr) - sent(br)),
            "claims_out": sorted(sent(br) - sent(nr)),
            "shipments_base": len(ship_sent(bs)), "shipments_new": len(ship_sent(ns)),
            "shipments_in": sorted(ship_sent(ns) - ship_sent(bs)), "shipments_out": sorted(ship_sent(bs) - ship_sent(ns))},
        "voids_at_base": {"n": len(voids), "by_trigger": dict(Counter(v["trigger_at_base"] for v in voids)),
                          "now_counted": sum(v["status_now"] == "COUNTED" for v in voids),
                          "with_a_typed_flag_now": sum(bool(v["flags_now"]) for v in voids),
                          "with_a_suggestion_now": sum(bool(v["suggestions_now"]) for v in voids),
                          "by_flag_now": dict(Counter(", ".join(v["flags_now"]) for v in voids)),
                          "by_suggestion_now": dict(Counter(", ".join(sorted(f"{s['flag']} ({s['strength']})" for s in v["suggestions_now"])) or "none" for v in voids)),
                          "without_flag_or_suggestion": [v for v in voids if not v["flags_now"] or not v["suggestions_now"]],
                          "items": voids},
        "not_counted_at_base_rule_6a": not_counted,
        "suggestions_new": {"n": sum(len(s.get("suggestions") or []) for s in ns.values()),
                            "shipments": sum(bool(s.get("suggestions")) for s in ns.values()),
                            "by_flag_and_strength": dict(Counter(f"{x['flag']} ({x['strength']})" for s in ns.values() for x in s.get("suggestions") or []))},
        "reading_part_fields_that_differ": dict(reading_diff),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("base", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    res = compare(a.base, a.new)
    if a.out:
        a.out.write_text(json.dumps(res, indent=1))
    brief = json.loads(json.dumps(res))
    brief["new_total"].pop("changed")
    brief["voids_at_base"].pop("items")
    print(json.dumps(brief, indent=1))


if __name__ == "__main__":
    main()
