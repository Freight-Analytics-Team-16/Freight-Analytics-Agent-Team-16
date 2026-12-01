"""Task 41 (audit N-08): after the scoring of the test day, move the cost of the six test-split runs from the git-ignored
formal ledger (budget.FINAL_LEDGER, written by run_test_once.py) into the tracked ledger (budget.LEDGER), so later
development runs count it against the cap.

Appends each entry of the formal ledger whose run is not in the tracked ledger yet (in the formal ledger's order),
then renames the formal ledger to budget_ledger_final.merged-<UTC time>.jsonl, so the budget check (tracked plus
formal) does not count the six runs twice. Run once, after step 9 of docs/eval/test_day_runbook.md (the tracked tree
must stay the frozen commit until the scoring is done); between two test-split runs the formal ledger is never moved,
edited or deleted. Prints counts only. `--dry-run` changes nothing.

  uv run python scratch/final/merge_final_ledger.py [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _rows(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def merge(dry_run: bool = False) -> dict:
    from freight_lineitems import budget
    final, tracked = budget.FINAL_LEDGER, budget.LEDGER
    if not final.exists():
        raise SystemExit(f"nothing to merge: {final.relative_to(ROOT)} does not exist")
    have = {e.get("run") for e in _rows(tracked)}
    new = [e for e in _rows(final) if e.get("run") not in have]
    out = {"formal_entries": len(_rows(final)), "already_in_tracked": len(_rows(final)) - len(new),
           "appended": len(new), "cost_usd_appended": round(sum(e.get("cost_usd") or 0 for e in new), 6),
           "dry_run": dry_run}
    if dry_run:
        return out
    with tracked.open("a") as f:
        for e in new:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    moved = final.with_name(f"{final.stem}.merged-{stamp}.jsonl")
    final.rename(moved)
    out["formal_ledger_renamed_to"] = str(moved.relative_to(ROOT))
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    print(json.dumps(merge(a.dry_run), indent=1))
    if not a.dry_run:
        print("\nNext: git add docs/autorun/budget_ledger.jsonl && git commit -m 'budget: the six test-split runs'")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
    main()
