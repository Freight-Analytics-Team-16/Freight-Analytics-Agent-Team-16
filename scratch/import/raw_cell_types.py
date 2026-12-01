"""Task 42, for the owner to run (written, not run by CC): the cell type of every column of the original export, on
the dev rows only, to confirm that scratch/import/make_dev_exports.py rebuilt the same types. Prints counts only.

Reads the raw export (needs FL_ALLOW_RAW=1, the owner's switch) with the import's own reader (xlsx_text), keeps only
the rows whose SHIPMENT_GID is in the dev split, and prints per column how many cells are number / date / text /
empty. No cell content is printed; nothing of the other rows is used beyond the SHIPMENT_GID needed to leave them out.

  FL_ALLOW_RAW=1 uv run python scratch/import/raw_cell_types.py
Then compare with the generated files:
  uv run python scratch/import/raw_cell_types.py --file data/interim/imports_dev/dev_batch1.xlsx
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from freight_lineitems import xlsx_text  # noqa: E402
from freight_lineitems.config import DEV_PATH, assert_readable  # noqa: E402
from freight_lineitems.data_split import RAW_PATH  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, default=RAW_PATH)
    a = ap.parse_args()
    dev_ids = set(pd.read_csv(assert_readable(DEV_PATH), dtype=str)["SHIPMENT_GID"])
    sh = xlsx_text.read_sheet(assert_readable(a.file), 0)
    head = [c.value for c in sh.rows[0]]
    gid = head.index("SHIPMENT_GID")
    counts = {h: Counter() for h in head}
    n = 0
    for i, row in enumerate(sh.rows[1:], start=1):
        if gid >= len(row) or row[gid].value not in dev_ids:
            continue
        n += 1
        for j, h in enumerate(head):
            c = row[j] if j < len(row) else xlsx_text.Cell(None, "empty")
            kind = "date" if (i, j) in sh.date_cells else {"n": "number", "s": "text", "empty": "empty"}.get(c.type, c.type)
            counts[h][kind] += 1
    print(f"sheet {sh.name!r}, {len(sh.sheet_names)} sheet(s); dev rows: {n}; columns in order:")
    for h in head:
        print(f"  {h:24} {dict(counts[h])}")


if __name__ == "__main__":
    main()
