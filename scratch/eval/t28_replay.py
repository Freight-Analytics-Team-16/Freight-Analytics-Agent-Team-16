"""Task 28 section 3: replay the stored dev run (no model call) and check the review-type fields.

  fingerprint --tag before|after   per explanation: reading, claim sum, recommendation, flag codes and severities; per
                                   shipment: recommendations, flag codes and severities, totals, other readings.
                                   Written to data/interim/eval/t28/fp_<tag>.json (git-ignored).
  diff before after                compares the two fingerprints item by item; prints counts only.
  counts                           review types of every flag a person must look at (severity attention or return),
                                   claim level and shipment level, by code; and target coverage per code (how many
                                   targets point at a number, a line or an order row, how many only at a whole claim).
  ui-db                            the demo database for the review page with the new fields:
                                   data/interim/ui_2026-11-28/demo_dev.sqlite (git-ignored). The meeting database
                                   (data/interim/meeting_2026-11-29/) is not opened.

The replay path is the one of tasks 20-25 (confusion.system_view: stored readings and diagnostics, flags and
recommendation by today's code, then pipeline.finish_batch). Aggregates only on stdout.
Usage: uv run python scratch/eval/t28_replay.py fingerprint --tag before
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import confusion as C  # noqa: E402

from freight_lineitems.config import RUNS_DIR  # noqa: E402

RUN = "20261115-170854-devFullT19routed-055d"
OUT = ROOT / "data" / "interim" / "eval" / "t28"
UI_DB = ROOT / "data" / "interim" / "ui_2026-11-28" / "demo_dev.sqlite"
SEND = ("attention", "return")


def _flags(fl: list[dict]) -> dict:
    return {f["code"]: f["severity"] for f in fl}


def fingerprint(tag: str) -> None:
    ex, ships = C.system_view(RUN)
    fp = {"explanations": {rid: {"reading": e["facts"]["reading"], "claim": e["facts"]["claim"],
                                 "parse_status": e["facts"]["parse_status"],
                                 "recommendation": e["judgment"]["recommendation"],
                                 "decisive": e["judgment"]["decisive_flags"],
                                 "flags": _flags(e["judgment"]["flags"])} for rid, e in ex.items()},
          "shipments": {k: {"recommendation": s["recommendation"],
                            "shipment_flags_recommendation": s["shipment_flags_recommendation"],
                            "flags": _flags(s["flags"]), "default_change": s["default_change"],
                            "new_total": s["new_total"], "other_readings": s["other_readings"],
                            "lines": [(ln["line_id"], ln["amount"], ln["status"]) for ln in s["lines"]]}
                        for k, s in ships.items()}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"fp_{tag}.json").write_text(json.dumps(fp, default=str, sort_keys=True))
    print(tag, len(fp["explanations"]), "explanations,", len(fp["shipments"]), "shipments")


def diff(a: str, b: str) -> None:
    A, B = (json.loads((OUT / f"fp_{t}.json").read_text()) for t in (a, b))
    out = {}
    for level in ("explanations", "shipments"):
        keys = set(A[level]) | set(B[level])
        fields = Counter()
        n_diff = 0
        for k in keys:
            x, y = A[level].get(k), B[level].get(k)
            if x is None or y is None:
                n_diff += 1
                fields["missing"] += 1
                continue
            bad = [f for f in set(x) | set(y) if x.get(f) != y.get(f)]
            n_diff += bool(bad)
            for f in bad:
                fields[f] += 1
        out[level] = {"compared": len(keys), "different": n_diff, "by_field": dict(fields)}
    print(json.dumps(out, indent=1))


def _classify(t: dict) -> str:
    return "specific" if t.get("scope") in ("number", "line_item", "order") else "claim_only"


def counts() -> None:
    ex, ships = C.system_view(RUN)
    by_type, by_code = Counter(), defaultdict(Counter)
    level = Counter()
    cover = defaultdict(Counter)
    missing_fields = 0
    for lvl, flags in [("claim", f) for e in ex.values() for f in e["judgment"]["flags"]] + \
                      [("shipment", f) for s in ships.values() for f in s["flags"]]:
        if not {"review_type", "reason", "targets"} <= set(flags):
            missing_fields += 1
        if flags["severity"] not in SEND:
            continue
        level[lvl] += 1
        by_type[flags["review_type"]] += 1
        by_code[flags["review_type"]][flags["code"]] += 1
        c = Counter(_classify(t) for t in flags["targets"])
        cover[flags["code"]]["flags"] += 1
        cover[flags["code"]]["targets_specific"] += c["specific"]
        cover[flags["code"]]["targets_claim_only"] += c["claim_only"]
        cover[flags["code"]]["flags_with_a_specific_target"] += bool(c["specific"])
    print(json.dumps({"flags_without_the_new_fields": missing_fields, "by_level": dict(level),
                      "total": sum(by_type.values()), "by_type": dict(by_type),
                      "by_type_and_code": {k: dict(v) for k, v in by_code.items()},
                      "coverage": {k: dict(v) for k, v in sorted(cover.items())}}, indent=1))


def ui_db() -> None:
    """Copy of the stored run database with the explanation flags and the shipment results of today's code."""
    from freight_lineitems import db
    ex, ships = C.system_view(RUN)
    UI_DB.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(RUNS_DIR / RUN / "run.sqlite", UI_DB)
    con = sqlite3.connect(UI_DB)
    for stmt in db.ddl():
        con.execute(stmt)
    db.add_missing_columns(con)
    run_ids = [r[0] for r in con.execute("SELECT DISTINCT run_id FROM pipeline_run")]
    if len(run_ids) != 1:
        sys.exit(f"expected one run in the copy, found {run_ids}")
    run_id = run_ids[0]
    # explanation flags: today's flags (same codes and severities as the stored ones, plus the review fields)
    rules_version = {r[0]: r[1] for r in con.execute("SELECT dispute_id, rules_version FROM flag")}
    stored = sorted(con.execute("SELECT flag_id, dispute_id, code, severity FROM flag WHERE run_id = ?", (run_id,)))
    con.execute("DELETE FROM flag WHERE run_id = ?", (run_id,))
    n_flag = 0
    for did, e in ex.items():
        j = e["judgment"]
        for row in db.flag_rows(run_id, f"{run_id}:{did}", did, j["flags"], rules_version.get(did, j.get("rules_version"))):
            db._ins(con, "flag", row)
            n_flag += 1
    new = sorted(con.execute("SELECT flag_id, dispute_id, code, severity FROM flag WHERE run_id = ?", (run_id,)))
    if new != stored:   # the copy keeps the stored flags; only the review fields are new
        sys.exit(f"flag rows differ from the stored run: {len(set(stored) ^ set(new))} rows")
    stored_rec = sorted(con.execute("SELECT dispute_id, recommendation FROM dispute_assessment WHERE run_id = ?", (run_id,)))
    if stored_rec != sorted((d, e["judgment"]["recommendation"]) for d, e in ex.items()):
        sys.exit("stored recommendations differ from the replay")
    con.execute("DELETE FROM shipment_result")
    con.execute("DELETE FROM shipment_line")
    db.write_shipments(con, run_id, list(ships.values()))
    con.commit()
    n_ship = con.execute("SELECT count(*) FROM shipment_result").fetchone()[0]
    n_typed = con.execute("SELECT count(*) FROM flag WHERE review_type IS NOT NULL").fetchone()[0]
    con.close()
    print(f"{n_flag} explanation flags ({n_typed} with a review type), {n_ship} shipment results -> {UI_DB}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fingerprint").add_argument("--tag", required=True)
    d = sub.add_parser("diff")
    d.add_argument("a")
    d.add_argument("b")
    sub.add_parser("counts")
    sub.add_parser("ui-db")
    a = ap.parse_args()
    if a.cmd == "fingerprint":
        fingerprint(a.tag)
    elif a.cmd == "diff":
        diff(a.a, a.b)
    elif a.cmd == "counts":
        counts()
    else:
        ui_db()


if __name__ == "__main__":
    main()
