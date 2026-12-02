"""Task 26 section 5: the disagreements between the system and the reference, grouped first and judged by group
(method docs/eval/final_check_method.md section 5.3), then the final tables (section 4, with 5.2 and 5.3). No model
call. Every path is an argument; all output goes under --out, which must be git-ignored (it holds text).

  group  --work <pack work dir> --run <run> --reference <reference_answers.csv> --out <dir>
         Compares every claim of the reference with the system's reading (the G8 conditions,
         final_check.differences). Each differing number goes to exactly one group, by the first condition that holds:
           money     the reference and the system differ on whether the number is money
           claim     counted / not counted / credit differ (the reference's reason is kept: NOT_HISTORY, NOT_TOTAL, ...)
           category  both count the amount, the reference's category is not among the system's
         and a claim whose numbers all agree but whose counted sum differs goes to the group `sum`.
         The group key is (condition, system value, reference value). Writes:
           groups.json                  every group with its members (item, number)
           groups.csv / groups.md       per group: items, numbers, the phrasings it gathers on (the three words before
                                        the number, digits as #), example item ids
           classification_template.csv  one row per group, to fill in (below)
  final  --work --run --reference --classification <filled template> --import-report <import_report.json> --out
         [--group-run sonnet=<run>,<run> --group-run local=<run>,<run> --group-run hybrid=<run>,<run>]
         Reads the filled classification, applies it to the reference, and writes final_tables.json and
         final_summary.md (counts only; may be copied into a tracked report). Task 37 (method 7): with --group-run,
         every group (its two halves) is scored against the same resolved reference (variant A): routing with recall,
         the four outcome cells, by flag type and by the model of the final reading, and the balance amounts
         (outcomes.py).

--run takes one run id or several, comma-separated (task 37: the two halves of the sonnet group). Grouping and
classification (method 5.3) are done once, on the sonnet group's disagreements (method 7.2); the resolved reference
is then the same for every group.

Filling the classification (one row per group):
  class              INTERPRETATION | CODEX_SYSTEMATIC | PIPELINE_SYSTEMATIC | ISOLATED
  guideline_settles  YES | NO (INTERPRETATION only: does the annotation guide decide it?)
  resolution         INTERPRETATION + YES: KEEP_REFERENCE or USE_SYSTEM (what the guide says)
                     INTERPRETATION + NO:  REPORT_BOTH (may be left empty); listed as a definition the client must confirm
                     CODEX_SYSTEMATIC:     USE_SYSTEM (may be left empty) or FIXED with fixed_value
                     PIPELINE_SYSTEMATIC, ISOLATED: KEEP_REFERENCE (may be left empty); never changes the reference
  fixed_value        only with FIXED: for money / claim groups NOT_MONEY, a claim code (NOT_HISTORY, CREDIT, ...) or
                     COUNTED:<CATEGORY>; for category groups a category code
The group `sum` can only be KEEP_REFERENCE (no single number to change).

Variants: A = the reference after every KEEP / USE_SYSTEM / FIXED; B = A with the REPORT_BOTH groups taking the
system's value. B is computed only when a REPORT_BOTH group exists.

Trial (dev):
  uv run python scratch/final/disagreements.py group --work data/interim/final_trial/dev --run devFullT19routed-055d \
      --reference data/interim/t26/dev/import/reference_answers.csv --out data/interim/t26/dev/groups
  uv run python scratch/final/disagreements.py final ... --classification <filled> --import-report <import_report.json>
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import final_check as F  # noqa: E402
from annot_schema import CATEGORY, CLAIM, CLAIM_COARSE  # noqa: E402

CLASSES = ("INTERPRETATION", "CODEX_SYSTEMATIC", "PIPELINE_SYSTEMATIC", "ISOLATED")
RESOLUTIONS = ("KEEP_REFERENCE", "USE_SYSTEM", "FIXED", "REPORT_BOTH")
TEMPLATE_COLUMNS = ["group_id", "condition", "system_value", "reference_value", "items", "numbers", "typical_phrasing",
                    "example_items", "class", "guideline_settles", "resolution", "fixed_value", "note"]
WORD = re.compile(r"[A-Z#]+")
# task 49 (F01 / E-01, method section 12): the group of the claims whose number table the spaced-number step rebuilt
# and whose counted sum differs from the reference's (claim level; like `sum`, it can only be KEEP_REFERENCE)
SPACED_SUM = "sum differs (table rebuilt by the spaced-number step)"


# --------------------------------------------------------------------------------------------------- inputs
def load(work: Path, run: str, reference: Path) -> tuple[dict, dict, dict, dict]:
    """key, system side, the reference in the comparison vocabulary (item -> number -> cell) and the reference's own
    claim codes (item -> number -> NOT_HISTORY / ...)."""
    key = json.loads((work / "key.json").read_text())["items"]
    ans = F.read_answers(reference, F._pack_items(work))
    side = F.system_sides(run)
    missing = [i for i in ans if key[i]["explanation"] not in side]
    if missing:
        raise SystemExit(f"{len(missing)} reference items are not in run {run}, e.g. {missing[:3]}")
    view = {i: F.external_view(a) for i, a in ans.items()}
    fine = {i: {n: (c["claim"] or ("NOT_MONEY:" + c["what"])) for n, c in a["numbers"].items()} for i, a in ans.items()}
    return key, side, view, fine


def sys_cell(e: dict, nid: str) -> dict:
    return e["view"].get(nid) or {"is_money": None, "claim": "MISSING", "categories": set()}


def condition(h: dict, m: dict) -> str | None:
    """The first G8 condition that holds for one number (None when the number agrees)."""
    if h["claim"] == "UNCLEAR":
        return None
    if h["is_money"] != m["is_money"]:
        return "money"
    if h["claim"] != m["claim"]:
        return "claim"
    if h["claim"] == "COUNTED" and h["category"] and h["category"] not in m["categories"]:
        return "category"
    return None


def values(cond: str, h: dict, fine: str, m: dict) -> tuple[str, str]:
    """(system value, reference value) of one differing number, as shown in the group key."""
    if cond == "money":
        return ("money" if m["is_money"] else "no answer" if m["is_money"] is None else "not money",
                "money:" + fine if h["is_money"] else fine.replace("NOT_MONEY:", "not money:"))
    if cond == "claim":
        return (m["claim"], fine)
    return (" + ".join(sorted(m["categories"])), h["category"])


def context(text: str, span, raw: str) -> str:
    """The three words before the number, upper case, digits as #."""
    s, _ = span
    if text[s:s + len(raw)] != raw:
        k = text.find(raw)
        s = k if k >= 0 else s
    words = WORD.findall(re.sub(r"\d+", "#", text[:s].upper()))
    return " ".join(words[-3:]) or "(start of text)"


