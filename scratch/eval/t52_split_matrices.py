"""Task 52: the mixed routing matrix of the final table split into three (number accuracy, category accuracy on
certain labels, should-send by stage), as docs/eval/t52_split_definitions.en.md defines them (committed before any
result). Post-test supplement; the primary result stays the mixed matrix. No model call, no cost, repeatable.

The G1 to G8 conditions, the comparison and the page state are not rewritten: final_check.gates,
final_check.differences (its entries split by suffix: `:money` `:claim` `sum` = number, `:category` = category),
disagreements.sys_cell, outcomes.sent_for_review; on the test split also disagreements.load / bind /
read_classification / resolve_with_codes, exactly as `disagreements.py final` uses them.

The scoring code is imported from the checkout in the current directory (its scratch/final, scratch/eval, ...), so on
the test day the owner runs this file from the t51 worktree while standing in the main checkout: the code that scores
is the frozen code there, and disagreements.bind checks the six manifests and the frozen tree of that checkout.

Subcommands:
  dev        task 51's D3 (run t51devGoldSonnet-f587, reference = annotation as written) and D3-61
             -> data/interim/t52/dev.json, table.zh.md, table.en.md (counts only)
  test       --work <pack dir> --reference <reference_answers.csv> --group-run sonnet=<r1>,<r2> --group-run
             local=<r1>,<r2> --group-run hybrid=<r1>,<r2> [--groups <dir with groups.json and
             classification_filled.csv>, default <work>/groups] [--out <dir>, default <work>/t52]
             three groups x variants A and B; writes split_matrices.json / .md under --out and prints the tables
  rehearse   the test-day rehearsal clone (tests/test_t38_rehearsal.py's), then `test` run on it from this file with
             the clone as the current directory, as the owner will; prints the tables (synthetic data)
  selftest   the split on invented claims

Prints counts and ratios only: no claim text, no item or record id.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]                       # the repository this file lives in (dev data, the rehearsal)
CHECKOUT = Path.cwd().resolve()              # the checkout whose scoring code and data are used
if not (CHECKOUT / "scratch" / "final" / "final_check.py").exists():
    raise SystemExit(f"run from a checkout of the repository (no scratch/final/final_check.py in {CHECKOUT})")
sys.path[:0] = [str(CHECKOUT / "scratch" / d) for d in ("final", "eval", "annotation", "autorun")]

D3_RUN = "20261201-145459-t51devGoldSonnet-f587"
OUT_DEV = ROOT / "data" / "interim" / "t52"
NUM_POINTS = {"value", "what", "counted", "claim", "order"}
CAT_POINTS = {"charge"}
NOT_SPECIFIC = {"OTHER", "NO_CHARGE_NAMED"}
MATRICES = ("m1", "m2", "m3a", "m3num", "m3cat")


# --------------------------------------------------------------------------------------------------- per claim
def stage_points(runs: list[str]) -> dict[str, set[str]]:
    """Explanation id -> decision points of the flags with a review type the page shows on it (its own flags and
    the shipment flags ledger.flag_claims assigns to it), from the stored run folders."""
    import compare_variants as cv
    from freight_lineitems.config import RUNS_DIR
    from freight_lineitems.ledger import flag_claims
    out: dict[str, set[str]] = {}
    for run in runs:
        rd = RUNS_DIR / cv.replay.find_run(run)
        for x in (rd / "records.jsonl").read_text().splitlines():
            if not x.strip():
                continue
            e = json.loads(x)
            pts = out.setdefault(e["record_id"], set())
            for f in e["judgment"]["flags"]:
                if f.get("review_type"):
                    pts |= {t.get("point") for t in f.get("targets") or [] if t.get("point")}
        for x in (rd / "shipments.jsonl").read_text().splitlines():
            if not x.strip():
                continue
            sh = json.loads(x)
            for f in sh.get("flags") or []:
                if f.get("review_type"):
                    p = {t.get("point") for t in f.get("targets") or [] if t.get("point")}
                    for d in flag_claims(sh, f):
                        out.setdefault(d, set()).update(p)
    return out


def claim_row(e: dict, ref: dict[str, dict], points: set[str]) -> dict:
    """Everything the three matrices need for one claim (definitions file, sections 'Matrix 1' to 'Boundary')."""
    import disagreements as D
    import final_check as F
    import outcomes as O
    g = F.gates(e, ref)
    diffs = F.differences(e, ref)
    num = [d for d in diffs if d == "sum" or d.endswith(":money") or d.endswith(":claim")]
    cat = [d.rsplit(":", 1)[0] for d in diffs if d.endswith(":category")]
    if len(num) + len(cat) != len(diffs):
        raise SystemExit(f"differences returned an entry of unknown kind: {sorted(set(diffs) - set(num))}")
    claim_level = bool(e.get("table_changed"))
    r1 = any(h["claim"] == "UNCLEAR" for h in ref.values())
    r2 = any(h["claim"] == "COUNTED" and h["category"] == "OTHER" for h in ref.values())
    pending = [n for n, h in ref.items() if h["claim"] == "COUNTED" and h["category"] == "PENDING"]
    eligible = [] if claim_level else [
        n for n, h in ref.items() if h["claim"] == "COUNTED" and h["category"] and h["category"] != "PENDING"
        and D.sys_cell(e, n)["claim"] == "COUNTED"]
    agree = [n for n in eligible if ref[n]["category"] in D.sys_cell(e, n)["categories"]]
    m2_pos = any(n in cat for n in eligible)
    if m2_pos != (len(agree) < len(eligible)):
        raise SystemExit("matrix 2: the category condition and the eligible amounts disagree")
    cat_certain = [n for n in cat if ref[n]["category"] not in ("OTHER", "PENDING")]
    p3num = bool({"G1", "G5", "G6", "G7"} & set(g)) or bool(num)
    p3cat = bool({"G3", "G4"} & set(g)) or bool(cat_certain)
    only_pending = bool(g) and not (p3num or p3cat)
    if only_pending and not (g == ["G8"] and cat and all(ref[n]["category"] == "PENDING" for n in cat)):
        raise SystemExit(f"identity broken: a 3a claim on neither side with gates {g}")
    other_specific = (not claim_level) and any(
        D.sys_cell(e, n)["claim"] == "COUNTED" and D.sys_cell(e, n)["categories"] - NOT_SPECIFIC
        for n, h in ref.items() if h["claim"] == "COUNTED" and h["category"] == "OTHER")
    return {"gates": g, "sent": bool(e["sent"]), "page_sent": O.sent_for_review(e), "claim_level": claim_level,
            "r1": r1, "r2": r2, "pending": len(pending), "eligible": len(eligible), "eligible_agree": len(agree),
            "in": {"m1": not r1, "m2": not r1 and not r2 and bool(eligible), "m3a": True, "m3num": True, "m3cat": True},
            "pos": {"m1": bool(num), "m2": m2_pos, "m3a": bool(g), "m3num": p3num, "m3cat": p3cat},
            "only_pending": only_pending, "other_specific": bool(other_specific),
            "num_stage": bool(points & NUM_POINTS), "cat_stage": bool(points & CAT_POINTS)}


# --------------------------------------------------------------------------------------------------- matrices
def _rate(k: int, n: int) -> dict:
    import final_check as F
    return {"k": k, "n": n, "value": round(100 * k / n, 1) if n else None, "ci95": F.wilson(k, n)}


def matrix(rows: list[dict], m: str) -> dict:
    rs = [r for r in rows if r["in"][m]]
    c = Counter(("TP" if r["sent"] else "FN") if r["pos"][m] else ("FP" if r["sent"] else "TN") for r in rs)
    tp, fp, fn, tn = (c[k] for k in ("TP", "FP", "FN", "TN"))
    cells = Counter(("pos_" if r["pos"][m] else "neg_") + ("sent" if r["page_sent"] else "passed") for r in rs)
    sent = [r for r in rs if r["sent"]]
    n = len(rs)
    out = {"claims": n, "positives": tp + fn, "TP": tp, "FP": fp, "FN": fn, "TN": tn,
           "recall": _rate(tp, tp + fn), "FOR": _rate(fn, fn + tn), "precision": _rate(tp, tp + fp),
           "cells": {k: cells[k] for k in ("neg_passed", "neg_sent", "pos_sent", "pos_passed")},
           "silent_misreads": cells["pos_passed"],
           "share": {"sent": _rate(len(sent), n),
                     "number_stage": _rate(sum(r["num_stage"] for r in sent), n),
                     "category_stage": _rate(sum(r["cat_stage"] for r in sent), n),
                     "both_stages": _rate(sum(r["num_stage"] and r["cat_stage"] for r in sent), n),
                     "stage_not_shown": _rate(sum(not (r["num_stage"] or r["cat_stage"]) for r in sent), n)},
           "claim_level_claims": sum(r["claim_level"] for r in rs)}
    if m == "m2":
        out["amounts"] = _rate(sum(r["eligible_agree"] for r in rs), sum(r["eligible"] for r in rs))
        out["left_out_no_eligible_amount"] = sum(1 for r in rows if not r["r1"] and not r["r2"] and not r["eligible"])
        out["left_out_no_eligible_amount_claim_level"] = sum(1 for r in rows if not r["r1"] and not r["r2"]
                                                             and not r["eligible"] and r["claim_level"])
    return out


def boundary(rows: list[dict]) -> dict:
    def part(sel):
        return {"claims": len(sel), "not_sent": sum(not r["sent"] for r in sel)}
    r2 = [r for r in rows if r["r2"]]
    return {"R1": part([r for r in rows if r["r1"]]), "R2": part(r2),
            "R1_or_R2": part([r for r in rows if r["r1"] or r["r2"]]),
            "R2_not_sent_specific_category": sum(1 for r in r2 if not r["sent"] and r["other_specific"]),
            "R3_pending_amounts": sum(r["pending"] for r in rows),
            "R3_claims_with_pending": sum(1 for r in rows if r["pending"])}


def split(ref_all: dict, side: dict, key: dict, points: dict[str, set[str]], items: list[str] | None = None) -> dict:
    """The five matrices, the boundary counts and the identity check on `items` (default all of the reference); 3a
    is checked against final_check.final_tables' routing on the same claims."""
    import final_check as F
    items = sorted(ref_all) if items is None else sorted(items)
    rows = [claim_row(side[key[i]["explanation"]], ref_all[i], points.get(key[i]["explanation"], set())) for i in items]
    res = {m: matrix(rows, m) for m in MATRICES}
    t = F.final_tables({i: ref_all[i] for i in items}, side, key, {i: "x" for i in items})["routing"]
    if [t[k] for k in ("TP", "FP", "FN", "TN")] != [res["m3a"][k] for k in ("TP", "FP", "FN", "TN")]:
        raise SystemExit("3a differs from final_check.final_tables' routing")
    union = sum(1 for r in rows if r["pos"]["m3num"] or r["pos"]["m3cat"])
    res["identity"] = {"m3a_positives": res["m3a"]["positives"], "union_number_or_category": union,
                       "only_pending_category": sum(r["only_pending"] for r in rows),
                       "both_sides": sum(1 for r in rows if r["pos"]["m3num"] and r["pos"]["m3cat"]),
                       "holds": union + sum(r["only_pending"] for r in rows) == res["m3a"]["positives"]}
    if not res["identity"]["holds"]:
        raise SystemExit("identity broken: 3-number or 3-category is not 3a minus the PENDING-only claims")
    res["boundary"] = boundary(rows)
    return res


