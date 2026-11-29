"""Task 29 section 5: checks of the rebuilt review page on the dev run database. No model call; the test split is
never opened. Prints aggregates only (counts, no row text, no amounts of single claims).

  uv run python scratch/ui/t29_check.py --db <path to demo_dev.sqlite> [--out result.json]

1 pipeline files unchanged (git diff heads/mvp-v1...HEAD; a tag named mvp-v1 also exists); 2 counts: shipments, claims, the six review types (flags and
claims), every shipment's original / change / new total served by the page vs stored, and the rebuilt roll-up inputs
vs stored; 5 a review session on a throwaway review file, then the review file deleted: the run database's bytes
and every table unchanged; 6 every table exported vs shown, and no export column outside the page's columns.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from freight_lineitems import review_views as V
from freight_lineitems.review_app import App

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_FILES = ["src/freight_lineitems/pipeline.py", "src/freight_lineitems/agent.py", "src/freight_lineitems/checks.py",
                  "src/freight_lineitems/reading_checks.py", "src/freight_lineitems/rollup.py",
                  "src/freight_lineitems/disposition.py", "src/freight_lineitems/flag_types.py", "config/rules.yaml",
                  "config/flag_types.yaml", "skill/", "src/freight_lineitems/skilltext.py"]
TYPES = ("NO_READING", "SUSPECTED_MALICIOUS", "MODEL_UNSURE", "TWO_READINGS", "MISSING", "INCONSISTENT")
EXPECTED_FLAGS = {"NO_READING": 4, "SUSPECTED_MALICIOUS": 0, "MODEL_UNSURE": 84, "TWO_READINGS": 148, "MISSING": 42,
                  "INCONSISTENT": 17}


def dump(path: Path) -> dict:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = {t: hashlib.sha256(json.dumps(con.execute(f'SELECT * FROM "{t}" ORDER BY rowid').fetchall(),
                                        default=str).encode()).hexdigest()
           for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    res: dict = {}
    # 1
    diff = subprocess.run(["git", "diff", "--stat", "heads/mvp-v1...HEAD", "--", *PIPELINE_FILES], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    res["1_pipeline_files_changed"] = diff or "none"
    # 2 and 5 on a throwaway review file
    file_sha, tables = hashlib.sha256(a.db.read_bytes()).hexdigest(), dump(a.db)
    tmp = Path(tempfile.mkdtemp()) / "check.review.sqlite"
    app = App(a.db, tmp, "check")
    ctx = app.ctx()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    flag_counts = Counter(r[0] for r in con.execute(
        "SELECT review_type FROM flag WHERE run_id = ? AND review_type IS NOT NULL", (app.data.run_id,)))
    for (r,) in con.execute("SELECT result FROM shipment_result WHERE run_id = ?", (app.data.run_id,)):
        flag_counts.update(f["review_type"] for f in json.loads(r)["flags"] if f.get("review_type"))
    con.close()
    chips = {c["key"]: c["count"] for c in V.table(ctx, "claims")["chips"]}
    filt = {t: V.table(ctx, "claims", ftype=t)["shown"] for t in TYPES}
    res["2_counts"] = {
        "shipments": len(app.data.shipments), "claims": len(app.data.claims),
        "flags_by_type": {t: flag_counts.get(t, 0) for t in TYPES},
        "flags_match_task28": {t: flag_counts.get(t, 0) for t in TYPES} == EXPECTED_FLAGS,
        "claims_with_type_in_filter": filt, "chips_equal_filter": chips == filt,
        "parse_status": dict(Counter(c.status for c in app.data.claims.values())),
    }
    t = V.table(ctx, "shipments")
    keys = [c["key"] for c in t["cols"]]
    shown = {r["id"]: {k: r["cells"][keys.index(k)]["t"] for k in ("original", "change", "total")} for r in t["rows"]}
    n_diff = 0
    for gid, sh in app.data.shipments.items():
        s = sh.stored
        exp = {"original": V.money(Decimal(s["original_amount"])), "change": V.money(Decimal(s["default_change"])),
               "total": V.money(Decimal(s["new_total"]))}
        n_diff += shown[gid] != exp
    res["2_totals_vs_stored"] = {"compared": len(shown), "different": n_diff,
                                 "rebuilt_rollup_inputs": app.data.rollup_inputs_match() | {"keys": "omitted"}}
    # 6: every table exported vs shown (no filter, and one filtered and sorted view each)
    exp_res = {}
    views = {"shipments": [{}, {"tab": "flag", "sort": "total", "direction": -1}],
             "claims": [{}, {"ftype": "MODEL_UNSURE", "sort": "counted", "direction": -1}],
             "carriers": [{}], "orders": [{}, {"sort": "bill", "direction": -1}]}
    for name, kws in views.items():
        for kw in kws:
            tt = V.table(ctx, name, **kw)
            ws = load_workbook(io.BytesIO(V.export_xlsx(tt))).active
            rows = list(ws.iter_rows(values_only=True))
            ok = list(rows[0]) == [c["label"] for c in tt["cols"]] and len(rows) - 1 == len(tt["rows"])
            bad = 0
            for xr, pr in zip(rows[1:], tt["rows"]):
                for x, cell in zip(xr, pr["cells"]):
                    if isinstance(x, (int, float)):
                        bad += Decimal(cell["t"].replace(",", "")) != Decimal(str(x))
                    else:
                        bad += (x or "").lstrip("'") != cell["t"].lstrip("'")
            exp_res[f"{name} {json.dumps(kw)}"] = {"rows": len(tt["rows"]), "header_and_count_equal": ok,
                                                   "cells_different": bad}
    res["6_export"] = exp_res
    # 5: a short session, then the review file deleted
    app.start(25)
    q = app.store.queue()
    for k, x in enumerate(q[:3]):
        app.open(x["dispute_id"], "batch")
        app.decide(x["dispute_id"], {"action": ("accept", "hold", "accept")[k], "mode": "batch"})
    res["5_session"] = {"queue": len(q), "parts": dict(Counter(x["reason"] for x in q)),
                        "log_actions": [e["action"] for e in app.store.log()],
                        "same_queue_again": None}
    other = App(a.db, tmp.with_name("again.review.sqlite"), "check")
    other.store.start(25)
    res["5_session"]["same_queue_again"] = other.store.queue() == q
    other.store.close()
    app.store.close()
    tmp.unlink()
    tmp.with_name("again.review.sqlite").unlink()
    res["5_after_delete"] = {"file_bytes_unchanged": hashlib.sha256(a.db.read_bytes()).hexdigest() == file_sha,
                             "tables_unchanged": dump(a.db) == tables}
    text = json.dumps(res, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text)


if __name__ == "__main__":
    sys.exit(main())
