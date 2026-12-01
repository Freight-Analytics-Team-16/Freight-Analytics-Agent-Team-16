"""Task L1b: summary of the step-4 smoke runs and the step-5 attribution (pre-registration addendum L1b).
Reads data/interim/eval/l1b/logs/eval_*.json. Usage: uv run python scratch/eval/l1b_summary.py [--md]."""
from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "data" / "interim" / "eval" / "l1b" / "logs"
OUT = ROOT / "data" / "interim" / "eval" / "l1b"
PAT = re.compile(r"eval_\d{8}-\d{6}-L1Smoke(?P<m>.+?)(?P<s>S[0-3])s(?P<seed>\d+)-\w{4}\.json$")


def load() -> dict:
    runs = defaultdict(dict)
    for f in sorted(LOG.glob("eval_*.json")):
        m = PAT.search(f.name)
        if not m or f.stat().st_size == 0:
            continue
        d = json.loads(f.read_text())
        full = json.loads((OUT / f"smoke_{d['run']}.json").read_text())
        runs[(m["m"], m["s"])][int(m["seed"])] = d | {"class_rows": full["class_rows"]}
    return runs


def attribution(runs: dict) -> dict:
    """Step 5: each S0 format failure (pooled over seeds) -> harness / format (fixed by S1) / format (not fixed)."""
    out = {}
    for model in sorted({k[0] for k in runs}):
        s0, s1 = runs.get((model, "S0"), {}), runs.get((model, "S1"), {})
        cnt = Counter()
        for seed, d in s0.items():
            s1_fail = {r["record_id"] for r in s1.get(seed, {}).get("class_rows", [])} if seed in s1 else None
            for r in d["class_rows"]:
                if "A1" in r["last_turn"] or "G" in r["last_turn"]:
                    cnt["harness"] += 1
                elif r.get("server_parse_error"):
                    cnt["harness (server could not parse the tool call, HTTP 500)"] += 1
                elif r["last_turn"] == ["H"]:
                    cnt["other (timeout, model error, turn limit)"] += 1
                elif s1_fail is None:
                    cnt["format, S1 not run"] += 1
                elif r["record_id"] not in s1_fail:
                    cnt["format ability, fixed by constrained output"] += 1
                else:
                    cnt["format ability, not fixed by constrained output"] += 1
        out[model] = dict(cnt) | {"S0_failures_pooled": sum(cnt.values()), "S0_explanations_pooled": 20 * len(s0)}
    return out


def main() -> None:
    runs = load()
    rows = []
    for (model, st), seeds in sorted(runs.items()):
        ff = [d["format_failure"] for d in seeds.values()]
        ag = [d["sum_agrees"]["local"] for d in seeds.values()]
        son = [d["sum_agrees"]["sonnet"] for d in seeds.values()]
        sec = [d["seconds"]["screen_plus_reading_seconds_median"] for d in seeds.values()]
        cls = Counter()
        for d in seeds.values():
            cls.update(d["classes_last_turn"])
        rows.append({"model": model, "setting": st, "seeds": sorted(seeds), "format_failures": ff,
                     "format_failure_mean_pct": round(5 * statistics.mean(ff), 1),
                     "first_attempt_valid": [d["first_attempt_schema_valid"] for d in seeds.values()],
                     "classes_last_turn_pooled": dict(sorted(cls.items())),
                     "empty_turns_with_tokens": [d["empty_turns_with_tokens"] for d in seeds.values()],
                     "sum_agrees": ag, "sonnet_sum_agrees": son, "comparable": [d["sum_agrees"]["comparable"] for d in seeds.values()],
                     "sec_median": sec, "model_calls_mean": [d["model_calls_mean"] for d in seeds.values()],
                     "truncated": [d["truncated"] for d in seeds.values()], "model_errors": [d["model_errors"] for d in seeds.values()],
                     "smoke_gate_pass": statistics.mean(ff) <= 4,
                     "settings": next(iter(seeds.values()))["settings"]})
    res = {"rows": rows, "attribution": attribution(runs)}
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, default=str))
    if "--md" in sys.argv:
        print("| model | setting | format failures (seeds) | mean % | first try valid | last-turn classes | totals agree / Sonnet (comparable) | s/explanation median | calls |")
        print("|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            print(f"| {r['model']} | {r['setting']} | {' / '.join(map(str, r['format_failures']))} | {r['format_failure_mean_pct']} | "
                  f"{' / '.join(map(str, r['first_attempt_valid']))} | {r['classes_last_turn_pooled'] or '-'} | "
                  f"{' / '.join(map(str, r['sum_agrees']))} vs {' / '.join(map(str, r['sonnet_sum_agrees']))} ({r['comparable'][0]}) | "
                  f"{' / '.join(map(str, r['sec_median']))} | {' / '.join(map(str, r['model_calls_mean']))} |")
        print()
        print(json.dumps(res["attribution"], indent=1))
    else:
        print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
