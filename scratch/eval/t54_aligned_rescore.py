"""Task 54: the category column labelled again by Codex with the aligned word table (and, as the noise baseline, with the
old one), and the dev and test splits recomputed with task 52's measures and code, three references side by side.
Post-test analysis; rule docs/eval/label_alignment_rule.en.md (committed before any pack). No model call.

Subcommands:
  pack-dev     the two dev packs (task 51's D3 claims, 101) -> data/interim/t54/dev/pack_aligned, pack_old
  pack-test    --work <pack work dir> --reference <reference_answers.csv> [--out <dir>, default <work>/t54]
               the two test packs -> <out>/pack_aligned, pack_old (the owner runs it)
  distribute   --dev <dir> --test <dir> --dest <dir>: copies <dev>/pack_aligned, <dev>/pack_old, <test>/pack_aligned,
               <test>/pack_old to <dest>/dev-aligned, dev-old, val-aligned, val-old; refuses if any of the four exists
               and is not empty (the owner runs it)
  dev          [--aligned <csv>] [--old-rerun <csv>] (default data/interim/t54/dev/answers_aligned.csv, answers_old.csv)
               D3 (run t51devGoldSonnet-f587), three references -> data/interim/t54/dev/
  dev-selfcheck  the original categories passed in as both relabels: three identical columns, original = task 52's D3
  test         --work --reference --group-run x3 --aligned --old-rerun --corrections <corrections.csv of the import>
               [--groups <dir>, default <work>/groups] [--out <dir>, default <work>/t54]
  rehearse     the test-day rehearsal clone: pack-test, distribute (to a temporary folder), test (twice) on it
  selftest     the merge, the carry-over and the instruction diff on invented data

Prints counts only: no claim text, no item or record id. Writes under data/ (git-ignored) only; never changes the run
manifests, final_tables.json, the run folders or the import folder.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scratch" / "eval"))
import t54_word_table as W  # noqa: E402  (this file's repository: the real tag final-frozen, before the next line)
import t52_split_matrices as T52  # noqa: E402  (sets sys.path to the checkout's scratch dirs)

FIRST_LINE = ("post-test analysis: the annotation word table was aligned to the frozen code table after the test "
              "result was seen; the pre-registered result stands as reported")
COLUMNS = ["item_id", "number_id", "as_written", "what", "claim", "category", "confident", "note"]
PACK_FILES = ("INSTRUCTIONS.md", "items.jsonl", "codes.md", "answers_template.csv")
DEV = ROOT / "data" / "interim" / "t54" / "dev"
DEV_SRC = ROOT / "data" / "interim" / "t51" / "pack" / "pack"
REFS = ("original", "old-rerun", "aligned")
FILL_HEADING = "## What you fill in, per number (one row each)\n"
FILL_PARAGRAPH = (
    "\n**This pack is a second pass on the category only.** `what` and `claim` are already filled in on every row of "
    "`answers_template.csv`; do not change them. If you think one of them is wrong, leave it as it is and say so in "
    "`note`. Fill in `category` (item 3 below) on every row whose `claim` is `COUNTED`, and leave `category` empty on "
    "every other row. `confident` (item 4) is not asked in this pass: leave it empty. `note` is optional, on any row. "
    "This paragraph replaces every instruction below to fill in `what`, `claim` or `confident`; items 1 and 2 are kept "
    "so that you know what the filled-in values mean.\n")
TABLE_MARK = "The words below decide most cases:"


# --------------------------------------------------------------------------------------------------- instructions
def instructions(aligned: bool) -> str:
    """INSTRUCTIONS.md of a pack: the instructions as of final-frozen, change (1) always, change (2) when aligned."""
    base = W.at_tag(W.INSTRUCTIONS)
    if base.count(FILL_HEADING) != 1 or base.count(TABLE_MARK) != 1:
        raise SystemExit("the instructions do not have the expected headings")
    text = base.replace(FILL_HEADING, FILL_HEADING + FILL_PARAGRAPH)
    if aligned:
        head, tail = text.split(TABLE_MARK)
        table, rest = tail.lstrip("\n").split("\n\n", 1)
        text = head + TABLE_MARK + "\n\n" + table + "\n\n" + W.instruction_section(W.entries()) + "\n\n" + rest
    return text


def instruction_diff() -> dict:
    """The two INSTRUCTIONS.md compared line by line: every differing line must be an added line of the aligned
    table's block (between its two markers), and nothing outside it may differ."""
    old, new = instructions(False).splitlines(), instructions(True).splitlines()
    block = W.instruction_section(W.entries()).splitlines()
    diff = list(difflib.unified_diff(old, new, "old/INSTRUCTIONS.md", "aligned/INSTRUCTIONS.md", lineterm="", n=0))
    removed = [x for x in diff if x.startswith("-") and not x.startswith("---")]
    added = [x[1:] for x in diff if x.startswith("+") and not x.startswith("+++")]
    hunks = [x for x in diff if x.startswith("@@")]
    ok = not removed and added in (block + [""], [""] + block) and len(hunks) == 1
    return {"removed_lines": len(removed), "added_lines": len(added), "hunks": len(hunks),
            "added_is_exactly_the_table_block": ok, "table_rows": len(W.entries())}


# --------------------------------------------------------------------------------------------------- packs
def read_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        rd = csv.DictReader(f)
        miss = [c for c in COLUMNS if c not in (rd.fieldnames or [])]
        if miss:
            raise SystemExit(f"{path.name}: missing columns {miss}")
        return [{c: (r.get(c) or "").strip() for c in COLUMNS} for r in rd]


