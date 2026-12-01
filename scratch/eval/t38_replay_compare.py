"""Task 38 verification: the sonnet group replayed on the dev split (stored readings, no model call; the test split is
never opened) with today's code, compared with the same replay made with the code of commit 32bc9b9 (this script,
run in a checkout of that commit). Same machinery as task 31 (scratch/eval/t31_replay_compare.py): every stored
explanation result is marked as the sonnet group marks it in run_batch (run_groups.mark, reading model
claude-sonnet-5-5), then pipeline.finish_batch and pipeline.write_outputs with the sonnet model settings.

  uv run python scratch/eval/t38_replay_compare.py --replay-to <folder>                  # make a replay
  uv run python scratch/eval/t38_replay_compare.py --compare <base folder> <new folder> [--out result.json]

The comparison: records.jsonl and shipments.jsonl value by value (task-31 walk: fields that differ, fields only in
one side), every SQLite table row by row and column by column, and the exports byte for byte. Counts only.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import t31_replay_compare as T  # noqa: E402

SONNET = "claude-sonnet-5-5"


def replay_to(out: Path) -> dict:
    from freight_lineitems import pipeline, run_groups
    from freight_lineitems.disposition import flags_from, recommend
    from freight_lineitems.history_sources import NO_HISTORY
    from freight_lineitems.schemas import Diagnostic
    ex = T.C.cv.explanations(T.RUN)
    recs = T.C.cv.records_for(ex[0]["facts"]["source"]["source"])
    rows = []
    for e in ex:                                  # as t31_replay_compare.replay
        rows += [recs[s["record_id"]] for s in e["facts"]["source_rows"]]
        diags = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"]
        fl = flags_from(diags)
        e["judgment"] = {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
        run_groups.mark(e, "sonnet", SONNET)      # as run_batch(group="sonnet") does, before finish_batch
    results, ships = pipeline.finish_batch(rows, ex, prior_history=NO_HISTORY)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    counts = pipeline.write_outputs(out, "t38-replay", "t38-replay", rows, results, ships, {"model": SONNET},
                                    prior_history=NO_HISTORY, relation_suggestions=None)
    pipeline.assert_counts(counts, "t38-replay")
    return counts


def sqlite_diff(a: Path, b: Path) -> dict:
    ca = sqlite3.connect(f"file:{a}?mode=ro", uri=True)
    cb = sqlite3.connect(f"file:{b}?mode=ro", uri=True)
    q = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ta, tb = [r[0] for r in ca.execute(q)], [r[0] for r in cb.execute(q)]
    out = {"tables_only_base": sorted(set(ta) - set(tb)), "tables_only_new": sorted(set(tb) - set(ta)), "tables": {}}
    for t in sorted(set(ta) & set(tb)):
        cols_a = [r[1] for r in ca.execute(f"PRAGMA table_info({t})")]
        cols_b = [r[1] for r in cb.execute(f"PRAGMA table_info({t})")]
        common = [c for c in cols_a if c in cols_b]
        sel = ", ".join(f'"{c}"' for c in common)
        ra = ca.execute(f"SELECT {sel} FROM {t} ORDER BY rowid").fetchall()
        rb = cb.execute(f"SELECT {sel} FROM {t} ORDER BY rowid").fetchall()
        diff = Counter()
        for x, y in zip(ra, rb):
            for c, u, v in zip(common, x, y):
                if u != v and c not in ("started_at", "created_at", "run_id", "parse_run_id", "attempt_id",
                                        "first_attempt_id", "final_attempt_id", "statement_id"):
                    diff[c] += 1
        out["tables"][t] = {"rows_base": len(ra), "rows_new": len(rb), "changed_columns": dict(diff),
                            "columns_only_base": [c for c in cols_a if c not in cols_b],
                            "columns_only_new": [c for c in cols_b if c not in cols_a]}
    return out


def compare(base: Path, new: Path) -> dict:
    return {
        "records": T.compare_jsonl(base / "records.jsonl", new / "records.jsonl", "record_id"),
        "shipments": T.compare_jsonl(base / "shipments.jsonl", new / "shipments.jsonl", "shipment_key"),
        "flag_reason_changed_by_code": T.flag_reason_changes(base, new),
        "sqlite": sqlite_diff(base / "run.sqlite", new / "run.sqlite"),
        "exports_identical": {n: (base / n).read_bytes() == (new / n).read_bytes()
                              for n in ("export_facts.json", "export_review.json", "shipment_table.csv",
                                        "shipment_table.json")},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--replay-to", type=Path)
    ap.add_argument("--compare", type=Path, nargs=2)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.replay_to:
        print(json.dumps(replay_to(a.replay_to)))
    if a.compare:
        res = compare(*a.compare)
        print(json.dumps(res, indent=1))
        if a.out:
            a.out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
