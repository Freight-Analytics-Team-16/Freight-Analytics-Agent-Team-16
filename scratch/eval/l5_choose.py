"""Task L5 section 4.5: choose one setting per model from its smoke runs (Supplement L5 rule). No model call.
Fewest mean format failures over seeds 7 and 11; ties: more mean total agreements; ties: shorter mean of the median
seconds per explanation. Prints the chosen letter (A, B or C); the reasons go to data/interim/eval/l5/choice_<short>.json.
Usage: uv run python scratch/eval/l5_choose.py <short>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
L5 = ROOT / "data" / "interim" / "eval" / "l5"


def runs(short: str, st: str, seed: int) -> list[dict]:
    out = []
    for f in sorted((L5 / "logs").glob(f"eval_*-L1SmokeL5{short}{st}s{seed}-*.json")):
        try:
            out.append(json.loads(f.read_text()))
        except json.JSONDecodeError:
            pass
    return out[-1:]


def score(short: str, st: str, secs_key: str) -> dict | None:
    rs = [r for seed in (7, 11) for r in runs(short, st, seed)]
    if len(rs) < 2:
        return None
    mean = lambda xs: sum(xs) / len(xs)
    return {"setting": st, "runs": [r["run"] for r in rs],
            "format_failure_mean": mean([r["format_failure"] for r in rs]),
            "agree_mean": mean([r["sum_agrees"]["local"] for r in rs]),
            "median_seconds_mean": mean([r["seconds"][secs_key] or 1e9 for r in rs]), "seconds_measure": secs_key,
            "server_errors": [r["server_errors"] for r in rs]}


def main() -> None:
    short = sys.argv[1]
    # A run rebuilt after a crash (l1b_recover.py) has lost screening time; then every run of this model is compared on
    # reading seconds, so the tie-break stays like for like.
    allr = [r for st in "ABC" for seed in (7, 11) for r in runs(short, st, seed)]
    key = ("screen_plus_reading_seconds_median" if all(r["seconds"].get("screen_plus_reading_seconds_median") for r in allr)
           else "reading_seconds_median")
    sc = [s for st in "ABC" if (s := score(short, st, key))]
    best = min(sc, key=lambda s: (s["format_failure_mean"], -s["agree_mean"], s["median_seconds_mean"]))
    L5.mkdir(parents=True, exist_ok=True)
    (L5 / f"choice_{short}.json").write_text(json.dumps({"chosen": best["setting"], "scores": sc}, indent=1))
    print(best["setting"])


if __name__ == "__main__":
    main()
