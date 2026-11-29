"""Task 42: compare an import run (the new entry) with the existing script path on the same data. Counts only; no row,
text or id of real data is printed.

Three comparisons per batch:
A. Same file, code parts: the batch's stored source file read by the existing loader (records.load_excel, pandas)
   and run through the existing code-only mode (offline.run_offline, no model, no stored readings), against the
   import run's records.jsonl. Must be identical: rows, record ids, explanations after merging order copies (which
   rows each one holds), the source fields as read (the raw text of a cell aside, see D), redacted text and its
   hash, number table, countries, and every diagnostic made by code before the model (steps 1 and 2, origin
   CODE_RULE) and by the order-copy merge (SHIP.COPY.*).
B. Same rows from dev.csv (records.load_dev, the path every earlier dev run used), filtered to the batch by Event Date
   as the export was made: rows, explanations and every source field except record id, row number and raw text.
C. Model parts, counted only: the readings of a stored dev run of the same explanations (matched by shipment, Event
   Date and text hash), replayed with today's code (offline), against the import run: same reading, parse state, flag
   codes, claimed sum and recommendation. Code and rules are the same on both sides, so a difference is the model's
   reading (run to run variation), not a failure.
D. Raw text of a cell: cells whose text differs between the two loaders, and whether every such cell is the same
   number (the existing loader prints a float with 15 significant digits; the import keeps the stored digits).

  uv run python scratch/import/compare_paths.py --run <import run id> --source <stored source.xlsx> --batch <batch id>
      [--cut-from 2022-06-28 | --cut-before 2022-06-28] [--stored-run <dev run id>] [--stored-runs-dir <dir>]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from freight_lineitems import pipeline, records  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402
from freight_lineitems.offline import run_offline  # noqa: E402

SOURCE_FIELDS = ("source", "row_number", "shipment_key", "carrier", "carrier_invoice", "pk", "event_date", "text_raw",
                 "delta", "invoice_amount", "shipment_amount", "origin_state", "destination_state", "reason_code",
                 "invoice_dups_removed")


def code_diags(r: dict) -> list[str]:
    out = []
    for d in r["judgment"]["diagnostics"]:
        if (d["step"] in ("1", "2") and d.get("origin", "CODE_RULE") == "CODE_RULE") or d["code"].startswith("SHIP.COPY"):
            out.append(json.dumps(d, sort_keys=True, default=str))
    return sorted(out)


def code_facts(r: dict) -> dict:
    f = r["facts"]
    src = {k: v for k, v in f["source"].items() if k not in ("raw", "source")}
    return {"source": src, "invoice_key": f["invoice_key"], "countries": (f["origin_country"], f["destination_country"]),
            "text_sha256": f["text_sha256"], "text_redacted": f["text_redacted"], "number_table": f["number_table"],
            "rows": [x["record_id"] for x in f.get("source_rows") or []]}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def same_number(a: str | None, b: str | None) -> bool:
    try:
        return Decimal(a) == Decimal(b) or Decimal(f"{float(b):.15g}") == Decimal(a)
    except Exception:  # noqa: BLE001
        return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--cut-from")
    ap.add_argument("--cut-before")
    ap.add_argument("--stored-run")
    ap.add_argument("--stored-runs-dir", type=Path, default=ROOT.parents[1] / "data" / "interim" / "runs")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    from freight_lineitems import imports
    rep: dict = {"run": a.run, "batch": a.batch}
    new = load_jsonl(pipeline.RUNS_DIR / a.run / "records.jsonl")
    info = json.loads((pipeline.RUNS_DIR / a.run / "run_info.json").read_text())
    pc = imports.check_file(a.source, a.source.name, prefix=a.batch)

    # A. same file, existing loader + existing code-only mode
    old_recs = records.load_excel(a.source, prefix=a.batch)
    with tempfile.TemporaryDirectory() as td:
        _, old, _, _ = run_offline(old_recs, {}, "t42cmp", Path(td), prior_history=NO_HISTORY)
    by_new, by_old = {r["record_id"]: r for r in new}, {r["record_id"]: r for r in old}
    A = {"rows_new": info["n_records"], "rows_old": len(old_recs),
         "row_ids_equal": [r.record_id for r in old_recs] == [r.record_id for r in pc.records],
         "claims_new": len(new), "claims_old": len(old), "claim_ids_equal": list(by_new) == list(by_old),
         "order_copies_merged_new": info["n_records"] - len(new), "order_copies_merged_old": len(old_recs) - len(old)}
    diff_f = Counter()
    diff_d = 0
    n_code_diags = Counter()
    for k in by_old:
        fo, fn = code_facts(by_old[k]), code_facts(by_new[k])
        for key in fo:
            if fo[key] != fn[key]:
                diff_f[key] += 1
        do, dn = code_diags(by_old[k]), code_diags(by_new[k])
        diff_d += do != dn
        for d in dn:
            n_code_diags[json.loads(d)["code"]] += 1
    A |= {"explanations_with_a_code_fact_difference": dict(diff_f), "explanations_with_a_code_diagnostic_difference": diff_d,
          "code_diagnostics_compared": dict(sorted(n_code_diags.items()))}
    rep["A_same_file_code_parts"] = A

    # D. raw text of cells
    raw_diff, raw_same_number, cols = 0, 0, Counter()
    for o, n in zip(old_recs, pc.records):
        for c in o.raw:
            if o.raw.get(c) != n.raw.get(c):
                raw_diff += 1
                cols[c] += 1
                raw_same_number += same_number(o.raw.get(c), n.raw.get(c))
    rep["D_raw_cell_text"] = {"cells_differing": raw_diff, "of_which_same_number": raw_same_number, "columns": dict(cols)}

    # B. dev.csv path
    if a.cut_from or a.cut_before:
        dev = records.load_dev()
        if a.cut_from:
            dev = [r for r in dev if r.event_date >= datetime.fromisoformat(a.cut_from)]
        else:
            dev = [r for r in dev if r.event_date < datetime.fromisoformat(a.cut_before)]
        fields = [f for f in SOURCE_FIELDS if f not in ("source", "row_number")]
        mism = sum(1 for o, n in zip(dev, pc.records) if [getattr(o, f) for f in fields] != [getattr(n, f) for f in fields])
        g_dev = [[x.row_number for x in g] for g in records.group_explanations(dev)]
        pos = {r.row_number: i for i, r in enumerate(dev)}
        g_dev = [[pos[x] for x in g] for g in g_dev]
        g_new = [[x.row_number for x in g] for g in records.group_explanations(pc.records)]
        rep["B_dev_csv_path"] = {"rows_dev_csv": len(dev), "rows_import": len(pc.records),
                                 "rows_with_a_field_difference": mism, "explanations_dev_csv": len(g_dev),
                                 "explanations_import": len(g_new), "same_merging": g_dev == g_new}

    # C. model parts, counted only: the stored dev run's readings replayed with today's code (offline, same file),
    # against the import run. Code and rules are then the same on both sides; what differs is the model's reading.
    if a.stored_run:
        stored = load_jsonl(a.stored_runs_dir / a.stored_run / "records.jsonl")

        def key(r):
            s_ = r["facts"]["source"]
            return (s_["shipment_key"], s_["event_date"], r["facts"]["text_sha256"])
        sk = {key(r): r for r in stored}
        readings = {r["record_id"]: sk[key(r)]["facts"]["reading"] for r in new
                    if key(r) in sk and sk[key(r)]["facts"].get("reading")}
        with tempfile.TemporaryDirectory() as td:
            _, replay, _, _ = run_offline(old_recs, readings, "t42cmpC", Path(td), prior_history=NO_HISTORY)
        by_rep = {r["record_id"]: r for r in replay}

        def look(r):
            fl = sorted({f["code"] for f in r["judgment"]["flags"] if f["severity"] != "info"})
            return (r["facts"]["parse_status"], fl, str((r["facts"].get("claim") or {}).get("signed_sum")),
                    r["judgment"]["recommendation"])
        ids = [k for k in readings if k in by_rep]
        C = {"stored_run": a.stored_run, "explanations_with_a_stored_reading": len(ids),
             "without_a_stored_reading": len(new) - len(ids)}
        for i_, name in enumerate(("same_parse_status", "same_flag_codes", "same_claim_signed_sum", "same_recommendation")):
            C[name] = sum(look(by_new[k])[i_] == look(by_rep[k])[i_] for k in ids)
        C["same_reading"] = sum(json.dumps(by_new[k]["facts"]["reading"], sort_keys=True) ==
                                json.dumps(by_rep[k]["facts"]["reading"], sort_keys=True) for k in ids)
        same_r = [k for k in ids if json.dumps(by_new[k]["facts"]["reading"], sort_keys=True) ==
                  json.dumps(by_rep[k]["facts"]["reading"], sort_keys=True)]
        C["same_reading_but_other_flag_codes"] = sum(look(by_new[k])[1] != look(by_rep[k])[1] for k in same_r)
        only_new, only_rep = Counter(), Counter()
        for k in ids:
            a_, b_ = set(look(by_new[k])[1]), set(look(by_rep[k])[1])
            only_new.update(a_ - b_)
            only_rep.update(b_ - a_)
        C["flag_codes_only_in_the_import_run"] = dict(only_new.most_common())
        C["flag_codes_only_in_the_replay"] = dict(only_rep.most_common())
        C["recommendation_new"] = dict(Counter(r["judgment"]["recommendation"] for r in new))
        C["recommendation_replay"] = dict(Counter(by_rep[k]["judgment"]["recommendation"] for k in ids))
        rep["C_model_parts_vs_stored_readings"] = C
    txt = json.dumps(rep, indent=1, default=str)
    print(txt)
    if a.out:
        a.out.write_text(txt)


if __name__ == "__main__":
    main()