# --------------------------------------------------------------------------------------------------- group
def build_groups(key: dict, side: dict, view: dict, fine: dict) -> list[dict]:
    groups: dict[tuple, dict] = {}
    for iid, ref in sorted(view.items()):
        e = side[key[iid]["explanation"]]
        if e.get("table_changed"):                # task 49 (method section 12): claim level only
            if F.differences(e, ref):
                g = groups.setdefault(("sum", SPACED_SUM, ""), {"condition": "sum", "system_value": SPACED_SUM,
                                                               "reference_value": "", "members": [], "phrasing": Counter()})
                g["members"].append([iid, ""])
                g["phrasing"]["(whole claim)"] += 1
            continue
        spans = {nid: (sp, raw) for sp, nid, raw in e["rows"]}
        cells = 0
        for nid, h in ref.items():
            m = sys_cell(e, nid)
            cond = condition(h, m)
            if cond is None:
                continue
            cells += 1
            sv, rv = values(cond, h, fine[iid][nid], m)
            g = groups.setdefault((cond, sv, rv), {"condition": cond, "system_value": sv, "reference_value": rv,
                                                    "members": [], "phrasing": Counter()})
            g["members"].append([iid, nid])
            sp, raw = spans.get(nid, ((0, 0), ""))
            g["phrasing"][context(e["text"], sp, raw)] += 1
        if not cells and "sum" in F.differences(e, ref):
            g = groups.setdefault(("sum", "differs", ""), {"condition": "sum", "system_value": "differs",
                                                           "reference_value": "", "members": [], "phrasing": Counter()})
            g["members"].append([iid, ""])
            g["phrasing"]["(whole claim)"] += 1
    out = sorted(groups.values(), key=lambda g: (-len(g["members"]), g["condition"], g["system_value"], g["reference_value"]))
    for k, g in enumerate(out, 1):
        items = sorted({i for i, _ in g["members"]})
        g.update({"group_id": f"G{k:02d}", "items": len(items), "numbers": sum(1 for _, n in g["members"] if n),
                  "example_items": items[:5], "typical_phrasing": g["phrasing"].most_common(3)})
        g["phrasing"] = dict(g["phrasing"])
    return out


