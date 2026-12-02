"""CSV exports of a run, for people who work in Excel (TP1 deliverable "Structured output": array, CSV or Excel table).

Two flat files are written next to the JSON exports of the same run. Each is a projection of a JSON export
(`db.export_facts`, `db.export_review`) plus derived columns (task 49, audit F03: not the same content; the review CSV,
for instance, keeps the flag codes and their counts by severity, not every field of each flag). Nothing of the reading
is recomputed here.

- `export_facts.csv`: downstream table, one row per line item and charge code. Only disputes whose reading passed the
  mandatory checks and has the recommendation PASSED_CHECKS (the same filter as `export_facts.json`).
  Derived columns: `charge_category` (the category of the code) and `signed_amount`, the amount with a minus sign for
  credits, so that a column sum in Excel is the claimed total. One amount the carrier gave for several charges
  (`combined_group`, one row per code) is summable once: only the first row of the group carries `signed_amount`, the
  others leave it empty (`amount` stays on every row, as in the JSON); the amount is never split between the codes.
  A tax named without an amount has an empty amount (it is a line item with no number in the text).
- `export_review.csv`: reviewer table, one row per dispute (every dispute, whatever its recommendation), with the number
  of flags per severity and the flag codes.

Task 49 (audits F02 / E-04): the CSV files are derived and can be rebuilt from the JSON exports without a model call:
`uv run python -m freight_lineitems.export_csv <run folder>`. Each file is written to a temporary file in the same
folder and then moved into place, so a failure never leaves a half-written CSV. A failure of the CSV export does not
fail the run (`pipeline.write_outputs` records it in run_info.json).

Safety: carrier text is untrusted. A text cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return would be
run as a formula by Excel, so such cells get a leading apostrophe. The numeric columns are written as they are.
The files are UTF-8 with a byte order mark so that Excel opens them correctly.
"""

from __future__ import annotations

import csv
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from freight_lineitems.config import category

FACTS_COLUMNS = ["dispute_id", "shipment_gid", "carrier_invoice_id", "currency", "currency_basis",
                 "line_item_id", "amount", "is_credit", "signed_amount", "charge_code", "charge_category",
                 "combined_group", "raw_charge_label", "carrier_stated_basis_type"]
REVIEW_COLUMNS = ["dispute_id", "carrier_invoice_id", "recommendation", "parse_status",
                  "n_attention", "n_return", "n_info", "flag_codes", "text_redacted"]
NUMERIC = {"amount", "signed_amount", "is_credit", "n_attention", "n_return", "n_info"}
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def safe_text(value) -> str:
    """Text cell as a string, neutralised so that a spreadsheet never runs it as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def _signed(amount, is_credit) -> str:
    """Amount with the sign of its role (credit = negative); empty when the line item has no amount."""
    if amount in (None, ""):
        return ""
    try:
        value = Decimal(str(amount))
    except InvalidOperation:
        return ""
    return str(-abs(value) if is_credit else abs(value))


def facts_rows(facts: list[dict]) -> list[dict]:
    """One row per line item (and charge code) of `db.export_facts` output. Within one `combined_group` only the first
    row carries `signed_amount` (audit F03)."""
    rows = []
    for d in facts:
        seen_groups: set[str] = set()
        for it in d["line_items"]:
            credit = bool(it["is_credit"])
            group = it.get("combined_group")
            summable = not group or group not in seen_groups
            if group:
                seen_groups.add(group)
            rows.append({
                "dispute_id": d["dispute_id"], "shipment_gid": d["shipment_gid"], "carrier_invoice_id": d["carrier_invoice_id"],
                "currency": d["currency"], "currency_basis": d["currency_basis"],
                "line_item_id": it["line_item_id"], "amount": "" if it["amount"] is None else str(it["amount"]),
                "is_credit": int(credit), "signed_amount": _signed(it["amount"], credit) if summable else "",
                "charge_code": it["charge_code"], "charge_category": category(it["charge_code"]) if it["charge_code"] else "",
                "combined_group": it["combined_group"], "raw_charge_label": it["raw_charge_label"],
                "carrier_stated_basis_type": it["carrier_stated_basis_type"]})
    return rows


def review_rows(review: list[dict]) -> list[dict]:
    """One row per dispute of `db.export_review` output."""
    rows = []
    for d in review:
        sev = [str(f["severity"]).upper() for f in d["flags"]]
        rows.append({
            "dispute_id": d["dispute_id"], "carrier_invoice_id": d["carrier_invoice_id"], "recommendation": d["recommendation"],
            "parse_status": d["parse_status"],
            "n_attention": sev.count("ATTENTION"), "n_return": sev.count("RETURN"), "n_info": sev.count("INFO"),
            "flag_codes": ";".join(f["code"] for f in d["flags"]), "text_redacted": d["text_redacted"]})
    return rows


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> Path:
    """Write to `<name>.tmp` in the same folder, then move it into place (atomic on one file system)."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(columns)
            for r in rows:
                w.writerow([r[c] if c in NUMERIC else safe_text(r[c]) for c in columns])
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def write_run_csvs(out_dir: Path, facts: list[dict], review: list[dict]) -> list[Path]:
    """Write `export_facts.csv` and `export_review.csv` into `out_dir` from the two JSON-export structures."""
    out_dir = Path(out_dir)
    return [write_csv(out_dir / "export_facts.csv", FACTS_COLUMNS, facts_rows(facts)),
            write_csv(out_dir / "export_review.csv", REVIEW_COLUMNS, review_rows(review))]


def rebuild(run_dir: Path) -> list[Path]:
    """Write the two CSV files of a finished run again from its `export_facts.json` and `export_review.json` (no model
    call, nothing else of the run is read or changed)."""
    run_dir = Path(run_dir)
    facts = json.loads((run_dir / "export_facts.json").read_text())
    review = json.loads((run_dir / "export_review.json").read_text())
    return write_run_csvs(run_dir, facts, review)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m freight_lineitems.export_csv <run folder with export_facts.json>")
    for p in rebuild(Path(sys.argv[1])):
        print(f"written: {p}")
