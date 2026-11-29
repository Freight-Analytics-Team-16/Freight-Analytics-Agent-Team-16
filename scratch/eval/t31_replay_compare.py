"""Task 31 section 8: replay the dev run with today's code (stored readings, no model call; the test split is never
opened) and compare every output field with a replay made at the end of task 30 (same script,
scratch/eval/t30_replay_counts.py, run on commit 6c55046 in a separate checkout).

  uv run python scratch/eval/t31_replay_compare.py --base <task-30 replay_run folder> [--out result.json]

Writes the new replay to data/interim/eval/t31/replay_run/ (git-ignored) through pipeline.write_outputs. Compares
records.jsonl and shipments.jsonl value by value (JSON paths with list indexes replaced by [], so a count is per kind
of field), the SQLite flag table's reason column, and the two exports. Prints and writes counts only (no text).
Also checks the four ledger properties of task 30 and that every PROCESS / VOID entry has state PROPOSED, and counts
flags by review type.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import confusion as C  # noqa: E402

from freight_lineitems import pipeline  # noqa: E402
from freight_lineitems.disposition import flags_from, recommend  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402
from freight_lineitems.schemas import Diagnostic  # noqa: E402

RUN = "20261115-170854-devFullT19routed-055d"
OUT = ROOT / "data" / "interim" / "eval" / "t31" / "replay_run"


def replay() -> dict:
    ex = C.cv.explanations(RUN)
    recs = C.cv.records_for(ex[0]["facts"]["source"]["source"])
    rows = []
    for e in ex:                                  # as scratch/eval/t30_replay_counts.py
        rows += [recs[s["record_id"]] for s in e["facts"]["source_rows"]]
        diags = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] != "SHIP.COPY.SAME_OR_NO_PK"]
        fl = flags_from(diags)
        e["judgment"] = {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
    results, ships = pipeline.finish_batch(rows, ex, prior_history=NO_HISTORY)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    counts = pipeline.write_outputs(OUT, "t30-replay", "t30-replay", rows, results, ships, {"model": "replay"},
                                    prior_history=NO_HISTORY, relation_suggestions=None)
    pipeline.assert_counts(counts, "t31-replay")
    return counts


def walk(a, b, path: str, diff: Counter, extra: Counter, missing: Counter, where: dict) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a.keys() | b.keys():
            p = f"{path}.{k}"
            if k not in a:
                extra[p] += 1
            elif k not in b:
                missing[p] += 1
            else:
                walk(a[k], b[k], p, diff, extra, missing, where)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for x, y in zip(a, b):
            walk(x, y, path + "[]", diff, extra, missing, where)
    elif a != b:
        diff[path] += 1
        where.setdefault(path, []).append(None)


def compare_jsonl(base: Path, new: Path, key: str) -> dict:
    A = {json.loads(x)[key]: json.loads(x) for x in base.read_text().splitlines() if x.strip()}
    B = {json.loads(x)[key]: json.loads(x) for x in new.read_text().splitlines() if x.strip()}
    diff, extra, missing, where = Counter(), Counter(), Counter(), {}
    for k in A.keys() | B.keys():
        if k in A and k in B:
            walk(A[k], B[k], "", diff, extra, missing, where)
    return {"n_base": len(A), "n_new": len(B), "only_base": len(A.keys() - B.keys()), "only_new": len(B.keys() - A.keys()),
            "changed_values": dict(sorted(diff.items())), "new_fields": dict(sorted(extra.items())),
            "gone_fields": dict(sorted(missing.items()))}


def flag_reason_changes(base: Path, new: Path) -> dict:
    """Per code: how many flags (claim and shipment level) have a different `reason` than in the base replay."""
    out: Counter = Counter()

    def flags(p: Path, key: str):
        f = {}
        for x in p.read_text().splitlines():
            r = json.loads(x)
            fl = r["flags"] if "flags" in r else r["judgment"]["flags"]
            for k, g in enumerate(fl):
                f[(r[key], k, g["code"])] = g.get("reason")
        return f
    for name, key in (("records.jsonl", "record_id"), ("shipments.jsonl", "shipment_key")):
        a, b = flags(base / name, key), flags(new / name, key)
        for k in a.keys() & b.keys():
            if a[k] != b[k]:
                out[k[2]] += 1
    return dict(sorted(out.items()))


def ledger_check(ships: list[dict]) -> dict:
    """Three of task 30's four properties on every shipment, plus state PROPOSED on every entry (the fourth, same
    input twice gives the same bytes, is scratch/eval/t30_ledger.py check)."""
    bad: Counter = Counter()
    n_entries = 0
    states: Counter = Counter()
    for sh in ships:
        rows = sh["ledger"]
        if rows[0].get("state") is not None:
            bad["opening row has a state"] += 1
        for e in rows[1:]:
            n_entries += 1
            states[e.get("state")] += 1
        if not sh.get("ledger_complete"):
            continue
        last = rows[-1]
        if sh["new_total"] is not None and Decimal(str(last["balance"])) != Decimal(str(sh["new_total"])):
            bad["last balance != new_total"] += 1
        if Decimal(str(last["running_change"])) != Decimal(str(sh["default_change"])):
            bad["last running_change != default_change"] += 1
        proc = {e["entry_id"]: e for e in rows[1:] if e["action"] == "PROCESS"}
        voided = set()
        for e in rows[1:]:
            if e["action"] == "VOID":
                t = proc.get(e["voids_entry"])
                if t is None or e["voids_entry"] in voided or Decimal(e["amount"]) != -Decimal(t["amount"]):
                    bad["void does not void exactly one earlier active process"] += 1
                voided.add(e["voids_entry"])
        active = {e["line_id"] for k, e in proc.items() if k not in voided}
        counted = {ln["line_id"] for ln in sh["lines"] if ln["status"] == "COUNTED"}
        if active != counted:
            bad["active PROCESS lines != COUNTED lines"] += 1
    return {"shipments": len(ships), "complete": sum(1 for s in ships if s.get("ledger_complete")),
            "entries": n_entries, "entry_states": dict(states), "problems": dict(bad)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    counts = replay()
    ships = [json.loads(x) for x in (OUT / "shipments.jsonl").read_text().splitlines() if x.strip()]
    recs = [json.loads(x) for x in (OUT / "records.jsonl").read_text().splitlines() if x.strip()]
    types: Counter = Counter()
    for r in recs:
        types.update(f.get("review_type") for f in r["judgment"]["flags"] if f.get("review_type"))
    for s in ships:
        types.update(f.get("review_type") for f in s["flags"] if f.get("review_type"))
    con_a = sqlite3.connect(f"file:{a.base / 'run.sqlite'}?mode=ro", uri=True)
    con_b = sqlite3.connect(f"file:{OUT / 'run.sqlite'}?mode=ro", uri=True)
    q = "SELECT * FROM flag ORDER BY rowid"
    fa, fb = con_a.execute(q).fetchall(), con_b.execute(q).fetchall()
    cols = [d[0] for d in con_b.execute(q).description]
    sql_diff: Counter = Counter()
    for x, y in zip(fa, fb):
        for c, u, v in zip(cols, x, y):
            if u != v:
                sql_diff[c] += 1
    res = {
        "counts": counts,
        "records": compare_jsonl(a.base / "records.jsonl", OUT / "records.jsonl", "record_id"),
        "shipments": compare_jsonl(a.base / "shipments.jsonl", OUT / "shipments.jsonl", "shipment_key"),
        "flag_reason_changed_by_code": flag_reason_changes(a.base, OUT),
        "sqlite_flag_table": {"rows_base": len(fa), "rows_new": len(fb), "changed_columns": dict(sql_diff)},
        "exports_identical": {n: (a.base / n).read_bytes() == (OUT / n).read_bytes()
                              for n in ("export_facts.json", "export_review.json", "shipment_table.csv",
                                        "shipment_table.json")},
        "ledger": ledger_check(ships),
        "flags_by_review_type": dict(sorted(types.items())), "flags_total": sum(types.values()),
    }
    print(json.dumps(res, indent=1))
    if a.out:
        a.out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