def prefilled(template: list[dict], cells: dict[tuple, dict]) -> list[dict]:
    """The template's rows (same order) with what and claim from `cells` ((item, number) -> {as_written, what,
    claim}); category, confident and note empty. Stops unless the template and the cells hold the same numbers with
    the same as-written value."""
    keys = [(r["item_id"], r["number_id"]) for r in template if r["number_id"]]
    if len(set(keys)) != len(keys):
        raise SystemExit("the template has a number twice")
    if set(keys) != set(cells):
        raise SystemExit(f"template and reference differ: {len(set(keys) - set(cells))} numbers only in the template, "
                         f"{len(set(cells) - set(keys))} only in the reference")
    out, bad = [], 0
    for r in template:
        row = {c: "" for c in COLUMNS} | {"item_id": r["item_id"], "number_id": r["number_id"], "as_written": r["as_written"]}
        if r["number_id"]:
            c = cells[(r["item_id"], r["number_id"])]
            bad += c["as_written"] != r["as_written"]
            row["what"] = c["what"]
            row["claim"] = c["claim"] if c["what"] == "MONEY" else ""
        out.append(row)
    if bad:
        raise SystemExit(f"{bad} numbers have another as-written value in the reference than in the template")
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_packs(src: Path, rows: list[dict], out: Path) -> dict:
    """<out>/pack_aligned and <out>/pack_old: the four files each. A pack folder that exists must hold exactly what
    would be written (the command can be run again; it never overwrites another content)."""
    import final_check as F
    F.ensure_ignored(out)
    if W.OUT.read_text() != W.render(W.entries()):
        raise SystemExit("docs/eval/aligned_word_table.en.md is not what the generator writes")
    if any(r["category"] or r["confident"] or r["note"] for r in rows):
        raise SystemExit("a template row carries a category, confident or note")
    info = {}
    for name, aligned in (("pack_aligned", True), ("pack_old", False)):
        files = {"INSTRUCTIONS.md": instructions(aligned).encode(), "items.jsonl": (src / "items.jsonl").read_bytes(),
                 "codes.md": (src / "codes.md").read_bytes()}
        tmp = out / f".{name}.template.csv"
        out.mkdir(parents=True, exist_ok=True)
        write_csv(tmp, rows)
        files["answers_template.csv"] = tmp.read_bytes()
        tmp.unlink()
        d = out / name
        if d.exists():
            have = sorted(p.name for p in d.iterdir())
            if have != sorted(files) or any((d / k).read_bytes() != v for k, v in files.items()):
                raise SystemExit(f"{d} exists with another content; it is never overwritten")
        else:
            d.mkdir(parents=True)
            for k, v in files.items():
                (d / k).write_bytes(v)
        info[name] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    if (info["pack_aligned"]["items.jsonl"] != sha(src / "items.jsonl")
            or info["pack_old"]["codes.md"] != sha(src / "codes.md")):
        raise SystemExit("items.jsonl or codes.md differ from the original pack")
    counted = sum(r["claim"] == "COUNTED" for r in rows)
    return {"rows": len(rows), "numbers": sum(bool(r["number_id"]) for r in rows),
            "items": len({r["item_id"] for r in rows}), "counted_rows_to_label": counted,
            "files_sha256": info, "instruction_diff": instruction_diff(), "out": str(out)}


def dev_cells() -> tuple[dict, dict, dict]:
    """(item, number) -> as written / what / claim / category of the dev annotation as written, with the key."""
    sys.path.insert(0, str(ROOT / "scratch" / "eval"))
    import t51_dev_rescore as T
    key, item_of_record, _ = T.pack_key()
    raw = T.load_layer("raw")
    cells = {(item_of_record[rid], nid): {"as_written": c["raw"], "what": c["what"], "claim": c["claim"],
                                         "category": c["category"]}
             for rid, cs in raw.items() for nid, c in cs.items()}
    return cells, key, raw


def pack_dev() -> dict:
    cells, _, _ = dev_cells()
    rows = prefilled(read_rows(DEV_SRC / "answers_template.csv"), cells)
    return write_packs(DEV_SRC, rows, DEV)


def pack_test(work: Path, reference: Path, out: Path | None) -> dict:
    ref = read_rows(reference)
    cells = {(r["item_id"], r["number_id"]): r for r in ref if r["number_id"]}
    if len(cells) != sum(1 for r in ref if r["number_id"]):
        raise SystemExit("the reference has a number twice")
    rows = prefilled(read_rows(work / "pack" / "answers_template.csv"), cells)
    return write_packs(work / "pack", rows, (out or work / "t54").resolve())


def distribute(dev: Path, test: Path, dest: Path) -> dict:
    plan = {"dev-aligned": dev / "pack_aligned", "dev-old": dev / "pack_old",
            "val-aligned": test / "pack_aligned", "val-old": test / "pack_old"}
    problems = []
    for name, src in plan.items():
        have = sorted(p.name for p in src.iterdir()) if src.is_dir() else None
        if have != sorted(PACK_FILES):
            problems.append(f"{src} does not hold exactly the four pack files")
        d = dest / name
        if d.exists() and (not d.is_dir() or any(d.iterdir())):
            problems.append(f"{d} exists and is not empty")
    if problems:
        raise SystemExit("refused, nothing copied:\n  " + "\n  ".join(problems))
    out = {}
    for name, src in plan.items():
        d = dest / name
        d.mkdir(parents=True, exist_ok=True)
        for f in PACK_FILES:
            shutil.copyfile(src / f, d / f)
        out[name] = {f: sha(d / f)[:12] for f in PACK_FILES}
    return out


