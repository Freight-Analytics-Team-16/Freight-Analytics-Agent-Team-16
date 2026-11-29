"""Task 32 section 3: the demo database for the new review page (tasks 29-31) at the meeting of 2026-11-29.

The task-25 demo copy (data/interim/meeting_2026-11-29/demo_dev.sqlite) predates the review fields of task 28 and the
ledger of task 30: on the new page 161 claims and 148 shipments show other flags than a replay with today's code.
It is left as it is (read-only, never rebuilt). This script writes a new file next to it,
data/interim/meeting_2026-11-29/demo_dev_t32.sqlite (git-ignored): the same stored dev run (same 908 claims, 813
shipments; stored readings, no model call, the test split is never opened) replayed with today's code through
pipeline.finish_batch and pipeline.write_outputs, as scratch/eval/t31_replay_compare.py does. Only run.sqlite is kept.

  uv run python scratch/eval/t32_demo_db.py [--out <file>]

Refuses to write to demo_dev.sqlite. Open with (the reviewer's work goes to a separate file under /tmp):
  uv run python -m freight_lineitems.review_app --db <out> --review-db /tmp/demo_t32.review.sqlite
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import confusion as C  # noqa: E402

from freight_lineitems import pipeline  # noqa: E402
from freight_lineitems.disposition import flags_from, recommend  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402
from freight_lineitems.schemas import Diagnostic  # noqa: E402

RUN = "20261115-170854-devFullT19routed-055d"
MEETING = Path.home() / "Projects" / "freight-lineitems" / "data" / "interim" / "meeting_2026-11-29"
OUT = MEETING / "demo_dev_t32.sqlite"
KEEP = MEETING / "demo_dev.sqlite"


def build(out: Path) -> dict:
    if out.resolve() == KEEP.resolve():
        raise SystemExit(f"refused: {KEEP} is the task-25 copy and stays as it is")
    ex = C.cv.explanations(RUN)
    recs = C.cv.records_for(ex[0]["facts"]["source"]["source"])
    rows = []
    for e in ex:                                  # as scratch/eval/t31_replay_compare.py replay()
        rows += [recs[s["record_id"]] for s in e["facts"]["source_rows"]]
        diags = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"]
        fl = flags_from(diags)
        e["judgment"] = {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
    results, ships = pipeline.finish_batch(rows, ex, prior_history=NO_HISTORY)
    run_id = f"{RUN}-demo-t32"
    with tempfile.TemporaryDirectory() as tmp:
        counts = pipeline.write_outputs(Path(tmp), run_id, "demo-t32", rows, results, ships, {"model": "replay"},
                                        prior_history=NO_HISTORY, relation_suggestions=None)
        pipeline.assert_counts(counts, run_id)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(tmp) / "run.sqlite", out)
    return {"run_id": run_id, "claims": counts["claims_stored"], "shipments": counts["shipments_stored"], "out": str(out)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    print(build(ap.parse_args().out))


if __name__ == "__main__":
    main()
