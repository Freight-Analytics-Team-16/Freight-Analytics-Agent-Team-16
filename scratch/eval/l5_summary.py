"""Task L5 section 4.5: smoke summary per model (Supplement L5, deviations L5-1..3). No model call.
Per run: format failures, server errors ("general path fails", reported apart), timeouts, screening, repair rounds,
total agreement (Sonnet beside it), seconds. Per model: chosen setting, mean format failure over its three seeds, the
gate (<= 20%), stability (explanations whose counted total is not the same in all three runs; "none" for a format
failure), seconds per explanation (median and p95 pooled over the three runs), p and size_vram == size.
Usage: uv run python scratch/eval/l5_summary.py <short> ...   -> data/interim/eval/l5/summary.json, prints a table
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval")]
import l1_eval as L1  # noqa: E402
from l1_eval import M, T19  # noqa: E402

L5 = ROOT / "data" / "interim" / "eval" / "l5"


def eval_of(short: str, st: str, seed: int) -> dict | None:
    fs = sorted((L5 / "logs").glob(f"eval_*-L1SmokeL5{short}{st}s{seed}-*.json"))
    for f in reversed(fs):
        try:
            return json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
    return None


def totals(run: str) -> dict[str, str]:
    ex, _s, _sent = T19.views(run)
    out = {}
    for k, e in ex.items():
        if L1.format_failure(e) or not e["facts"]["reading"]:
            out[k] = "none"
        else:
            out[k] = str(M.signed_sum(e["facts"]["reading"], e["facts"]["number_table"]))
    return out


def p95(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    return round(s[max(0, -(-95 * len(s) // 100) - 1)], 1)       # nearest rank


def run_row(d: dict) -> dict:
    return {"run": d["run"], "format_failure": d["format_failure"], "server_errors_general_path_fails": d["server_errors"],
            "timeouts": d["timeouts"], "screening": d["screening"], "repair_rounds": d["repair_rounds"],
            "passed_checks": d["passed_checks"], "agree": d["sum_agrees"]["local"], "sonnet": d["sum_agrees"]["sonnet"],
            "comparable": d["sum_agrees"]["comparable"], "sec_median": d["seconds"]["screen_plus_reading_seconds_median"],
            "wall_min": d["wall_minutes"], "settings": d.get("settings")}


def model(short: str) -> dict:
    runs = {f"{st}s{seed}": run_row(d) for st in "ABC" for seed in (7, 11, 13) if (d := eval_of(short, st, seed))}
    ch_f = L5 / f"choice_{short}.json"
    chosen = json.loads(ch_f.read_text())["chosen"] if ch_f.exists() else None
    vr = {}
    for p in (4, 2, 1):
        f = L5 / "logs" / f"vram_{short}_p{p}.json"
        if f.exists():
            try:
                v = json.loads(f.read_text())
            except json.JSONDecodeError:
                continue
            if v.get("all_in_vram"):
                vr = {"p": p, "size": v["size"], "size_vram": v["size_vram"], "all_in_vram": True,
                      "quantization": v.get("quantization"), "capabilities": v.get("capabilities")}
                break
    out = {"model": short, "slots": vr, "runs": runs, "chosen": chosen,
           "server_errors_all_runs": sum(r["server_errors_general_path_fails"] for r in runs.values())}
    three = [runs.get(f"{chosen}s{s}") for s in (7, 11, 13)] if chosen else []
    if chosen and all(three):
        ff = statistics.mean(r["format_failure"] for r in three)
        n = 20
        tots = [totals(r["run"]) for r in three]
        keys = set().union(*tots)
        unstable = sorted(k for k in keys if len({t.get(k, "missing") for t in tots}) > 1)
        secs = []
        for r in three:
            secs += [t["total_s"] for t in L1.timing_of(r["run"]).values() if t.get("total_s") is not None]
        out |= {"chosen_three_seeds": {
            "format_failure_mean": round(ff, 2), "format_failure_pct": round(100 * ff / n, 1), "gate_pass": 100 * ff / n <= 20,
            "server_errors": [r["server_errors_general_path_fails"] for r in three],
            "timeouts": [r["timeouts"] for r in three],
            "agree": [r["agree"] for r in three], "sonnet": three[0]["sonnet"], "comparable": three[0]["comparable"],
            "stability_unstable_of_20": len(unstable),
            "sec_median_pooled": round(statistics.median(secs), 1) if secs else None, "sec_p95_pooled": p95(secs)}}
    return out


def main() -> None:
    res = {s: model(s) for s in sys.argv[1:]}
    L5.mkdir(parents=True, exist_ok=True)
    (L5 / "summary.json").write_text(json.dumps(res, indent=1, default=str))
    for s, m in res.items():
        print(f"== {s}  p={m['slots'].get('p')} in_vram={m['slots'].get('all_in_vram')} chosen={m['chosen']} "
              f"server_errors(all runs)={m['server_errors_all_runs']}")
        for k, r in m["runs"].items():
            print(f"   {k:5} ff {r['format_failure']:2} srv {r['server_errors_general_path_fails']} to {r['timeouts']} "
                  f"agree {r['agree']}/{r['comparable']} (sonnet {r['sonnet']}) passed {r['passed_checks']} "
                  f"repair {r['repair_rounds']['explanations_with_resubmission']}/{r['repair_rounds']['passed_after_resubmission']} "
                  f"screen ff {r['screening']['format_failures']} srv {r['screening']['server_errors']} "
                  f"sec {r['sec_median']} wall {r['wall_min']}")
        if "chosen_three_seeds" in m:
            print("   chosen:", m["chosen_three_seeds"])


if __name__ == "__main__":
    main()
