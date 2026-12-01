"""Task 32 section 5: replay the dev run with today's code (stored readings, no model call; the test split is never
opened) and compare every output field with the replay made at the end of task 31 (data/interim/eval/t31/replay_run,
written by scratch/eval/t31_replay_compare.py). Same comparison as task 31 (that script's functions, unchanged); the
new replay goes to data/interim/eval/t32/replay_run/ (git-ignored). Adds how many SHIP.ROLLUP.INCOMPLETE flags the
replay has (its reason changed in task 32 section 2) and the shipment schema versions. Counts only, no text.

  uv run python scratch/eval/t32_replay_compare.py [--base data/interim/eval/t31/replay_run] [--out result.json]
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import t31_replay_compare as T  # noqa: E402

T.OUT = ROOT / "data" / "interim" / "eval" / "t32" / "replay_run"


def main() -> None:
    if "--base" not in sys.argv:
        sys.argv += ["--base", str(ROOT / "data" / "interim" / "eval" / "t31" / "replay_run")]
    T.main()
    ships = [json.loads(x) for x in (T.OUT / "shipments.jsonl").read_text().splitlines() if x.strip()]
    inc = sum(1 for s in ships for f in s["flags"] if f["code"] == "SHIP.ROLLUP.INCOMPLETE")
    inc_targets = sum(len(f.get("targets") or []) for s in ships for f in s["flags"] if f["code"] == "SHIP.ROLLUP.INCOMPLETE")
    print(json.dumps({"incomplete_flags": inc, "incomplete_flag_targets": inc_targets,
                      "schema_versions": dict(Counter(s["schema_version"] for s in ships))}, indent=1))


if __name__ == "__main__":
    main()
