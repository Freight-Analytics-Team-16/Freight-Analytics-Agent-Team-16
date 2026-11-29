"""Task 25 section 2 item 3: a demo copy of the stored dev run database for the meeting, with the shipment results the
current code computes from the stored readings (the stored run predates the shipment_result table). No model call;
the original run database is not touched; the review page is not changed.

Copies data/interim/runs/<devFullT19routed-055d>/run.sqlite to data/interim/meeting_2026-11-29/demo_dev.sqlite
(git-ignored), adds the missing tables (db.ddl, CREATE TABLE IF NOT EXISTS) and writes one shipment_result row per
shipment (pipeline.finish_batch via confusion.system_view, the replay path of tasks 20-23c).
Open with: uv run python -m freight_lineitems.review_app --db data/interim/meeting_2026-11-29/demo_dev.sqlite (task 30: review_ui is archived)
Usage: uv run python scratch/eval/t25_demo_db.py
"""

from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import confusion as C  # noqa: E402

from freight_lineitems import db  # noqa: E402
from freight_lineitems.config import RUNS_DIR  # noqa: E402

RUN = "20261115-170854-devFullT19routed-055d"
OUT = ROOT / "data" / "interim" / "meeting_2026-11-29" / "demo_dev.sqlite"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(RUNS_DIR / RUN / "run.sqlite", OUT)
    _, ships = C.system_view(RUN)
    con = sqlite3.connect(OUT)
    for stmt in db.ddl():
        con.execute(stmt)
    run_ids = [r[0] for r in con.execute("SELECT DISTINCT run_id FROM pipeline_run")]
    if len(run_ids) != 1:
        sys.exit(f"expected one run in the copy, found {run_ids}")
    con.execute("DELETE FROM shipment_result")
    con.execute("DELETE FROM shipment_line")
    db.write_shipments(con, run_ids[0], list(ships.values()))
    n = con.execute("SELECT count(*) FROM shipment_result").fetchone()[0]
    con.close()
    print(f"{n} shipment results -> {OUT}")


if __name__ == "__main__":
    main()