def write_group_files(out: Path, groups: list[dict], n_items: int, n_disagree: int) -> None:
    (out / "groups.json").write_text(json.dumps({"items_compared": n_items, "items_disagreeing": n_disagree,
                                                 "groups": groups}, indent=1))
    rows = [[g["group_id"], g["condition"], g["system_value"], g["reference_value"], g["items"], g["numbers"],
             "; ".join(f"{p} ({c})" for p, c in g["typical_phrasing"]), " ".join(g["example_items"]),
             "", "", "", "", ""] for g in groups]
    for name in ("groups.csv", "classification_template.csv"):
        with (out / name).open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(TEMPLATE_COLUMNS)
            w.writerows(rows)
    md = [f"# Disagreements by group", "", f"{n_disagree} of {n_items} claims differ from the reference.", "",
          "| Group | Condition | System | Reference | Items | Numbers | Typical phrasing | Examples |",
          "|---|---|---|---|---|---|---|---|"]
    md += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} | {r[7]} |" for r in rows]
    (out / "groups.md").write_text("\n".join(md) + "\n")


# --------------------------------------------------------------------------------------------------- final
def read_classification(path: Path, groups: list[dict]) -> dict[str, dict]:
    by = {g["group_id"]: g for g in groups}
    out, problems = {}, []
    with path.open(newline="") as f:
        for k, r in enumerate(csv.DictReader(f), 2):
            r = {c: (r.get(c) or "").strip() for c in TEMPLATE_COLUMNS}
            gid = r["group_id"]
            if gid not in by:
                problems.append(f"line {k}: group {gid!r} is not in groups.json")
                continue
            g, cl, gs, res, fv = by[gid], r["class"], r["guideline_settles"].upper(), r["resolution"].upper(), r["fixed_value"]
            if cl not in CLASSES:
                problems.append(f"{gid}: class {cl!r} (allowed: {', '.join(CLASSES)})")
                continue
            if res and res not in RESOLUTIONS:
                problems.append(f"{gid}: resolution {res!r}")
                continue
            if cl == "INTERPRETATION":
                if gs not in ("YES", "NO"):
                    problems.append(f"{gid}: INTERPRETATION needs guideline_settles YES or NO")
                elif gs == "YES" and res not in ("KEEP_REFERENCE", "USE_SYSTEM"):
                    problems.append(f"{gid}: the guide settles it, so resolution is KEEP_REFERENCE or USE_SYSTEM")
                elif gs == "NO":
                    if res not in ("", "REPORT_BOTH"):
                        problems.append(f"{gid}: the guide does not settle it, so both ways are reported (REPORT_BOTH)")
                    res = "REPORT_BOTH"
            elif cl == "CODEX_SYSTEMATIC":
                res = res or "USE_SYSTEM"
                if res not in ("USE_SYSTEM", "FIXED"):
                    problems.append(f"{gid}: a systematic error of Codex is corrected (USE_SYSTEM or FIXED)")
                if res == "FIXED" and not valid_fixed(g["condition"], fv):
                    problems.append(f"{gid}: fixed_value {fv!r} is not valid for a {g['condition']} group")
            else:
                if res not in ("", "KEEP_REFERENCE"):
                    problems.append(f"{gid}: {cl} never changes the reference (KEEP_REFERENCE)")
                res = "KEEP_REFERENCE"
            if g["condition"] == "sum" and res not in ("KEEP_REFERENCE",):
                problems.append(f"{gid}: a sum-only group has no number to change; class it so it keeps the reference")
            out[gid] = {"class": cl, "guideline_settles": gs if cl == "INTERPRETATION" else "", "resolution": res,
                        "fixed_value": fv if res == "FIXED" else "", "note": r["note"]}
    problems += [f"{gid}: not classified" for gid in by if gid not in out]
    if problems:
        raise SystemExit("classification rejected:\n  " + "\n  ".join(problems))
    return out