# --------------------------------------------------------------------------------------------------- tables
NAME = {"en": {"m1": "1 number accuracy", "m2": "2 category accuracy (certain labels)", "m3a": "3a primary (G1-G8)",
               "m3num": "3-number", "m3cat": "3-category"},
        "zh": {"m1": "1 \u6570\u5b57\u51c6\u786e\u7387", "m2": "2 \u7c7b\u522b\u51c6\u786e\u7387\uff08\u53ea\u7528\u786e\u5b9a\u6807\u7b7e\uff09", "m3a": "3a \u6b63\u5f0f\u53e3\u5f84\uff08G1-G8\uff09",
               "m3num": "3-\u6570\u5b57", "m3cat": "3-\u7c7b\u522b"}}
HEAD = {"en": ["Row", "Matrix", "Claims", "Positives", "TP / FP / FN / TN", "Recall [Wilson 95%]", "FOR (n) [95%]",
               "Precision (n) [95%]", "Silent misreads", "Four cells: neg passed / neg sent / pos sent / pos passed",
               "Sent share", "Sent at number stage", "Sent at category stage", "Both stages", "Stage not shown"],
        "zh": ["\u884c", "\u77e9\u9635", "claim", "\u9633\u6027", "TP / FP / FN / TN", "\u53ec\u56de [Wilson 95%]", "FOR (n) [95%]",
               "\u7cbe\u786e\u7387 (n) [95%]", "\u6084\u6084\u8bfb\u9519", "\u56db\u683c\uff1a\u9634\u6027\u901a\u8fc7 / \u9634\u6027\u9001\u5ba1 / \u9633\u6027\u9001\u5ba1 / \u9633\u6027\u901a\u8fc7",
               "\u9001\u5ba1\u5360\u6bd4", "\u6570\u5b57\u73af\u8282\u9001\u5ba1", "\u7c7b\u522b\u73af\u8282\u9001\u5ba1", "\u4e24\u73af\u8282\u90fd\u9001", "\u73af\u8282\u672a\u663e\u793a"]}


