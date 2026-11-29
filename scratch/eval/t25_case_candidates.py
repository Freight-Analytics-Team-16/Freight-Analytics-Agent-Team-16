"""Task 25 section 2 item 2: list dev candidates per case category for the client meeting cards (defaults, stored
readings devFullT19routed-055d, no model call). Redacted text only (facts.text_redacted).
Output: data/interim/meeting_2026-11-29/candidates.json (git-ignored; contains client text).
Usage: uv run python scratch/eval/t25_case_candidates.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import t19_eval as T19  # noqa: E402

OUT = ROOT / "data" / "interim" / "meeting_2026-11-29"
DEV = "devFullT19routed-055d"


def card(s: dict, ex: dict) -> dict:
    exps = []
    for x in s["explanations"]:
        e = ex[x["expl_id"]]
        exps.append({"expl_id": x["expl_id"], "event_date": x["event_date"], "n_rows": x["n_rows"],
                     "text": e["facts"].get("text_redacted"), "recommendation": e["judgment"]["recommendation"],
                     "flags": [f["code"] for f in e["judgment"]["flags"] if f["severity"] != "info"],
                     "carrier": (e["facts"]["source"].get("raw") or {}).get("Carrier")})
    return {"shipment_key": s["shipment_key"], "original": s["original_amount"], "default_change": s["default_change"],
            "new_total": s["new_total"], "recommendation": s["recommendation"],
            "flags": [(f["code"], f["severity"]) for f in s["flags"]],
            "lines": [(ln["explanation"], ln["number_id"], ln["amount"], ln["codes"], ln["label"], ln["status"]) for ln in s["lines"]],
            "other_readings": s["other_readings"], "explanations": exps}


def main() -> None:
    ex, ships, sent = T19.views(DEV)
    S = list(ships.values())
    has = lambda s, c: any(f["code"] == c for f in s["flags"])  # noqa: E731
    expl_has = lambda s, c: any(c in [f["code"] for f in ex[x["expl_id"]]["judgment"]["flags"]] for x in s["explanations"])  # noqa: E731
    size = lambda s: sum(len(ex[x["expl_id"]]["facts"].get("text_redacted") or "") for x in s["explanations"])  # noqa: E731
    cats = {
        "a_same_charge": [s for s in S if has(s, "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE")],
        "b_ratio_in_one": [s for s in S if any(f["code"] == "SHIP.ROLLUP.RATIO_SUPERSEDED" and any(
            v.get("case") == "balance_due_in_one_explanation" for v in f["evidence"]) for f in s["flags"])],
        "b_ratio_adjacent": [s for s in S if any(f["code"] == "SHIP.ROLLUP.RATIO_SUPERSEDED" and any(
            v.get("case") == "adjacent_explanations" for v in f["evidence"]) for f in s["flags"])],
        "c_months_apart": [s for s in S if len(s["explanations"]) > 1 and len({(x["event_date"] or "")[:7] for x in s["explanations"]}) > 1],
        "c_repeated_rows": [s for s in S if any(x["n_rows"] > 1 for x in s["explanations"])],
        "bd_unresolved": [s for s in S if has(s, "SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED")],
        "amount_unnamed": [s for s in S if expl_has(s, "ITEM.AMOUNT.UNNAMED") or any(
            f["code"] == "SHIP.ROLLUP.RELATION_UNDECIDED" and any(any(y.get("why") == "no charge name" for y in v["earlier"]) for v in f["evidence"]) for f in s["flags"])],
    }
    out = {k: {"n": len(v), "cands": [card(s, ex) for s in sorted(v, key=size)[:8]]} for k, v in cats.items()}
    (OUT / "candidates.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    print({k: v["n"] for k, v in out.items()})


if __name__ == "__main__":
    main()