def valid_fixed(cond: str, fv: str) -> bool:
    if cond == "category":
        return fv in CATEGORY
    if fv == "NOT_MONEY" or (fv in CLAIM and fv != "COUNTED"):
        return True
    return fv.startswith("COUNTED:") and fv.split(":", 1)[1] in CATEGORY


def changed_cell(h: dict, m: dict, cond: str, resolution: str, fv: str) -> dict:
    """The reference cell after USE_SYSTEM or FIXED."""
    if resolution == "USE_SYSTEM":
        if m["claim"] == "MISSING" or m["is_money"] is None:
            return dict(h)                    # the system gave no answer for this number: nothing to take
        if cond == "category":
            return dict(h, category=sorted(m["categories"])[0])
        return {"is_money": m["is_money"], "claim": m["claim"],
                "category": sorted(m["categories"])[0] if m["claim"] == "COUNTED" else ""}
    if cond == "category":
        return dict(h, category=fv)
    if fv == "NOT_MONEY":
        return {"is_money": False, "claim": "NOT_COUNTED", "category": ""}
    if fv.startswith("COUNTED:"):
        return {"is_money": True, "claim": "COUNTED", "category": fv.split(":", 1)[1]}
    return {"is_money": True, "claim": CLAIM_COARSE[fv], "category": ""}


def resolve(view: dict, side: dict, key: dict, groups: list[dict], cls: dict, both_as_system: bool) -> dict:
    return resolve_with_codes(view, side, key, groups, cls, both_as_system, None)[0]


def resolve_with_codes(view: dict, side: dict, key: dict, groups: list[dict], cls: dict, both_as_system: bool,
                       fine: dict | None) -> tuple[dict, dict]:
    """The resolved reference (coarse cells) and, task 38 (audit A07), the resolved reference's own claim codes:
    a cell the resolution changed takes the code of its new value (COUNTED, CREDIT, UNCLEAR, NOT_MONEY:, the FIXED
    claim code such as NOT_TOTAL, or NOT_COUNTED when the system's value carries no reason), so the balance table
    judges the reference after the resolution, not the raw answers."""
    ref = {i: {n: dict(c) for n, c in v.items()} for i, v in view.items()}
    codes = {i: dict(v) for i, v in (fine or {}).items()}
    for g in groups:
        c = cls[g["group_id"]]
        res = c["resolution"]
        if res == "REPORT_BOTH":
            res = "USE_SYSTEM" if both_as_system else "KEEP_REFERENCE"
        if res == "KEEP_REFERENCE":
            continue
        for iid, nid in g["members"]:
            if not nid:
                continue
            m = sys_cell(side[key[iid]["explanation"]], nid)
            new = changed_cell(ref[iid][nid], m, g["condition"], res, c["fixed_value"])
            fv = c["fixed_value"] if res == "FIXED" else ""
            if new != ref[iid][nid] or (fv and g["condition"] != "category"):
                # a FIXED claim code is the cell's code even when the coarse cell does not change (NOT_HISTORY ->
                # NOT_TOTAL are both "not counted")
                codes.setdefault(iid, {})[nid] = (
                    "NOT_MONEY:" if not new["is_money"] else new["claim"] if new["claim"] in ("COUNTED", "CREDIT", "UNCLEAR")
                    else (fv if fv in CLAIM else "NOT_COUNTED"))
            ref[iid][nid] = new
    return ref, codes


def number_agreement(ref: dict, side: dict, key: dict) -> dict:
    """Agreement per number; the claims whose table the spaced-number step rebuilt are left out (task 49: compared at
    claim level, table_changed_by_spaced_step)."""
    money, claim, cat = [0, 0], [0, 0], [0, 0]
    for iid, cells in ref.items():
        e = side[key[iid]["explanation"]]
        if e.get("table_changed"):
            continue
        for nid, h in cells.items():
            if h["claim"] == "UNCLEAR":
                continue
            m = sys_cell(e, nid)
            money[0] += h["is_money"] == m["is_money"]
            money[1] += 1
            if h["is_money"]:
                claim[0] += h["claim"] == m["claim"]
                claim[1] += 1
            if h["claim"] == "COUNTED" and m["claim"] == "COUNTED" and h["category"]:
                cat[0] += h["category"] in m["categories"]
                cat[1] += 1
    rate = lambda a: {"agree": a[0], "n": a[1], "percent": round(100 * a[0] / a[1], 1) if a[1] else None}  # noqa: E731
    return {"money": rate(money), "claim_where_reference_is_money": rate(claim), "category_where_both_count": rate(cat)}


