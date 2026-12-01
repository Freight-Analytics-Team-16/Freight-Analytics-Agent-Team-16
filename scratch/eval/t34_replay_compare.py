"""Task 34 section 5: replay the dev run with today's code (stored readings, no model call; the test split is never
opened) and compare every output field with the replay at the end of task 32 (data/interim/eval/t32/replay_run).
Same comparison as task 31 (scratch/eval/t31_replay_compare.py, unchanged). Counts only.

  uv run python scratch/eval/t34_replay_compare.py [--out result.json]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import t31_replay_compare as T  # noqa: E402

T.OUT = ROOT / "data" / "interim" / "eval" / "t34" / "replay_run"

if __name__ == "__main__":
    if "--base" not in sys.argv:
        sys.argv += ["--base", str(ROOT / "data" / "interim" / "eval" / "t32" / "replay_run")]
    T.main()