def _r(x: dict, n: bool = False) -> str:
    if x["value"] is None:
        return "N/A" + (f" (n {x['n']})" if n else "")
    ci = x["ci95"]
    return f"{x['value']:.1f}%" + (f" (n {x['n']})" if n else "") + (f" [{ci[0]:.1f}, {ci[1]:.1f}]" if ci else "")


def _s(x: dict) -> str:
    return f"{x['k']} / {x['n']} ({x['value']:.1f}%)" if x["value"] is not None else f"{x['k']} / {x['n']}"


def matrix_line(row: str, m: str, r: dict, lang: str) -> str:
    c, s = r["cells"], r["share"]
    return "| " + " | ".join([row, NAME[lang][m], str(r["claims"]), str(r["positives"]),
                              f"{r['TP']} / {r['FP']} / {r['FN']} / {r['TN']}", _r(r["recall"]), _r(r["FOR"], True),
                              _r(r["precision"], True), str(r["silent_misreads"]),
                              f"{c['neg_passed']} / {c['neg_sent']} / {c['pos_sent']} / {c['pos_passed']}",
                              _s(s["sent"]), _s(s["number_stage"]), _s(s["category_stage"]), _s(s["both_stages"]),
                              _s(s["stage_not_shown"])]) + " |"


def extra_lines(row: str, res: dict, lang: str) -> list[str]:
    b, idn, m2 = res["boundary"], res["identity"], res["m2"]
    if lang == "zh":
        return [f"- **{row}**\uff1a\u77e9\u9635 2 \u7684\u9010\u4e2a\u6570\u7c7b\u522b\u4e00\u81f4\u7387 {_s(m2['amounts'])}\uff1bR1\u3001R2 \u4e4b\u540e\u6ca1\u6709\u53ef\u6bd4\u91d1\u989d\u800c\u4e0d\u8fdb\u77e9\u9635 2 \u7684 "
                f"claim {m2['left_out_no_eligible_amount']} \u6761\uff08\u5176\u4e2d\u6309 claim \u6bd4\u7684 {m2['left_out_no_eligible_amount_claim_level']} \u6761\uff09\u3002",
                f"  \u8fb9\u754c\uff1aR1\uff08\u53c2\u8003\u6709“\u8bf4\u4e0d\u6e05”\uff09{b['R1']['claims']} \u6761\uff0c\u5176\u4e2d\u6ca1\u9001\u5ba1 {b['R1']['not_sent']} \u6761\uff1bR2\uff08\u53c2\u8003\u5224“\u5176\u4ed6”\uff09"
                f"{b['R2']['claims']} \u6761\uff0c\u5176\u4e2d\u6ca1\u9001\u5ba1 {b['R2']['not_sent']} \u6761\uff1bR1 \u6216 R2 \u5171 {b['R1_or_R2']['claims']} \u6761\uff0c"
                f"\u6ca1\u9001\u5ba1 {b['R1_or_R2']['not_sent']} \u6761\u3002\u53c2\u8003\u7b54\u6848\u4e5f\u65e0\u6cd5\u786e\u5b9a\u7c7b\u522b\u7684 {b['R2']['claims']} \u6761 claim \u91cc\uff0c\u7cfb\u7edf\u6709 "
                f"{b['R2']['not_sent']} \u6761\u6ca1\u6709\u62a5\u8b66\u5c31\u7ed9\u51fa\u4e86\u7c7b\u522b\uff08\u5176\u4e2d\u7ed9\u7684\u662f\u5177\u4f53\u7c7b\u522b\u3001\u4e0d\u662f OTHER \u6216\u6ca1\u5199\u8d39\u7528\u540d\u7684 "
                f"{b['R2_not_sent_specific_category']} \u6761\uff09\u3002PENDING \u91d1\u989d {b['R3_pending_amounts']} \u4e2a\uff0c\u5728 "
                f"{b['R3_claims_with_pending']} \u6761 claim \u91cc\u3002",
                f"  \u5bf9\u8d26\uff1a3a \u9633\u6027 {idn['m3a_positives']} = 3-\u6570\u5b57\u6216 3-\u7c7b\u522b\u9633\u6027 {idn['union_number_or_category']} + \u53ea\u56e0 "
                f"PENDING \u7c7b\u522b\u4e0d\u4e00\u81f4\u7684 {idn['only_pending_category']}\uff1b\u4e24\u8fb9\u90fd\u662f\u9633\u6027\u7684 {idn['both_sides']} \u6761\u3002"]
    return [f"- **{row}**: matrix 2 per-amount category agreement {_s(m2['amounts'])}; claims left after R1 and R2 "
            f"with no comparable amount (not in matrix 2) {m2['left_out_no_eligible_amount']} (of them compared at claim "
            f"level {m2['left_out_no_eligible_amount_claim_level']}).",
            f"  Boundary: R1 (reference Unclear) {b['R1']['claims']} claims, not sent {b['R1']['not_sent']}; R2 (reference "
            f"Other) {b['R2']['claims']}, not sent {b['R2']['not_sent']}; R1 or R2 {b['R1_or_R2']['claims']}, not sent "
            f"{b['R1_or_R2']['not_sent']}. Of the {b['R2']['claims']} claims whose category the reference itself cannot "
            f"settle, the system gave {b['R2']['not_sent']} a category without any flag ({b['R2_not_sent_specific_category']} "
            f"of them a specific category, not Other or No charge named). PENDING amounts {b['R3_pending_amounts']}, in "
            f"{b['R3_claims_with_pending']} claims.",
            f"  Identity: 3a positives {idn['m3a_positives']} = positive on 3-number or 3-category "
            f"{idn['union_number_or_category']} + only a PENDING category condition {idn['only_pending_category']}; "
            f"positive on both sides {idn['both_sides']}."]


