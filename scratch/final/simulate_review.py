"""Task 26 sections 4 and 6, trials only: make up the inputs of import_reference.py without a reviewer, so the import
and the rest of the day can be exercised on the dev split or the round-4 mock. Refused on the test split.

From an answers file (dev: the human annotations written by `final_check.py simulate --from-gold`; mock: the run's
own reading with noise, `--from-run`) it writes, under --out:
  answers.csv      a copy of the answers (so its SHA-256 can be checked like the real one)
  review.csv       every not-sure item (NOT_SURE) and --random-n confident items drawn with seed 20261129
                   (RANDOM_CONFIDENT), shuffled; a share --wrong of them is marked NEEDS_CHANGE
  corrections.csv  for each NEEDS_CHANGE item but the last, one changed cell (claim COUNTED <-> NOT_HISTORY, or
                   what -> MONEY / COUNTED / NO_CHARGE_NAMED for a non-money number)
  unconverted.csv  the last NEEDS_CHANGE item, as a sentence that could not be turned into codes
  sha256.txt       the SHA-256 of answers.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import final_check as F  # noqa: E402
import import_reference as I  # noqa: E402


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--answers", type=Path, help="default: <work>/external_answers.csv")
    ap.add_argument("--random-n", type=int, default=40)
    ap.add_argument("--wrong", type=float, default=0.2)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    work, out = a.work.resolve(), a.out.resolve()
    if json.loads((work / "key.json").read_text())["split"] == "test":
        raise SystemExit("simulate_review is for trials only; never on the test split")
    F.ensure_ignored(out)
    src = a.answers or work / "external_answers.csv"
    shutil.copyfile(src, out / "answers.csv")
    ext = F.read_answers(out / "answers.csv", F._pack_items(work))
    rng = random.Random(F.SEED)
    unsure = sorted(i for i, v in ext.items() if not v["confident"])
    confident = sorted(i for i, v in ext.items() if v["confident"])
    rand = rng.sample(confident, min(a.random_n, len(confident)))
    chosen = [(i, "NOT_SURE") for i in unsure] + [(i, "RANDOM_CONFIDENT") for i in rand]
    rng.shuffle(chosen)
    with_money = [i for i, _ in chosen if ext[i]["numbers"]]
    wrong = set(rng.sample(with_money, max(2, round(a.wrong * len(chosen)))))
    rows = I.read_answer_rows(out / "answers.csv")
    first_num = {}
    for r in rows:
        if r["number_id"]:
            first_num.setdefault(r["item_id"], r)
    corr, unconv = [], []
    wrong_order = [i for i, _ in chosen if i in wrong]
    for i in wrong_order[:-1]:
        r = first_num[i]
        if r["what"] == "MONEY" and r["claim"] == "COUNTED":
            corr.append([i, r["number_id"], "claim", "NOT_HISTORY", "trial: reviewer says this amount was paid before"])
        elif r["what"] == "MONEY":
            corr.append([i, r["number_id"], "claim", "COUNTED", "trial: reviewer says this amount is asked for now"])
            corr.append([i, r["number_id"], "category", "NO_CHARGE_NAMED", "trial: same sentence"])
        else:
            corr.append([i, r["number_id"], "what", "MONEY", "trial: reviewer says this number is an amount"])
            corr.append([i, r["number_id"], "claim", "COUNTED", "trial: same sentence"])
            corr.append([i, r["number_id"], "category", "NO_CHARGE_NAMED", "trial: same sentence"])
    unconv.append([wrong_order[-1], "trial: 'the second figure looks off'", "does not say which number or what it should be"])
    for name, cols, data in (("review.csv", I.REVIEW_COLUMNS, [[i, s, "NEEDS_CHANGE" if i in wrong else "CORRECT"] for i, s in chosen]),
                             ("corrections.csv", I.CORRECTION_COLUMNS, corr),
                             ("unconverted.csv", I.UNCONVERTED_COLUMNS, unconv)):
        with (out / name).open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(data)
    (out / "sha256.txt").write_text(I.sha256(out / "answers.csv") + "\n")
    print(json.dumps({"reviewed": len(chosen), "not_sure": len(unsure), "random_confident": len(rand),
                      "needs_change": len(wrong), "correction_rows": len(corr), "unconverted": len(unconv),
                      "sha256": I.sha256(out / "answers.csv")}))


if __name__ == "__main__":
    main()