# --------------------------------------------------------------------------------------------------- relabels
def read_relabel(path: Path, rows: list[dict]) -> dict[tuple, str]:
    """(item, number) -> category from a returned answers.csv. Stops on a missing, extra or repeated row, on any
    as_written, what or claim that differs from the prefilled row, and on a category outside the codes (or given
    where claim is not COUNTED). Problems are printed as counts with line numbers only."""
    from annot_schema import CATEGORY
    want = {(r["item_id"], r["number_id"]): r for r in rows}
    got, problems = {}, Counter()
    lines: dict[str, list[int]] = {}

    def bad(kind: str, k: int) -> None:
        problems[kind] += 1
        lines.setdefault(kind, []).append(k)

    for k, r in enumerate(read_rows(path), 2):
        kk = (r["item_id"], r["number_id"])
        if kk not in want:
            bad("row not in the template", k)
            continue
        if kk in got:
            bad("row repeated", k)
            continue
        p = want[kk]
        for f in ("as_written", "what", "claim"):
            if r[f] != p[f]:
                bad(f"{f} differs from the prefilled value", k)
        if p["claim"] == "COUNTED":
            if r["category"] not in CATEGORY:
                bad("category missing or not a code on a COUNTED row", k)
        elif r["category"]:
            bad("category on a row that is not COUNTED", k)
        got[kk] = r["category"]
    missing = len(set(want) - set(got))
    if missing:
        problems["template rows missing"] = missing
    if problems:
        raise SystemExit(f"{path.name} rejected: " + "; ".join(
            f"{n} x {kind}" + (f" (lines {lines[kind][:8]})" if kind in lines else "") for kind, n in problems.items()))
    return {kk: c for kk, c in got.items() if want[kk]["claim"] == "COUNTED"}


def human_categories(corrections: Path | None, ref_rows: list[dict]) -> dict[tuple, str]:
    """Cells whose category the team's review set (corrections.csv, field category, in the import's order: the last
    one wins), kept where the reference still counts the cell; each must equal the reference's category."""
    if corrections is None:
        return {}
    by = {(r["item_id"], r["number_id"]): r for r in ref_rows}
    out: dict[tuple, str] = {}
    with corrections.open(newline="") as f:
        for c in csv.DictReader(f):
            c = {k: (v or "").strip() for k, v in c.items()}
            if c.get("field") == "category":
                out[(c["item_id"], c["number_id"])] = c["corrected_code"]
    out = {k: v for k, v in out.items() if k in by and by[k]["claim"] == "COUNTED"}
    off = sum(by[k]["category"] != v for k, v in out.items())
    if off:
        raise SystemExit(f"{off} category corrections differ from the reference: it is not the imported reference")
    return out


def merged(ref_rows: list[dict], relabel: dict[tuple, str], human: dict[tuple, str]) -> tuple[list[dict], dict]:
    """The reference rows with the category of every COUNTED cell replaced by the relabel, people first."""
    out, kept, differ = [], 0, 0
    for r in ref_rows:
        r = dict(r)
        kk = (r["item_id"], r["number_id"])
        if r["number_id"] and r["claim"] == "COUNTED":
            if kk in human:
                kept += 1
                differ += relabel[kk] != human[kk]
                r["category"] = human[kk]
            else:
                r["category"] = relabel[kk]
        out.append(r)
    return out, {"team_category_corrections_kept": kept, "of_them_differing_from_the_relabel": differ}


def category_changes(a: dict[tuple, str], b: dict[tuple, str]) -> dict:
    """Counted cells whose category differs between two references (same cells), by 'old -> new'."""
    if set(a) != set(b):
        raise SystemExit("the two references do not count the same cells")
    ch = {k for k in a if a[k] != b[k]}
    return {"counted_amounts": len(a), "amounts_changed": len(ch), "claims_changed": len({k[0] for k in ch}),
            "claims_with_counted_amounts": len({k[0] for k in a}),
            "by_change": dict(sorted(Counter(f"{a[k]} -> {b[k]}" for k in ch).items(), key=lambda x: (-x[1], x[0])))}


# --------------------------------------------------------------------------------------------------- carry-over
def carry_over(groups0: list[dict], cls: dict, groups_new: list[dict]) -> dict:
    """Per step-8 group: does it carry over to the new reference (the same members under the same key)?"""
    def k(g):
        return (g["condition"], g["system_value"], g["reference_value"])
    now = {k(g): {tuple(m) for m in g["members"]} for g in groups_new}
    per, old_keys = {}, {k(g) for g in groups0}
    for g in groups0:
        before, after = {tuple(m) for m in g["members"]}, now.get(k(g), set())
        per[g["group_id"]] = {"condition": g["condition"], "resolution": cls[g["group_id"]]["resolution"],
                              "members_before": len(before), "members_now": len(after),
                              "lost": len(before - after), "gained": len(after - before), "carries_over": before == after}
    new_groups = [g for g in groups_new if k(g) not in old_keys]
    need_a = [gid for gid, v in per.items() if v["resolution"] in ("USE_SYSTEM", "FIXED")]
    need_b = need_a + [gid for gid, v in per.items() if v["resolution"] == "REPORT_BOTH"]
    return {"groups": per, "new_groups_not_classified": len(new_groups),
            "new_members_not_classified": sum(len(g["members"]) for g in new_groups),
            "A": all(per[g]["carries_over"] for g in need_a),
            "B": bool([g for g in need_b if per[g]["resolution"] == "REPORT_BOTH"])
            and all(per[g]["carries_over"] for g in need_b)}