def render(results: dict[str, dict], lang: str) -> str:
    md = ["| " + " | ".join(HEAD[lang]) + " |", "|" + "---|" * len(HEAD[lang])]
    for row, res in results.items():
        md += [matrix_line(row, m, res[m], lang) for m in MATRICES]
    md.append("")
    for row, res in results.items():
        md += extra_lines(row, res, lang)
    return "\n".join(md) + "\n"


# --------------------------------------------------------------------------------------------------- dev
def dev() -> dict:
    import final_check as F
    sys.path.insert(0, str(ROOT / "scratch" / "eval"))
    import t51_dev_rescore as T
    key, item_of_record, _ = T.pack_key()
    raw = T.load_layer("raw")
    view, _fine, ann_rows = T.reference(raw, item_of_record)
    side, info = T.side_for(D3_RUN, key, ann_rows)
    points = stage_points([D3_RUN])
    tuned = T.tuning_records()
    nt = [item_of_record[rid] for rid in raw if rid not in tuned]
    res = {"D3": split(view, side, key, points), "D3-61": split(view, side, key, points, nt)}
    t51 = T.OUT / "rows.json"                  # task 51's D3 / D3-61 routing, if present: must be 3a
    check = {}
    if t51.exists():
        rows = json.loads(t51.read_text())["rows"]
        for r in ("D3", "D3-61"):
            check[r] = [rows[r][k] for k in ("TP", "FP", "FN", "TN")] == [res[r]["m3a"][k] for k in ("TP", "FP", "FN", "TN")]
        if not all(check.values()):
            raise SystemExit(f"3a differs from task 51's rows.json: {check}")
    F.ensure_ignored(OUT_DEV)
    out = {"run": D3_RUN, "side_info": info, "t51_check": check, "rows": res}
    (OUT_DEV / "dev.json").write_text(json.dumps(out, indent=1, default=str))
    for lang in ("zh", "en"):
        (OUT_DEV / f"table.{lang}.md").write_text(render(res, lang))
    return out


