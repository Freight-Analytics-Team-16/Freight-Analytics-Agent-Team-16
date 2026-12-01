"""Task 42: two Excel files in the layout of the original OTM export, made from the dev split, for the real-condition
run of the import entry. Prints counts only, never a row.

dev.csv keeps every original column in the original order (data_split.py wrote it with pandas from the export), so
the files are rebuilt from it; the raw export and the test split are not opened. Cell types follow the export as
pandas typed it: a column pandas read as numbers becomes number cells (integral values as integers, e.g. Shipment
Number; amounts with the digits pandas wrote), Event Date becomes Excel date cells, every other column text cells.
Limit: a text column whose values were number cells in the export (for example a digits-only Carrier Invoice) cannot be
told apart in dev.csv and is written as text; the import reads ID columns as text either way.

The two batches are the task-35 split by Event Date: before 2022-06-28, and from 2022-06-28 on.

  uv run python scratch/import/make_dev_exports.py [--out data/interim/imports_dev] [--subset N]

`--subset N` also writes dev_subset_N.xlsx: the rows of the first N shipments of batch 1 (for the resume test).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from freight_lineitems.config import DEV_PATH, assert_readable  # noqa: E402

CUT = datetime(2022, 6, 28)


def write_xlsx(df_text: pd.DataFrame, numeric: set[str], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(list(df_text.columns))
    for _, r in df_text.iterrows():
        row = []
        for c in df_text.columns:
            v = r[c]
            if v is None or (isinstance(v, float) and v != v):
                row.append(None)
            elif c == "Event Date":
                row.append(datetime.strptime(v, "%Y-%m-%d %H:%M:%S"))
            elif c in numeric:
                d = Decimal(v)
                row.append(int(d) if d == d.to_integral_value() else float(v))   # float(v) writes back the same digits
            else:
                row.append(v)
        ws.append(row)
    col = list(df_text.columns).index("Event Date") + 1
    for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
        for cell in row:
            cell.number_format = "yyyy-mm-dd hh:mm:ss"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "interim" / "imports_dev"))
    ap.add_argument("--subset", type=int, default=0)
    a = ap.parse_args()
    src = assert_readable(DEV_PATH)
    typed = pd.read_csv(src)                       # pandas' own typing of the export's columns
    text = pd.read_csv(src, dtype=str)
    text = text.astype(object).where(text.notna(), None)
    numeric = {c for c in typed.columns if pd.api.types.is_numeric_dtype(typed[c]) and c != "Event Date"}
    when = pd.to_datetime(text["Event Date"])
    out = Path(a.out)
    parts = {"dev_batch1.xlsx": text[when < CUT], "dev_batch2.xlsx": text[when >= CUT]}
    if a.subset:
        b1 = parts["dev_batch1.xlsx"]
        keep = list(dict.fromkeys(b1["SHIPMENT_GID"]))[: a.subset]
        parts[f"dev_subset_{a.subset}.xlsx"] = b1[b1["SHIPMENT_GID"].isin(keep)]
    print(f"dev split: {len(text)} rows, {text['SHIPMENT_GID'].nunique()} shipments, {len(text.columns)} columns")
    print("number columns:", sorted(numeric))
    for name, df in parts.items():
        write_xlsx(df.reset_index(drop=True), numeric, out / name)
        print(f"{name}: {len(df)} rows, {df['SHIPMENT_GID'].nunique()} shipments")


if __name__ == "__main__":
    main()