def tables(ref: dict, side: dict, key: dict, reviewed: dict, fine: dict | None = None) -> dict:
    group_of = {i: ("reviewed_" + reviewed[i].lower()) if i in reviewed else "not_reviewed" for i in ref}
    t = F.final_tables(ref, side, key, group_of)
    t.pop("_rows")
    t.pop("routing_without_unadjudicated_disagreements", None)
    t.pop("hidden_error_estimate", None)
    t["numbers"] = number_agreement(ref, side, key)
    t["shipment_new_total_equal"] = F.shipment_totals(ref, side, key, fine)
    t["claims_differing"] = sum(1 for i, r in ref.items() if F.differences(side[key[i]["explanation"]], r))
    t["table_changed_by_spaced_step"] = table_changed_summary(ref, side, key)
    return t


def table_changed_summary(ref: dict, side: dict, key: dict) -> dict:
    """Task 49 (F01 / E-01, method section 12): the claims of this group whose number table the spaced-number step
    rebuilt, compared at claim level: counted sum equal to the reference's or not (Unclear apart), sent for review or
    passed (the page state, as the four cells), and the silent misreads among them (sum differs, passed)."""
    import outcomes as O
    c = Counter()
    for iid, r in ref.items():
        e = side[key[iid]["explanation"]]
        if not e.get("table_changed"):
            continue
        c["claims"] += 1
        rs = F.ref_sum(r, F.reference_rows(e))
        sent = O.sent_for_review(e)
        c["sent_for_review"] += sent
        if rs is None:
            c["reference_unclear"] += 1
        elif rs == e["sum"]:
            c["sum_equal"] += 1
        else:
            c["sum_differs"] += 1
            c["sum_differs_sent" if sent else "silent_misread"] += 1
    keys = ("claims", "sum_equal", "sum_differs", "sum_differs_sent", "silent_misread", "reference_unclear",
            "sent_for_review")
    return {k: c[k] for k in keys}


def summary_md(res: dict) -> str:
    """The final table (task 38, audits A10 / F-09; method sections 4, 7 and 8): silent misreads first, for every
    group and variant; then per group and variant the four cells and the full metrics; the targets; the limits.
    Words of the review page only (claim, passed, sent for review, New total). Counts only."""
    import report_final as RF
    return RF.render(res)


def final(a: argparse.Namespace, key: dict, side: dict, view: dict, fine: dict) -> dict:
    out = a.out.resolve()
    gj = json.loads((out / "groups.json").read_text())
    groups = gj["groups"]
    now = build_groups(key, side, view, fine)
    if [(g["group_id"], g["members"]) for g in now] != [(g["group_id"], g["members"]) for g in groups]:
        raise SystemExit("groups.json does not match the run and reference given: run `group` again")
    cls = read_classification(a.classification, groups)
    imp = json.loads(a.import_report.read_text())
    reviewed = imp.get("reviewed_items", {})
    ref_a, fine_a = resolve_with_codes(view, side, key, groups, cls, False, fine)
    variants = {"A": (ref_a, fine_a)}
    if any(c["resolution"] == "REPORT_BOTH" for c in cls.values()):
        variants["B"] = resolve_with_codes(view, side, key, groups, cls, True, fine)
    res = {"reference_wording": "external annotation by a different model family (Codex), its not-sure items and a "
                                "random sample of its confident items reviewed by one team member, disagreements "
                                "resolved by group (method 5.3)",
           "variant_A": tables(ref_a, side, key, reviewed, fine_a)}
    if "B" in variants:
        res["variant_B"] = tables(variants["B"][0], side, key, reviewed, variants["B"][1])
    res["before_resolution"] = {"claims_differing": gj["items_disagreeing"], "claims": gj["items_compared"]}
    res["groups"] = [{k: g[k] for k in ("group_id", "condition", "system_value", "reference_value", "items", "numbers")}
                     | cls[g["group_id"]] for g in groups]
    per = defaultdict(lambda: {"groups": 0, "items": 0, "numbers": 0})
    for g in res["groups"]:
        per[g["class"]]["groups"] += 1
        per[g["class"]]["items"] += g["items"]
        per[g["class"]]["numbers"] += g["numbers"]
    res["per_class"] = dict(per)
    res["open_definitions"] = [g["group_id"] for g in res["groups"] if g["resolution"] == "REPORT_BOTH"]
    res["codex_error_when_confident"] = imp["codex_error_when_confident"]
    if getattr(a, "group_run", None):            # tasks 37 and 38 (A07): every group against every variant
        import outcomes as O
        res["group_results"] = {}
        for spec in a.group_run:
            name, _, runs = spec.partition("=")
            gside = F.system_sides(runs)
            missing = [i for i in ref_a if key[i]["explanation"] not in gside]
            if missing:
                raise SystemExit(f"group {name}: {len(missing)} reference items are not in runs {runs}")
            res["group_results"][name] = {"runs": runs.split(","), "variants": {
                v: {"tables": tables(r, gside, key, reviewed, fc), "outcomes": O.outcome_table(r, gside, key, fc)}
                for v, (r, fc) in variants.items()}}
    res["import"] = {k: imp[k] for k in ("split", "answers_sha256", "review", "corrections", "unconverted")}
    import manifests as MF                        # task 41 (N-02): the commit the scoring ran on
    import run_test_once as RT
    res["scored_with"] = {"head": MF.head(), "frozen_commit": RT.frozen_commit()}
    (out / "final_tables.json").write_text(json.dumps(res, indent=1, default=str))
    (out / "final_summary.md").write_text(summary_md(res))
    return res