# --------------------------------------------------------------------------------------------------- test
def test(a: argparse.Namespace) -> dict:
    import disagreements as D
    import final_check as F
    work = a.work.resolve()
    groups_dir = (a.groups or (a.work / "groups")).resolve()
    out = (a.out or (a.work / "t52")).resolve()
    F.ensure_ignored(out)
    runs = {}
    for spec in a.group_run:
        name, _, r = spec.partition("=")
        runs[name] = r
    if "sonnet" not in runs:
        raise SystemExit("--group-run sonnet=<run>,<run> is needed (the reference is grouped on the sonnet runs)")
    D.bind(argparse.Namespace(cmd="final", work=work, run=runs["sonnet"], group_run=a.group_run))
    key, side_s, view, fine = D.load(work, runs["sonnet"], a.reference)
    groups = json.loads((groups_dir / "groups.json").read_text())["groups"]
    now = D.build_groups(key, side_s, view, fine)
    if [(g["group_id"], g["members"]) for g in now] != [(g["group_id"], g["members"]) for g in groups]:
        raise SystemExit("groups.json does not match the runs and reference given")
    cls = D.read_classification(groups_dir / "classification_filled.csv", groups)
    variants = {"A": D.resolve_with_codes(view, side_s, key, groups, cls, False, fine)[0]}
    if any(c["resolution"] == "REPORT_BOTH" for c in cls.values()):
        variants["B"] = D.resolve_with_codes(view, side_s, key, groups, cls, True, fine)[0]
    final = groups_dir / "final_tables.json"
    final_t = json.loads(final.read_text()).get("group_results", {}) if final.exists() else {}
    res, check = {}, {}
    for name in ("sonnet", "local", "hybrid"):
        if name not in runs:
            continue
        rl = [r.strip() for r in runs[name].split(",") if r.strip()]
        gside = F.system_sides(runs[name])
        if any(key[i]["explanation"] not in gside for i in variants["A"]):
            raise SystemExit(f"group {name}: reference items are missing from its runs")
        points = stage_points(rl)
        for v, ref in variants.items():
            res[f"{name} {v}"] = split(ref, gside, key, points)
            ft = ((final_t.get(name) or {}).get("variants") or {}).get(v)
            if ft:
                rt = ft["tables"]["routing"]
                check[f"{name} {v}"] = ([rt[k] for k in ("TP", "FP", "FN", "TN")]
                                        == [res[f"{name} {v}"]["m3a"][k] for k in ("TP", "FP", "FN", "TN")])
    if check and not all(check.values()):
        raise SystemExit(f"3a differs from the final table (final_tables.json): {check}")
    o = {"label": "post-test supplement (task 52); the primary result is the mixed matrix of the final table",
         "variants": sorted(variants), "checked_against_final_tables": check, "rows": res}
    (out / "split_matrices.json").write_text(json.dumps(o, indent=1, default=str))
    md = ("# Task 52: three matrices (post-test supplement)\n\nThe primary result is the mixed matrix of the final table "
          "(3a); the rows below are a breakdown added after the test. Definitions: "
          "docs/eval/t52_split_definitions.en.md.\n\n3a checked against final_tables.json: "
          + (", ".join(f"{k} {'equal' if v else 'DIFFERS'}" for k, v in check.items()) or "final_tables.json not found")
          + "\n\n" + render(res, "en"))
    (out / "split_matrices.md").write_text(md)
    return {"md": md, "out": out}


