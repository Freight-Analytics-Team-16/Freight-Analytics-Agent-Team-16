"""Task 30 section 11.7: the count check of a whole dev replay (stored readings, today's code, no model call; the
test split is never opened). Writes the replay's outputs to data/interim/eval/t30/replay_run/ (git-ignored) through
pipeline.write_outputs, the function every run uses, and prints only the counts.

  uv run python scratch/eval/t30_replay_counts.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import confusion as C  # noqa: E402

from freight_lineitems import pipeline  # noqa: E402
from freight_lineitems.disposition import flags_from, recommend  # noqa: E402
from freight_lineitems.schemas import Diagnostic  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402

RUN = "20261115-170854-devFullT19routed-055d"
OUT = ROOT / "data" / "interim" / "eval" / "t30" / "replay_run"


def main() -> None:
    ex = C.cv.explanations(RUN)
    recs = C.cv.records_for(ex[0]["facts"]["source"]["source"])
    rows = []
    for e in ex:                                  # as confusion.system_view, keeping the input rows
        rows += [recs[s["record_id"]] for s in e["facts"]["source_rows"]]
        diags = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"]
        fl = flags_from(diags)
        e["judgment"] = {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
    results, ships = pipeline.finish_batch(rows, ex, prior_history=NO_HISTORY)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    counts = pipeline.write_outputs(OUT, "t30-replay", "t30-replay", rows, results, ships, {"model": "replay"}, prior_history=NO_HISTORY, relation_suggestions=None)
    print(json.dumps({k: v for k, v in counts.items()} | {"rows": len(rows)}, indent=1))
    pipeline.assert_counts(counts, "t30-replay")


if __name__ == "__main__":
    main()
