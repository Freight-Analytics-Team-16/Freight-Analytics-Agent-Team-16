"""Task 26 sections 5 and 6, trials only: fill the classification template without people, cycling through every
class and resolution so that `disagreements.py final` exercises each path. Refused on the test split."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import disagreements as D  # noqa: E402

CYCLE = [("INTERPRETATION", "NO", "", ""), ("INTERPRETATION", "YES", "USE_SYSTEM", ""),
         ("CODEX_SYSTEMATIC", "", "", ""), ("PIPELINE_SYSTEMATIC", "", "", ""), ("ISOLATED", "", "", ""),
         ("INTERPRETATION", "YES", "KEEP_REFERENCE", ""), ("CODEX_SYSTEMATIC", "", "FIXED", "*")]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--groups", type=Path, required=True, help="the --out directory of `disagreements.py group`")
    a = ap.parse_args(argv)
    if json.loads((a.work / "key.json").read_text())["split"] == "test":
        raise SystemExit("simulate_classification is for trials only; never on the test split")
    with (a.groups / "classification_template.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    for k, r in enumerate(rows):
        cl, gs, res, fv = CYCLE[k % len(CYCLE)]
        if r["condition"] == "sum":
            cl, gs, res, fv = "ISOLATED", "", "", ""
        if fv == "*":
            fv = "OTHER" if r["condition"] == "category" else "NOT_MONEY"
        r.update({"class": cl, "guideline_settles": gs, "resolution": res, "fixed_value": fv, "note": "trial"})
    with (a.groups / "classification_filled.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=D.TEMPLATE_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} groups classified -> {a.groups / 'classification_filled.csv'}")


if __name__ == "__main__":
    main()