def bind(a: argparse.Namespace) -> None:
    """Task 38 (audits A06 / F-05, F-16): on the test split, the runs scored are the six committed runs. Every check
    of manifests.verify (six committed manifests, the same frozen commit, test split and rules, the same shipments per
    half, the output checksums, the group of every record, each claim of the pack in exactly one half); --run must
    be the sonnet group's two runs; `final` needs --group-run for exactly the three groups with their runs; the pack's
    number ids equal every run's number table. Task 41: also the frozen tree (N-02: the scoring code is the frozen
    code), the identity fields (R04) and the exact coverage (R01: the two halves of each group hold the pack's claims,
    none missing, none extra, each once; the manifests' counts are the runs' counts; the pack and the key agree).
    Outside the test split (trials) only the group names are checked."""
    import manifests as MF
    work = a.work.resolve()
    key = json.loads((work / "key.json").read_text())
    group_runs = getattr(a, "group_run", None)
    if key["split"] != "test":
        MF.check_group_names(group_runs)
        return
    ms = MF.verify(key["items"], F._pack_items(work))
    if a.cmd == "final":
        MF.check_runs(ms, a.run, group_runs)
    elif sorted(MF._ids([r for r in a.run.split(",") if r.strip()])) != sorted(MF.runs_of(ms, "sonnet")):
        raise MF.ManifestError(f"--run must be the sonnet group's two runs {MF.runs_of(ms, 'sonnet')}")
    MF.pack_numbers_match(F._pack_items(work), key["items"], [m["run_id"] for g in ms.values() for m in g.values()])


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("group", "final"):
        p = sp.add_parser(name)
        p.add_argument("--work", type=Path, required=True)
        p.add_argument("--run", required=True)
        p.add_argument("--reference", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        if name == "final":
            p.add_argument("--classification", type=Path, required=True)
            p.add_argument("--import-report", type=Path, required=True)
            p.add_argument("--group-run", action="append", metavar="GROUP=RUN[,RUN]",
                           help="task 37: a group and its runs (both halves); repeat for each group")
    a = ap.parse_args(argv)
    F.ensure_ignored(a.out.resolve())
    bind(a)
    key, side, view, fine = load(a.work.resolve(), a.run, a.reference)
    if a.cmd == "group":
        groups = build_groups(key, side, view, fine)
        n_dis = sum(1 for i, r in view.items() if F.differences(side[key[i]["explanation"]], r))
        write_group_files(a.out.resolve(), groups, len(view), n_dis)
        print(json.dumps({"items_compared": len(view), "items_disagreeing": n_dis, "groups": len(groups),
                          "by_condition": dict(Counter(g["condition"] for g in groups for _ in g["members"]))}))
        return
    res = final(a, key, side, view, fine)
    print((a.out.resolve() / "final_summary.md").read_text())


if __name__ == "__main__":
    main()
