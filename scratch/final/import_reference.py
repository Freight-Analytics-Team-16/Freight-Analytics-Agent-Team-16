"""Task 26 section 4: import the external annotation and the team member's review into the reference (method
docs/eval/final_check_method.md section 5.2). No model call. Every path is an argument; nothing outside the
repository is written into this file.

Inputs
  --answers      Codex's answers.csv (final_check.ANSWER_COLUMNS). Its SHA-256 must equal the one in the record
                 (--record, default docs/eval/external_annotation_record.md; or --expected-sha); otherwise stop.
  --corrections  CSV, one row per changed cell: item_id, number_id, field, corrected_code, source
                   field           what | claim | category
                   corrected_code  a code of that field (codes.md of the pack); empty only for category when the
                                   new claim is not COUNTED
                   source          the reviewer's sentence, or where it is (required)
                 Cells that depend on a changed field are cleared (claim and category when what is no longer MONEY;
                 category when claim is no longer COUNTED); each corrected row must again be a valid answer.
  --review       CSV, one row per reviewed item: item_id, selected_because, verdict
                   selected_because  NOT_SURE | RANDOM_CONFIDENT
                   verdict           CORRECT | NEEDS_CHANGE
  --unconverted  (optional) CSV of the review sentences Codex could not turn into codes: item_id, reviewer_text,
                 problem. Without --allow-unconverted the import stops while this file has rows.
  --work         the pack's work directory (key.json and pack/items.jsonl, written by final_check.py pack)
  --out          output directory (must be git-ignored): reference_answers.csv (same columns as answers.csv) and
                 import_report.json (counts, checks, the error rate of Codex when confident)

Checks (each stops the import with the list of problems): SHA-256; answers.csv complete and valid against the pack;
for the test split, the six run manifests docs/eval/final_run_manifest_h<half>_<group>.json (task 37, method 7.1)
committed and unchanged (method step 3: import only after the manifests) and consistent (task 38: scratch/final/
manifests.py), the record file the default one and committed (F-12), and every pack item's number ids equal to the
number table of its claim in every run (F-16), except where the claim's spaced-number step joined or split a place
(task 49, method section 12; counted per run in the report); every reviewed item is in the pack; the NOT_SURE items are exactly the items Codex marked not sure; every
RANDOM_CONFIDENT item was marked confident and there are --random-n of them (default 40); every NEEDS_CHANGE item has
a correction or an unconverted row, and every correction or unconverted row belongs to a NEEDS_CHANGE item; every
correction names a number of the pack and a valid code.

Dev trial (human annotations stand in for Codex; the corrections are made up on purpose):
  uv run python scratch/final/import_reference.py --work data/interim/final_trial/dev \
      --answers data/interim/t26/dev/answers.csv --corrections data/interim/t26/dev/corrections.csv \
      --review data/interim/t26/dev/review.csv --expected-sha <sha> --random-n 10 --out data/interim/t26/dev/import
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import final_check as F  # noqa: E402
from annot_schema import CATEGORY, CLAIM, WHAT  # noqa: E402

RECORD = ROOT / "docs" / "eval" / "external_annotation_record.md"
MANIFESTS = [ROOT / "docs" / "eval" / f"final_run_manifest_h{h}_{g}.json"      # task 37: two halves x three groups
             for h in (1, 2) for g in ("sonnet", "local", "hybrid")]
CORRECTION_COLUMNS = ["item_id", "number_id", "field", "corrected_code", "source"]
REVIEW_COLUMNS = ["item_id", "selected_because", "verdict"]
UNCONVERTED_COLUMNS = ["item_id", "reviewer_text", "problem"]
FIELD_CODES = {"what": WHAT, "claim": CLAIM, "category": CATEGORY}
SELECTED = ("NOT_SURE", "RANDOM_CONFIDENT")
VERDICTS = ("CORRECT", "NEEDS_CHANGE")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def recorded_sha(record: Path) -> str:
    m = re.search(r"SHA-256 of `answers\.csv`: `([0-9a-f]{64})`", record.read_text())
    if not m:
        raise SystemExit(f"no SHA-256 of answers.csv found in {record}")
    return m.group(1)


def manifest_committed(key_items: dict | None = None, pack_items: list[dict] | None = None) -> str | None:
    """None when the six run manifests of task 37 pass the one manifest check of task 38 (scratch/final/manifests.py,
    audits A06 / F-05: committed and equal to HEAD, one per group and half, the same frozen commit, test split and
    rules version, the same shipments per half, the output checksums, the group of every record, every claim of the
    pack in exactly one half; task 41: the frozen tree N-02, the identity fields R04, the exact coverage R01); else
    the reasons."""
    import manifests as MF
    try:
        MF.verify(key_items, pack_items)
    except MF.ManifestError as e:
        return str(e)
    return None


def record_problems(record: Path) -> str | None:
    """Task 38 (audit F-12): on the test split the SHA-256 comes from the default record only, tracked and equal to
    HEAD (another --record file would replace it as --expected-sha would)."""
    if record.resolve() != RECORD.resolve():
        return f"--record must be {RECORD.relative_to(ROOT)} on the test split"
    rel = str(RECORD.relative_to(ROOT))
    for args, why in ((("ls-files", "--error-unmatch", rel), "is not committed"),
                      (("diff", "--quiet", "HEAD", "--", rel), "differs from the committed version")):
        rc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True).returncode
        if rc not in (0, 1):
            return f"git {' '.join(args)} failed ({rc})"
        if rc:
            return f"{rel} {why}"
    return None


def read_csv(path: Path, columns: list[str]) -> list[dict]:
    with path.open(newline="") as f:
        rd = csv.DictReader(f)
        missing = [c for c in columns if c not in (rd.fieldnames or [])]
        if missing:
            raise SystemExit(f"{path.name}: missing columns {missing} (expected {columns})")
        return [{c: (r.get(c) or "").strip() for c in columns} | {"_line": k} for k, r in enumerate(rd, 2)]


def read_answer_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return [{c: (r.get(c) or "").strip() for c in F.ANSWER_COLUMNS} for r in csv.DictReader(f)]


def apply_corrections(rows: list[dict], corrections: list[dict]) -> tuple[list[dict], list[str], Counter]:
    """Rows of answers.csv with the corrections applied (a new list; the input is not changed). Returns the rows, the
    problems found, and the count of changed cells by field."""
    by = {(r["item_id"], r["number_id"]): dict(r) for r in rows}
    problems, changed = [], Counter()
    for c in corrections:
        where = f"corrections line {c['_line']}"
        k = (c["item_id"], c["number_id"])
        if not c["number_id"]:
            problems.append(f"{where}: no number_id")
            continue
        if k not in by:
            problems.append(f"{where}: {k} is not a number of the pack")
            continue
        if c["field"] not in FIELD_CODES:
            problems.append(f"{where}: field {c['field']!r} (allowed: what, claim, category)")
            continue
        code = c["corrected_code"]
        if code and code not in FIELD_CODES[c["field"]]:
            problems.append(f"{where}: {c['field']} code {code!r} is not allowed")
            continue
        if not code and c["field"] != "category":
            problems.append(f"{where}: empty corrected_code for {c['field']}")
            continue
        if not c["source"]:
            problems.append(f"{where}: no source")
            continue
        r = by[k]
        if r[c["field"]] != code:
            changed[c["field"]] += 1
        r[c["field"]] = code
    for k, r in by.items():
        if not k[1]:
            continue
        if r["what"] != "MONEY":
            r["claim"] = r["category"] = ""
        elif r["claim"] != "COUNTED":
            r["category"] = ""
    for c in corrections:                      # each corrected row must again be a valid answer
        r = by.get((c["item_id"], c["number_id"]))
        if r is None or not c["number_id"]:
            continue
        if r["what"] == "MONEY" and r["claim"] not in CLAIM:
            problems.append(f"corrections line {c['_line']}: {c['item_id']} {c['number_id']} is MONEY without a valid claim")
        elif r["claim"] == "COUNTED" and r["category"] not in CATEGORY:
            problems.append(f"corrections line {c['_line']}: {c['item_id']} {c['number_id']} is COUNTED without a valid category")
    return [by[(r["item_id"], r["number_id"])] for r in rows], sorted(set(problems)), changed


def check_review(review: list[dict], ext: dict[str, dict], corrections: list[dict], unconverted: list[dict],
                 random_n: int) -> list[str]:
    p = []
    seen = Counter(r["item_id"] for r in review)
    p += [f"review: {i} listed {n} times" for i, n in seen.items() if n > 1]
    for r in review:
        if r["item_id"] not in ext:
            p.append(f"review line {r['_line']}: {r['item_id']} is not in the pack")
        if r["selected_because"] not in SELECTED:
            p.append(f"review line {r['_line']}: selected_because {r['selected_because']!r}")
        if r["verdict"] not in VERDICTS:
            p.append(f"review line {r['_line']}: verdict {r['verdict']!r}")
    not_sure = {i for i, a in ext.items() if not a["confident"]}
    listed_ns = {r["item_id"] for r in review if r["selected_because"] == "NOT_SURE"}
    if listed_ns != not_sure:
        p.append(f"review: NOT_SURE items differ from the items marked not sure in answers.csv "
                 f"(missing {sorted(not_sure - listed_ns)[:5]}, extra {sorted(listed_ns - not_sure)[:5]}; "
                 f"{len(not_sure - listed_ns)} missing, {len(listed_ns - not_sure)} extra)")
    rand = [r["item_id"] for r in review if r["selected_because"] == "RANDOM_CONFIDENT"]
    p += [f"review: RANDOM_CONFIDENT item {i} was not marked confident" for i in rand if i in ext and not ext[i]["confident"]]
    if len(rand) != random_n:
        p.append(f"review: {len(rand)} RANDOM_CONFIDENT items, expected {random_n}")
    verdict = {r["item_id"]: r["verdict"] for r in review}
    touched = {c["item_id"] for c in corrections} | {u["item_id"] for u in unconverted}
    p += [f"review: {i} is NEEDS_CHANGE but has no correction and no unconverted row"
          for i, v in verdict.items() if v == "NEEDS_CHANGE" and i not in touched]
    p += [f"{i}: has a correction or unconverted row but its verdict is {verdict.get(i, 'not reviewed')}"
          for i in sorted(touched) if verdict.get(i) != "NEEDS_CHANGE"]
    return p


def error_rate(review: list[dict], ext: dict[str, dict], corrections: list[dict]) -> dict:
    """Method 5.2: share of the random confident items marked Needs change, Wilson 95%; numbers changed beside it."""
    rand = [r for r in review if r["selected_because"] == "RANDOM_CONFIDENT"]
    k = sum(r["verdict"] == "NEEDS_CHANGE" for r in rand)
    ids = {r["item_id"] for r in rand}
    n_num = sum(len(ext[i]["numbers"]) for i in ids if i in ext)
    k_num = len({(c["item_id"], c["number_id"]) for c in corrections if c["item_id"] in ids})
    return {"items": {"k": k, "n": len(rand), "share": round(k / len(rand), 4) if rand else None,
                      "ci95_percent": F.wilson(k, len(rand))},
            "numbers": {"k": k_num, "n": n_num, "share": round(k_num / n_num, 4) if n_num else None,
                        "ci95_percent": F.wilson(k_num, n_num)},
            "note": "share of Codex's confident items the reviewer marked Needs change (random sample, seed 20261129)"}


def run(a: argparse.Namespace) -> dict:
    work, out = a.work.resolve(), a.out.resolve()
    F.ensure_ignored(out)
    key = json.loads((work / "key.json").read_text())
    if key["split"] == "test" and a.expected_sha:
        raise SystemExit("refused: --expected-sha is for trials; on the test split the SHA-256 comes from the record")
    if key["split"] == "test":
        why = record_problems(a.record)
        if why:
            raise SystemExit("refused: " + why)
    expected = a.expected_sha or recorded_sha(a.record)
    actual = sha256(a.answers)
    if actual != expected:
        raise SystemExit(f"refused: SHA-256 of {a.answers.name} is {actual}, the record says {expected}")
    items = F._pack_items(work)
    if key["split"] == "test":
        why = manifest_committed(key["items"], items)
        if why:
            raise SystemExit("refused: " + why)
    if key["split"] == "test":                                   # task 38 (F-16): the pack and every run's numbers
        import manifests as MF
        ms = MF.verify(key["items"], items)
        spaced_changed = MF.pack_numbers_match(items, key["items"], [m["run_id"] for g in ms.values() for m in g.values()])
    else:
        spaced_changed = None
    ext = F.read_answers(a.answers, items)                       # stops on an incomplete or invalid file
    corrections = read_csv(a.corrections, CORRECTION_COLUMNS) if a.corrections else []
    review = read_csv(a.review, REVIEW_COLUMNS)
    unconverted = read_csv(a.unconverted, UNCONVERTED_COLUMNS) if a.unconverted else []
    problems = check_review(review, ext, corrections, unconverted, a.random_n)
    rows, cp, changed = apply_corrections(read_answer_rows(a.answers), corrections)
    problems += cp
    if unconverted and not a.allow_unconverted:
        problems.append(f"{len(unconverted)} review sentences were not turned into codes ({sorted({u['item_id'] for u in unconverted})}); "
                        "resolve them, or rerun with --allow-unconverted (those items keep Codex's answer where no "
                        "correction exists, and are reported apart)")
    if problems:
        raise SystemExit("import refused:\n  " + "\n  ".join(problems[:60]) + (f"\n  ... {len(problems)} in all" if len(problems) > 60 else ""))
    ref_path = out / "reference_answers.csv"
    with ref_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=F.ANSWER_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    F.read_answers(ref_path, items)                              # the reference is a complete, valid answers file
    sel = Counter(r["selected_because"] for r in review)
    verdicts = Counter((r["selected_because"], r["verdict"]) for r in review)
    report = {
        "split": key["split"], "answers_sha256": actual, "sha256_matches_record": True,
        "manifest_committed_before_import": key["split"] != "test" or manifest_committed(key["items"], items) is None,
        "pack": {"items": len(items), "numbers": sum(len(i["numbers"]) for i in items)},
        "codex": {"items": len(ext), "not_sure": sum(not v["confident"] for v in ext.values())},
        "review": {"items": len(review), "selected_because": dict(sel),
                   "verdicts": {f"{s}/{v}": n for (s, v), n in sorted(verdicts.items())}},
        "corrections": {"rows": len(corrections), "items": len({c["item_id"] for c in corrections}),
                        "cells_changed_by_field": dict(changed)},
        "unconverted": {"rows": len(unconverted), "items": sorted({u["item_id"] for u in unconverted})},
        "codex_error_when_confident": error_rate(review, ext, corrections),
        # task 49 (method section 12): per run, how many claims the spaced-number step rebuilt (claim level)
        "table_changed_by_spaced_step": ({run: len(c) for run, c in spaced_changed.items()}
                                         if spaced_changed is not None else None),
        "reviewed_items": {r["item_id"]: r["selected_because"] for r in review},
        "reference": str(ref_path.relative_to(ROOT)) if ref_path.is_relative_to(ROOT) else str(ref_path),
    }
    (out / "import_report.json").write_text(json.dumps(report, indent=1))
    return report


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--answers", type=Path, required=True)
    ap.add_argument("--corrections", type=Path)
    ap.add_argument("--review", type=Path, required=True)
    ap.add_argument("--unconverted", type=Path)
    ap.add_argument("--allow-unconverted", action="store_true")
    ap.add_argument("--record", type=Path, default=RECORD)
    ap.add_argument("--expected-sha", help="trials only: the SHA-256 to expect instead of the record's")
    ap.add_argument("--random-n", type=int, default=40)
    ap.add_argument("--out", type=Path, required=True)
    rep = run(ap.parse_args(argv))
    print(json.dumps({k: v for k, v in rep.items() if k != "reviewed_items"}, indent=1))


if __name__ == "__main__":
    main()