# --------------------------------------------------------------------------------------------------- rehearse
def rehearse(log: Path) -> str:
    import shutil
    sys.path[:0] = [str(ROOT / "scratch" / "final"), str(ROOT / "tests")]
    import rehearse_test_day as RH
    import t38_chain as C
    d = RH.rehearse(log, keep=True)
    c = Path(d["clone"])
    try:
        runs = {g: ",".join(d["manifests"][(g, h)]["run_id"] for h in (1, 2)) for g in ("sonnet", "local", "hybrid")}
        work = "data/interim/rehearsal/work"
        args = ["test", "--work", work, "--reference", "data/interim/rehearsal/import/reference_answers.csv",
                "--groups", "data/interim/rehearsal/groups", "--out", "data/interim/rehearsal/t52"]
        args += [x for g in ("sonnet", "local", "hybrid") for x in ("--group-run", f"{g}={runs[g]}")]
        r = C.py(c, str(HERE), *args, check=False)
        (log / "t52-test.txt").write_text(f"return code {r.returncode}\n\n{r.stdout}\n{r.stderr}")
        if r.returncode:
            raise SystemExit(f"t52 test on the rehearsal clone failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
        again = C.py(c, str(HERE), *args, check=False)          # repeatable: the same tables a second time
        if again.stdout != r.stdout:
            raise SystemExit("a second run printed different tables")
        status = C.git(c, "status", "--porcelain", "--untracked-files=no")
        return r.stdout + f"\n(second run: identical output; tracked files changed in the clone: {status or 'none'})\n"
    finally:
        shutil.rmtree(c.parent, ignore_errors=True)


# --------------------------------------------------------------------------------------------------- selftest
def selftest() -> None:
    """Invented claims, one per case: the split by suffix, R1 / R2 / R3, eligible amounts, the identity."""
    from decimal import Decimal

    def cell(money=True, claim="COUNTED", category=""):
        return {"is_money": money, "claim": claim, "category": category}

    def sysc(claim="COUNTED", cats=(), money=True):
        return {"is_money": money, "claim": claim, "categories": set(cats)}

    def side(view, total, sent=True, page="PARSED_FLAGGED", text="FUEL CHARGE", rows=None):
        rows = rows or [((0, 1), n, "10.00") for n in view]
        return {"view": view, "sum": Decimal(total), "rows": rows, "text": text, "pks": ["a"], "sent": sent,
                "parse_state": page, "result": {}}

    cases = {
        # number misread (claim differs), category agrees: m1 +, m2 -, 3num +, 3cat -
        "num": (side({"#1": sysc(cats={"FUEL"}), "#2": sysc(cats={"FUEL"})}, "20.00", sent=False, page="PARSED"),
                {"#1": cell(category="FUEL"), "#2": cell(claim="NOT_COUNTED")}),
        # category misread on a certain label: m2 +, 3cat +
        "cat": (side({"#1": sysc(cats={"ACCESSORIAL"})}, "10.00"), {"#1": cell(category="FUEL")}),
        # PENDING amount only differs: 3a +, neither side; not in m2 (no eligible amount)
        "pend": (side({"#1": sysc(cats={"FUEL"})}, "10.00", sent=False, page="PARSED"), {"#1": cell(category="PENDING")}),
        # reference Other: R2, G4, 3cat +; not sent with a specific category
        "other": (side({"#1": sysc(cats={"FUEL"})}, "10.00", sent=False, page="PARSED"), {"#1": cell(category="OTHER")}),
        # reference Unclear: R1, G1, 3num +; not in m1 / m2
        "unclear": (side({"#1": sysc(cats={"FUEL"})}, "10.00"), {"#1": cell(claim="UNCLEAR")}),
        # all agree, NO_CHARGE_NAMED reference: G3 (3cat +), eligible amount agrees (m2 -)
        "ncn": (side({"#1": sysc(cats={"NO_CHARGE_NAMED"})}, "10.00"), {"#1": cell(category="NO_CHARGE_NAMED")}),
    }
    key = {k: {"explanation": k} for k in cases}
    sides = {k: v[0] for k, v in cases.items()}
    refs = {k: v[1] for k, v in cases.items()}
    pts = {"cat": {"charge"}, "unclear": {"counted"}, "ncn": {"charge", "value"}}
    rows = {k: claim_row(sides[k], refs[k], pts.get(k, set())) for k in cases}
    assert rows["num"]["pos"] == {"m1": True, "m2": False, "m3a": True, "m3num": True, "m3cat": False}, rows["num"]
    assert rows["num"]["in"]["m2"] and rows["num"]["eligible"] == 1
    assert rows["cat"]["pos"] == {"m1": False, "m2": True, "m3a": True, "m3num": False, "m3cat": True}
    assert rows["pend"]["only_pending"] and not rows["pend"]["in"]["m2"] and rows["pend"]["pending"] == 1
    assert rows["other"]["r2"] and not rows["other"]["in"]["m2"] and rows["other"]["pos"]["m3cat"]
    assert rows["other"]["other_specific"] and not rows["other"]["sent"]
    assert rows["unclear"]["r1"] and not rows["unclear"]["in"]["m1"] and rows["unclear"]["pos"]["m3num"]
    assert rows["ncn"]["pos"]["m3cat"] and not rows["ncn"]["pos"]["m2"] and rows["ncn"]["in"]["m2"]
    assert rows["ncn"]["num_stage"] and rows["ncn"]["cat_stage"]
    res = split(refs, sides, key, pts)
    assert res["m1"]["claims"] == 5 and res["m1"]["positives"] == 1 and res["m1"]["silent_misreads"] == 1
    assert res["m2"]["claims"] == 3 and (res["m2"]["TP"], res["m2"]["FN"]) == (1, 0)
    assert res["m2"]["amounts"]["k"] == 2 and res["m2"]["amounts"]["n"] == 3
    assert res["identity"] == {"m3a_positives": 6, "union_number_or_category": 5, "only_pending_category": 1,
                               "both_sides": 0, "holds": True}, res["identity"]
    b = res["boundary"]
    assert b["R1"] == {"claims": 1, "not_sent": 0} and b["R2"] == {"claims": 1, "not_sent": 1}
    assert b["R2_not_sent_specific_category"] == 1 and b["R3_pending_amounts"] == 1
    sh = res["m3a"]["share"]
    assert (sh["sent"]["k"], sh["number_stage"]["k"], sh["category_stage"]["k"], sh["both_stages"]["k"],
            sh["stage_not_shown"]["k"]) == (3, 2, 2, 1, 0), sh
    assert "| s | 3-number |" in render({"s": res}, "en")
    print("selftest passed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("dev")
    t = sp.add_parser("test")
    t.add_argument("--work", type=Path, required=True)
    t.add_argument("--reference", type=Path, required=True)
    t.add_argument("--group-run", action="append", required=True, metavar="GROUP=RUN[,RUN]")
    t.add_argument("--groups", type=Path)
    t.add_argument("--out", type=Path)
    r = sp.add_parser("rehearse")
    r.add_argument("--log", type=Path, default=ROOT / "data" / "interim" / "t52" / "rehearsal")
    sp.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "dev":
        res = dev()
        print(json.dumps({"run": res["run"], "side_info": res["side_info"], "t51_check": res["t51_check"]}))
        print(render(res["rows"], "zh"))
    elif a.cmd == "test":
        print(test(a)["md"])
    elif a.cmd == "rehearse":
        print(rehearse(a.log))
    else:
        selftest()


if __name__ == "__main__":
    main()
