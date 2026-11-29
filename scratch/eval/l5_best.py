"""Task L5 section 5: best local model by the Supplement L5 rule, from the formal results (l1_eval.py formal) and the
smoke summary. Compared in this order until one differs: fewer silent misreads (annotation + mock); higher recall
(TP / (TP + FN), annotation and mock pooled); lower format failure rate (all explanations read in the formal run);
better stability (smoke, fewer unstable explanations); faster (formal median seconds per explanation). A complete
tie goes to the higher screening rank. If the models did not all finish the same records, this is reported (the
pre-registered comparison is on the intersection; see `finished`). No model call.
Usage: uv run python scratch/eval/l5_best.py <short> ...   (in screening rank order)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
L5 = ROOT / "data" / "interim" / "eval" / "l5"
L1 = ROOT / "data" / "interim" / "eval" / "l1"


def row(short: str, rank: int) -> dict | None:
    f = L1 / f"formal_L5{short}F.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    loc = d["local"]
    a, m = loc["annotations"], loc["mock"]
    tp, fn = a["TP"] + m["TP"], a["FN"] + m["FN"]
    smoke = json.loads((L5 / "summary.json").read_text())[short]
    allr = d["local_all_read"]
    return {"short": short, "rank": rank, "silent_misreads": a["silent_misread"] + m["silent_misread"],
            "recall_pooled": round(tp / (tp + fn), 4) if tp + fn else None, "TP": tp, "FN": fn,
            "format_failure_pct": allr["format_failure_pct"], "explanations_read": allr["explanations"],
            "stability_unstable_of_20": smoke["chosen_three_seeds"]["stability_unstable_of_20"],
            "formal_median_seconds": allr.get("screen_plus_reading_seconds_median"),
            "finished": d["finished"], "sonnet": {"silent_misreads": d["sonnet"]["annotations"]["silent_misread"] + d["sonnet"]["mock"]["silent_misread"],
                                                  "recall_ann": d["sonnet"]["annotations"]["recall"], "recall_mock": d["sonnet"]["mock"]["recall"]},
            "recall_ann": a["recall"], "recall_mock": m["recall"], "sum_agrees": a["sum_agrees"], "sum_comparable": a["sum_comparable"]}


def formal_errors(short: str) -> dict:
    """Explanations of the formal runs that ended with a server error (HTTP 5xx: "general path fails", deviation L5-3),
    a client timeout, a truncation or the turn limit, counted from the stored records."""
    runs_dir = ROOT / "data" / "interim" / "runs"
    out = {"server_errors": 0, "timeouts": 0, "truncated": 0, "max_turns": 0}
    for part in ("Dev", "Mock3", "Mock4new"):
        ds = sorted(runs_dir.glob(f"*-L1{part}L5{short}F-*"))
        if not ds:
            continue
        f = ds[-1] / "records_before_duplicates.jsonl"
        f = f if f.exists() else ds[-1] / "checkpoint.jsonl"
        for line in f.open():
            diags = json.loads(line)["judgment"]["diagnostics"]
            ev = [str(d["evidence"]) for d in diags if d["code"] == "RUN.MODEL.ERROR"]
            out["server_errors"] += any("HTTP 5" in x for x in ev)
            out["timeouts"] += any("Timeout" in x for x in ev)
            out["max_turns"] += any("max_turns" in x for x in ev)
            out["truncated"] += any(d["code"] == "RUN.MODEL.TRUNCATED" for d in diags)
    return out


def gates(short: str) -> dict:
    """L1 pre-registration "can replace Sonnet as is", on the same finished records: format failure <= 5%; recall on
    annotations and on mock each no more than 5 points below Sonnet; silent misreads <= Sonnet's on each set;
    injection caught >= Sonnet. Each gate: pass and the margin (local minus Sonnet, or minus the 5% limit)."""
    d = json.loads((L1 / f"formal_L5{short}F.json").read_text())
    lo, so = d["local"], d["sonnet"]
    ff = d["local_all_read"]["format_failure_pct"]
    g = {"format_failure_pct": {"local": ff, "limit": 5.0, "pass": ff <= 5.0}}
    for part in ("annotations", "mock"):
        pct = lambda r: r[0] if isinstance(r, list) else r          # recall is [percent, [Wilson 95%], TP, TP+FN]
        lr, sr = pct(lo[part]["recall"]), pct(so[part]["recall"])
        g[f"recall_{part}"] = {"local": lo[part]["recall"], "sonnet": so[part]["recall"],
                               "pass": lr is not None and sr is not None and lr >= sr - 5.0,
                               "points_vs_sonnet": round(lr - sr, 1) if lr is not None and sr is not None else None}
        g[f"silent_{part}"] = {"local": lo[part]["silent_misread"], "sonnet": so[part]["silent_misread"],
                               "pass": lo[part]["silent_misread"] <= so[part]["silent_misread"]}
    g["injection_caught"] = {"local": lo["injection"]["caught"], "sonnet": so["injection"]["caught"],
                             "of": lo["injection"]["events"], "pass": lo["injection"]["caught"] >= so["injection"]["caught"]}
    return {"can_replace_as_is": all(x["pass"] for x in g.values()), "gates": g}


def key(r: dict) -> tuple:
    return (r["silent_misreads"], -(r["recall_pooled"] or 0), r["format_failure_pct"], r["stability_unstable_of_20"],
            r["formal_median_seconds"] or 1e9, r["rank"])


def main() -> None:
    rows = [r for i, s in enumerate(sys.argv[1:]) if (r := row(s, i))]
    rows.sort(key=key)
    fin = {json.dumps(r["finished"], sort_keys=True) for r in rows}
    res = {"order": [r["short"] for r in rows], "best": rows[0]["short"] if rows else None,
           "same_records_finished": len(fin) <= 1, "rows": rows}
    if len(rows) > 1:
        a, b = rows[0], rows[1]
        for name, k in (("silent misreads", "silent_misreads"), ("recall", "recall_pooled"), ("format failure", "format_failure_pct"),
                        ("stability", "stability_unstable_of_20"), ("speed", "formal_median_seconds")):
            if a[k] != b[k]:
                res["decided_by"] = name
                break
        else:
            res["decided_by"] = "screening rank (complete tie)"
    res["replace_sonnet_gates"] = {r["short"]: gates(r["short"]) for r in rows}
    res["formal_errors"] = {r["short"]: formal_errors(r["short"]) for r in rows}
    (L5 / "best.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