def narrowed_frozen_tree_problems() -> list[str]:
    """Replaces manifests.frozen_tree_problems for this post-test analysis (written in the report): the tag exists, the
    tracked tree has no changes, and every file changed since the tag is a run manifest or another file under docs/,
    STATUS.md, or a file added (not changed) under scratch/eval/, so the scoring code is the frozen code."""
    import run_test_once as RT
    if not RT.frozen_commit():
        return [f"the tag {RT.TAG!r} does not exist"]
    out = []
    for line in RT.git("diff", "--name-status", RT.TAG, "HEAD").splitlines():
        st, _, path = line.partition("\t")
        if not (path.startswith("docs/") or path == "STATUS.md" or (st == "A" and path.startswith("scratch/eval/"))):
            out.append(f"{path} ({st}) changed since the freeze: the scoring code must be the frozen code")
    if RT.git("status", "--porcelain", "--untracked-files=no"):
        out.append("the tracked tree has changes: the scoring code must be the frozen code")
    return out


# --------------------------------------------------------------------------------------------------- tables
SHORT = {"m1": "1 number", "m2": "2 category (certain)", "m3a": "3a primary", "m3num": "3-number", "m3cat": "3-category"}


def side_by_side(results: dict[str, dict[str, dict]]) -> str:
    """results[row][ref] -> split(): one line per row and matrix, the three references next to each other."""
    refs = [r for r in REFS if any(r in v for v in results.values())]
    head = ["Row", "Matrix"] + [f"{r}: claims / pos / TP FP FN TN / recall / silent" for r in refs]
    md = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]

    def cell(x):
        if x is None:
            return "not computed"
        rc = x["recall"]
        return (f"{x['claims']} / {x['positives']} / {x['TP']} {x['FP']} {x['FN']} {x['TN']} / "
                f"{'N/A' if rc['value'] is None else str(rc['value']) + '%'} / {x['silent_misreads']}")
    for row, by in results.items():
        for m in T52.MATRICES:
            md.append("| " + " | ".join([row, SHORT[m]] + [cell((by.get(r) or {}).get(m)) for r in refs]) + " |")
    md += ["", "| Row | " + " | ".join(f"{r}: R2 claims / not sent / not sent with a specific category; PENDING amounts"
                                       for r in refs) + " |", "|---|" + "---|" * len(refs)]
    for row, by in results.items():
        cs = []
        for r in refs:
            b = (by.get(r) or {}).get("boundary")
            cs.append("not computed" if b is None else f"{b['R2']['claims']} / {b['R2']['not_sent']} / "
                      f"{b['R2_not_sent_specific_category']}; {b['R3_pending_amounts']}")
        md.append(f"| {row} | " + " | ".join(cs) + " |")
    return "\n".join(md) + "\n"


def changes_md(ch: dict) -> str:
    md = []
    for name, c in ch.items():
        md.append(f"- **{name}**: {c['amounts_changed']} of {c['counted_amounts']} counted amounts changed category, in "
                  f"{c['claims_changed']} of {c['claims_with_counted_amounts']} claims with counted amounts.")
        md += [f"  - {k}: {n}" for k, n in c["by_change"].items()]
    return "\n".join(md) + "\n"


def report(title: str, o: dict) -> str:
    md = [FIRST_LINE, "", f"# {title}", "",
          "SHA-256 of the returned files: " + ", ".join(f"{k} `{v}`" for k, v in o["sha256"].items()), ""]
    if o.get("team"):
        md += ["Team review corrections of category (people first): " + ", ".join(
            f"{k}: kept {v['team_category_corrections_kept']}, differing from the relabel "
            f"{v['of_them_differing_from_the_relabel']}" for k, v in o["team"].items()), ""]
    if o.get("carry_over"):
        md += ["Step-8 groups carried over (members before / now / lost / gained; resolution):"]
        for ref, c in o["carry_over"].items():
            md.append(f"- {ref}: variant A {'computed' if c['A'] else 'NOT computed'}, variant B "
                      f"{'computed' if c['B'] else 'NOT computed'}; new disagreement groups not classified "
                      f"{c['new_groups_not_classified']} ({c['new_members_not_classified']} members)")
            md += [f"  - {g}: {v['condition']}, {v['resolution']}: {v['members_before']} / {v['members_now']} / "
                   f"{v['lost']} / {v['gained']}{'' if v['carries_over'] else ' (does not carry over)'}"
                   for g, v in c["groups"].items()]
        md.append("")
    if o.get("checks"):
        md += ["Checks: " + ", ".join(f"{k} {v}" for k, v in o["checks"].items()), ""]
    md += ["## Category changes", "", changes_md(o["changes"]), "## Five matrices, three references", "",
           side_by_side(o["rows"]), "## Full tables (task 52 layout)", ""]
    flat = {f"{row} · {ref}": res for row, by in o["rows"].items() for ref, res in by.items() if res}
    md.append(T52.render(flat, "en"))
    return "\n".join(md)


# --------------------------------------------------------------------------------------------------- dev
def dev(aligned: Path, old: Path, out: Path = DEV) -> dict:
    import final_check as F
    sys.path.insert(0, str(ROOT / "scratch" / "eval"))
    import t51_dev_rescore as T
    cells, key, raw = dev_cells()
    _, item_of_record, _ = T.pack_key()
    rows = read_rows(DEV / "pack_old" / "answers_template.csv")
    if read_rows(DEV / "pack_aligned" / "answers_template.csv") != rows:
        raise SystemExit("the two dev templates differ")
    rel = {"old-rerun": read_relabel(old, rows), "aligned": read_relabel(aligned, rows)}
    orig = {k: c["category"] for k, c in cells.items() if c["what"] == "MONEY" and c["claim"] == "COUNTED"}
    cats = {"original": orig} | rel
    rec_of = {item_of_record[rid]: rid for rid in raw}
    if len(rec_of) != len(raw):
        raise SystemExit("two annotated records share one item")
    side = points = None
    res = {}
    for ref in REFS:
        layer = {rid: {nid: dict(c) for nid, c in cs.items()} for rid, cs in raw.items()}
        for (iid, nid), cat in cats[ref].items():
            layer[rec_of[iid]][nid]["category"] = cat
        view, _fine, ann_rows = T.reference(layer, item_of_record)
        if side is None:
            side, _info = T.side_for(T52.D3_RUN, key, ann_rows)
            points = T52.stage_points([T52.D3_RUN])
        res[ref] = T52.split(view, side, key, points)
    t52 = ROOT / "data" / "interim" / "t52" / "dev.json"
    checks = {}
    if t52.exists():
        d3 = json.loads(t52.read_text())["rows"]["D3"]
        checks["original equals task 52's D3"] = json.loads(json.dumps(res["original"], default=str)) == d3
        if not checks["original equals task 52's D3"]:
            raise SystemExit("the original column differs from task 52's D3")
    o = {"split": "dev", "run": T52.D3_RUN, "sha256": {"answers_aligned": sha(aligned), "answers_old": sha(old)},
         "changes": {"original -> old-table relabel": category_changes(orig, rel["old-rerun"]),
                     "old-table relabel -> aligned relabel": category_changes(rel["old-rerun"], rel["aligned"])},
         "checks": checks, "rows": {"D3": res}}
    F.ensure_ignored(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rescore.json").write_text(json.dumps(o, indent=1, default=str))
    (out / "rescore.md").write_text(report("Task 54: dev split (D3), three references", o))
    return o


def dev_selfcheck() -> dict:
    """The original categories as both relabels: the three columns must be equal cell for cell."""
    cells, _, _ = dev_cells()
    rows = read_rows(DEV / "pack_old" / "answers_template.csv")
    filled = [dict(r, category=cells[(r["item_id"], r["number_id"])]["category"] if r["claim"] == "COUNTED" else "")
              for r in rows]
    d = DEV / "selfcheck"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "answers_original_categories.csv"
    write_csv(p, filled)
    o = dev(p, p, d)
    a, b, c = (json.dumps(o["rows"]["D3"][r], sort_keys=True, default=str) for r in REFS)
    ok = a == b == c and all(x["amounts_changed"] == 0 for x in o["changes"].values())
    if not ok:
        raise SystemExit("dev self-check FAILED: the three columns differ")
    return {"three_columns_identical": ok, "checks": o["checks"]}


# --------------------------------------------------------------------------------------------------- test
def test(a: argparse.Namespace) -> dict:
    import disagreements as D
    import final_check as F
    import manifests as MF
    work = a.work.resolve()
    groups_dir = (a.groups or (a.work / "groups")).resolve()
    out = (a.out or (a.work / "t54")).resolve()
    F.ensure_ignored(out)
    runs = dict(s.partition("=")[::2] for s in a.group_run)
    if sorted(runs) != ["hybrid", "local", "sonnet"]:
        raise SystemExit("--group-run is needed for sonnet, local and hybrid")
    MF.frozen_tree_problems = narrowed_frozen_tree_problems           # written in the report (post-test analysis)
    D.bind(argparse.Namespace(cmd="final", work=work, run=runs["sonnet"], group_run=a.group_run))
    key, side_s, view0, fine0 = D.load(work, runs["sonnet"], a.reference)
    groups = json.loads((groups_dir / "groups.json").read_text())["groups"]
    if [(g["group_id"], g["members"]) for g in D.build_groups(key, side_s, view0, fine0)] != \
            [(g["group_id"], g["members"]) for g in groups]:
        raise SystemExit("groups.json does not match the runs and reference given")
    cls = D.read_classification(groups_dir / "classification_filled.csv", groups)
    ref_rows = read_rows(a.reference)
    tmpl = [dict(r, category="", confident="", note="") | ({} if r["what"] == "MONEY" else {"claim": ""})
            for r in ref_rows]
    rows_old = read_rows(out / "pack_old" / "answers_template.csv")
    if read_rows(out / "pack_aligned" / "answers_template.csv") != rows_old:
        raise SystemExit("the two test templates differ")
    if sorted(map(tuple, (r.values() for r in rows_old))) != sorted(map(tuple, (r.values() for r in tmpl))):
        raise SystemExit("the pack templates are not the reference's prefilled rows")
    human = human_categories(a.corrections, ref_rows)
    rel = {"old-rerun": read_relabel(a.old_rerun, rows_old), "aligned": read_relabel(a.aligned, rows_old)}
    orig = {(r["item_id"], r["number_id"]): r["category"] for r in ref_rows if r["number_id"] and r["claim"] == "COUNTED"}
    refs, team, cats = {"original": (view0, fine0)}, {}, {"original": orig}
    for name, rl in rel.items():
        mrows, team[name] = merged(ref_rows, rl, human)
        p = out / f"reference_{name}.csv"
        write_csv(p, mrows)
        _k, _s, v, fi = D.load(work, runs["sonnet"], p)
        refs[name] = (v, fi)
        cats[name] = {(r["item_id"], r["number_id"]): r["category"] for r in mrows if r["number_id"] and r["claim"] == "COUNTED"}
    carry = {name: carry_over(groups, cls, D.build_groups(key, side_s, *refs[name])) for name in rel}
    variants: dict[str, dict[str, dict | None]] = {"A": {}, "B": {}}
    has_b = any(c["resolution"] == "REPORT_BOTH" for c in cls.values())
    for name, (v, fi) in refs.items():
        ok_a = name == "original" or carry[name]["A"]
        ok_b = has_b and (name == "original" or carry[name]["B"])
        variants["A"][name] = D.resolve_with_codes(v, side_s, key, groups, cls, False, fi)[0] if ok_a else None
        variants["B"][name] = D.resolve_with_codes(v, side_s, key, groups, cls, True, fi)[0] if ok_b else None
    final = groups_dir / "final_tables.json"
    final_t = json.loads(final.read_text()).get("group_results", {}) if final.exists() else {}
    res, checks = {}, {}
    for g in ("sonnet", "local", "hybrid"):
        gside = F.system_sides(runs[g])
        points = T52.stage_points([r.strip() for r in runs[g].split(",") if r.strip()])
        for v in ("A", "B"):
            if not has_b and v == "B":
                continue
            row = res.setdefault(f"{g} {v}", {})
            for name in REFS:
                ref = variants[v][name]
                row[name] = T52.split(ref, gside, key, points) if ref is not None else None
            ft = ((final_t.get(g) or {}).get("variants") or {}).get(v)
            if ft and row["original"]:
                rt = ft["tables"]["routing"]
                checks[f"{g} {v} original 3a = final table"] = (
                    [rt[k] for k in ("TP", "FP", "FN", "TN")] == [row["original"]["m3a"][k] for k in ("TP", "FP", "FN", "TN")])
    if checks and not all(checks.values()):
        raise SystemExit(f"3a of the original reference differs from final_tables.json: {checks}")
    o = {"split": "test", "label": FIRST_LINE, "sha256": {"answers_aligned": sha(a.aligned), "answers_old": sha(a.old_rerun)},
         "team": team, "carry_over": carry, "checks": checks,
         "frozen_tree_check": "narrowed (task 54): docs, STATUS.md and added scratch/eval files allowed since the tag",
         "changes": {"original -> old-table relabel": category_changes(orig, cats["old-rerun"]),
                     "old-table relabel -> aligned relabel": category_changes(cats["old-rerun"], cats["aligned"])},
         "rows": res}
    (out / "rescore.json").write_text(json.dumps(o, indent=1, default=str))
    md = report("Task 54: test split, three groups, three references", o)
    (out / "rescore.md").write_text(md)
    return {"md": md, "out": out}


# --------------------------------------------------------------------------------------------------- rehearse
def rehearse(log: Path) -> str:
    sys.path[:0] = [str(ROOT / "scratch" / "final"), str(ROOT / "tests")]
    import rehearse_test_day as RH
    import t38_chain as C
    log.mkdir(parents=True, exist_ok=True)
    make_clone = C.make_clone

    def clone_without_manifests(dest, test_csv, examples=None):
        """The tracked tree now holds the six real run manifests (committed on the test day); the clone drops them
        so its synthetic runs can write their own (only the clone is touched)."""
        c = make_clone(dest, test_csv, examples)
        real = [p for p in (c / "docs" / "eval").glob("final_run_manifest_h*_*.json")]
        if real:
            C.git(c, "rm", "-q", *[str(p.relative_to(c)) for p in real])
            C.git(c, "commit", "-q", "-m", "rehearsal: the real run manifests removed from the clone")
        return c

    C.make_clone = clone_without_manifests
    try:
        d = RH.rehearse(log, keep=True)
    finally:
        C.make_clone = make_clone
    c = Path(d["clone"])
    notes = []
    try:
        runs = {g: ",".join(d["manifests"][(g, h)]["run_id"] for h in (1, 2)) for g in ("sonnet", "local", "hybrid")}
        work, ref = "data/interim/rehearsal/work", "data/interim/rehearsal/import/reference_answers.csv"
        r = C.py(c, str(HERE), "pack-test", "--work", work, "--reference", ref)
        pk = json.loads(r.stdout)
        notes.append(f"pack-test: {pk['items']} items, {pk['numbers']} numbers, {pk['counted_rows_to_label']} counted rows; "
                     f"instruction diff {pk['instruction_diff']}")
        again = C.py(c, str(HERE), "pack-test", "--work", work, "--reference", ref)        # same content: accepted
        notes.append("pack-test again (same content): accepted" if again.returncode == 0 else "pack-test again FAILED")
        dest = c.parent / "codex"
        t = str(c / work / "t54")
        C.py(c, str(HERE), "distribute", "--dev", t, "--test", t, "--dest", str(dest))
        notes.append("distribute: " + ", ".join(sorted(p.name for p in dest.iterdir())) + " each with "
                     + str(sorted(p.name for p in (dest / "val-aligned").iterdir())))
        r2 = C.py(c, str(HERE), "distribute", "--dev", t, "--test", t, "--dest", str(dest), check=False)
        if r2.returncode == 0 or "not empty" not in (r2.stdout + r2.stderr):
            raise SystemExit("distribute did not refuse non-empty folders")
        notes.append("distribute again: refused (folders not empty), nothing copied")
        # Codex stand-ins: old = the reference's categories; aligned = the same with every FUEL amount relabelled
        # ACCESSORIAL (a change to count); the team corrected the category of the first counted amount (people first)
        rows = read_rows(c / work / "t54" / "pack_old" / "answers_template.csv")
        refc = {(x["item_id"], x["number_id"]): x["category"] for x in read_rows(c / ref)}
        old = [dict(x, category=refc[(x["item_id"], x["number_id"])] if x["claim"] == "COUNTED" else "") for x in rows]
        first = next(x for x in old if x["claim"] == "COUNTED")
        aligned = [dict(x, category=("ACCESSORIAL" if x["category"] == "FUEL" else x["category"])
                        if x is not first else ("TAX" if first["category"] != "TAX" else "FUEL")) for x in old]
        base = c.parent
        write_csv(base / "answers_old.csv", old)
        write_csv(base / "answers_aligned.csv", aligned)
        (base / "corrections.csv").write_text("item_id,number_id,field,corrected_code,source\n"
                                              f"{first['item_id']},{first['number_id']},category,{first['category']},rehearsal\n")
        args = ["test", "--work", work, "--reference", ref, "--groups", "data/interim/rehearsal/groups",
                "--aligned", str(base / "answers_aligned.csv"), "--old-rerun", str(base / "answers_old.csv"),
                "--corrections", str(base / "corrections.csv")]
        args += [x for g in ("sonnet", "local", "hybrid") for x in ("--group-run", f"{g}={runs[g]}")]
        r = C.py(c, str(HERE), *args, check=False)
        (log / "t54-test.txt").write_text(f"return code {r.returncode}\n\n{r.stdout}\n{r.stderr}")
        if r.returncode:
            raise SystemExit(f"t54 test on the rehearsal clone failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
        if not r.stdout.startswith(FIRST_LINE):
            raise SystemExit("the first line is not the post-test statement")
        again = C.py(c, str(HERE), *args, check=False)
        if again.stdout != r.stdout:
            raise SystemExit("a second run printed different tables")
        o = json.loads((c / work / "t54" / "rescore.json").read_text())
        # identity on the clone: the reference's own categories as both relabels, no corrections
        args_id = [x if x not in (str(base / "answers_aligned.csv"),) else str(base / "answers_old.csv") for x in args]
        args_id = args_id[:args_id.index("--corrections")] + args_id[args_id.index("--corrections") + 2:]
        args_id += ["--out", "data/interim/rehearsal/t54-identity"]
        shutil.copytree(c / work / "t54" / "pack_old", c / "data/interim/rehearsal/t54-identity/pack_old")
        shutil.copytree(c / work / "t54" / "pack_aligned", c / "data/interim/rehearsal/t54-identity/pack_aligned")
        C.py(c, str(HERE), *args_id)
        oi = json.loads((c / "data/interim/rehearsal/t54-identity/rescore.json").read_text())
        same = all(json.dumps(by["original"], sort_keys=True) == json.dumps(by["old-rerun"], sort_keys=True)
                   == json.dumps(by["aligned"], sort_keys=True) for by in oi["rows"].values())
        if not same:
            raise SystemExit("identity on the clone FAILED: the three columns differ")
        status = C.git(c, "status", "--porcelain", "--untracked-files=no")
        notes += [f"test: return code 0; second run identical; checks {o['checks']}",
                  f"test: team corrections {o['team']}",
                  f"test: changes original -> old {o['changes']['original -> old-table relabel']['amounts_changed']}, "
                  f"old -> aligned {o['changes']['old-table relabel -> aligned relabel']['amounts_changed']} amounts",
                  f"test: variants computed per reference A {[k for k, v in o['carry_over'].items() if v['A']]}, "
                  f"B {[k for k, v in o['carry_over'].items() if v['B']]}",
                  "identity (reference categories as both relabels): three columns identical in every row",
                  f"tracked files changed in the clone: {status or 'none'}"]
        return "\n".join(notes) + "\n\n" + r.stdout
    finally:
        shutil.rmtree(c.parent, ignore_errors=True)


# --------------------------------------------------------------------------------------------------- selftest
def selftest() -> None:
    import tempfile
    d = Path(tempfile.mkdtemp())
    try:
        tmpl = [{"item_id": "A", "number_id": "#1", "as_written": "$10", "what": "", "claim": "", "category": "", "confident": "", "note": ""},
                {"item_id": "A", "number_id": "#2", "as_written": "5", "what": "", "claim": "", "category": "", "confident": "", "note": ""},
                {"item_id": "B", "number_id": "", "as_written": "", "what": "", "claim": "", "category": "", "confident": "", "note": ""}]
        cells = {("A", "#1"): {"as_written": "$10", "what": "MONEY", "claim": "COUNTED"},
                 ("A", "#2"): {"as_written": "5", "what": "QUANTITY", "claim": ""}}
        rows = prefilled(tmpl, cells)
        assert [r["what"] for r in rows] == ["MONEY", "QUANTITY", ""] and rows[0]["claim"] == "COUNTED"
        assert all(not r["category"] for r in rows)
        p = d / "a.csv"
        write_csv(p, [dict(rows[0], category="FUEL", note="x"), rows[1], dict(rows[2], confident="YES")])
        assert read_relabel(p, rows) == {("A", "#1"): "FUEL"}
        write_csv(p, [dict(rows[0], category="FUEL", claim="NOT_TOTAL"), rows[1], rows[2]])
        try:
            read_relabel(p, rows)
            raise AssertionError("a changed claim was accepted")
        except SystemExit as e:
            assert "claim differs" in str(e)
        write_csv(p, [dict(rows[0], category="FUEL"), dict(rows[1], category="TAX"), rows[2]])
        try:
            read_relabel(p, rows)
            raise AssertionError("a category on a non-counted row was accepted")
        except SystemExit as e:
            assert "not COUNTED" in str(e)
        ref = [dict(rows[0], category="OTHER"), rows[1], rows[2]]
        m, info = merged(ref, {("A", "#1"): "FUEL"}, {})
        assert m[0]["category"] == "FUEL" and info["team_category_corrections_kept"] == 0
        m, info = merged(ref, {("A", "#1"): "FUEL"}, {("A", "#1"): "OTHER"})
        assert m[0]["category"] == "OTHER" and info == {"team_category_corrections_kept": 1, "of_them_differing_from_the_relabel": 1}
        ch = category_changes({("A", "#1"): "OTHER", ("C", "#1"): "TAX"}, {("A", "#1"): "FUEL", ("C", "#1"): "TAX"})
        assert ch["amounts_changed"] == 1 and ch["claims_changed"] == 1 and ch["by_change"] == {"OTHER -> FUEL": 1}
        g0 = [{"group_id": "G01", "condition": "category", "system_value": "ACCESSORIAL", "reference_value": "OTHER",
               "members": [["A", "#1"], ["C", "#1"]]},
              {"group_id": "G02", "condition": "claim", "system_value": "COUNTED", "reference_value": "NOT_TOTAL",
               "members": [["D", "#2"]]}]
        cls = {"G01": {"resolution": "KEEP_REFERENCE"}, "G02": {"resolution": "REPORT_BOTH"}}
        gn = [{"condition": "claim", "system_value": "COUNTED", "reference_value": "NOT_TOTAL", "members": [["D", "#2"]]},
              {"condition": "category", "system_value": "ACCESSORIAL", "reference_value": "OTHER", "members": [["C", "#1"]]},
              {"condition": "category", "system_value": "FUEL", "reference_value": "TAX", "members": [["E", "#1"]]}]
        co = carry_over(g0, cls, gn)
        assert co["A"] and co["B"] and co["groups"]["G01"]["lost"] == 1 and not co["groups"]["G01"]["carries_over"]
        assert co["new_groups_not_classified"] == 1
        co = carry_over(g0, cls, gn[1:])
        assert co["A"] and not co["B"]
        di = instruction_diff()
        assert di["added_is_exactly_the_table_block"] and di["removed_lines"] == 0, di
        assert FILL_PARAGRAPH in instructions(False) and FILL_PARAGRAPH in instructions(True)
        assert W.SECTION_START not in instructions(False) and W.SECTION_START in instructions(True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("selftest passed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("pack-dev")
    pt = sp.add_parser("pack-test")
    pt.add_argument("--work", type=Path, required=True)
    pt.add_argument("--reference", type=Path, required=True)
    pt.add_argument("--out", type=Path)
    di = sp.add_parser("distribute")
    di.add_argument("--dev", type=Path, required=True)
    di.add_argument("--test", type=Path, required=True)
    di.add_argument("--dest", type=Path, required=True)
    dv = sp.add_parser("dev")
    dv.add_argument("--aligned", type=Path, default=DEV / "answers_aligned.csv")
    dv.add_argument("--old-rerun", type=Path, default=DEV / "answers_old.csv")
    sp.add_parser("dev-selfcheck")
    t = sp.add_parser("test")
    t.add_argument("--work", type=Path, required=True)
    t.add_argument("--reference", type=Path, required=True)
    t.add_argument("--group-run", action="append", required=True, metavar="GROUP=RUN[,RUN]")
    t.add_argument("--groups", type=Path)
    t.add_argument("--out", type=Path)
    t.add_argument("--aligned", type=Path, required=True)
    t.add_argument("--old-rerun", type=Path, required=True)
    t.add_argument("--corrections", type=Path)
    r = sp.add_parser("rehearse")
    r.add_argument("--log", type=Path, default=ROOT / "data" / "interim" / "t54" / "rehearsal")
    sp.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd in ("dev", "test"):
        print(FIRST_LINE)
    if a.cmd == "pack-dev":
        print(json.dumps(pack_dev(), indent=1))
    elif a.cmd == "pack-test":
        print(json.dumps(pack_test(a.work, a.reference, a.out), indent=1))
    elif a.cmd == "distribute":
        print(json.dumps(distribute(a.dev, a.test, a.dest.expanduser()), indent=1))
    elif a.cmd == "dev":
        o = dev(a.aligned, a.old_rerun)
        print(report("Task 54: dev split (D3), three references", o).split("\n", 1)[1])
    elif a.cmd == "dev-selfcheck":
        print(json.dumps(dev_selfcheck(), indent=1))
    elif a.cmd == "test":
        print(test(a)["md"].split("\n", 1)[1])
    elif a.cmd == "rehearse":
        print(rehearse(a.log))
    else:
        selftest()


if __name__ == "__main__":
    main()
