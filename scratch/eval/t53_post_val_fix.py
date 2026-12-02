"""Task 53: the post-test fix (send an uncertain category to a person), measured by replaying stored readings, as
docs/eval/post_val_fix_rules.en.md fixes it (committed before any evaluation). No model call, no cost, repeatable.

The rules are R-a (ITEM.CODE.MAPPING_UNCONFIRMED) and R-b (ITEM.CODE.OUTSIDE_EXAMPLES) of
src/freight_lineitems/category_review.py. A replay adds their flags to a copy of each stored claim (its reading, its
amounts and every other flag untouched), recomputes the claim's recommendation and page state, and scores the copy
with task 52's code (scratch/eval/t52_split_matrices.py: five matrices, review share by stage). The rule module, the
fix configuration (config/rules.yaml, flag_types.yaml, charge_map.yaml, taxonomy.yaml) and task 52's file are read
from the repository this file lives in; the scoring code is imported from the checkout in the current directory, as
task 52 does, so on the owner's machine the code that scores the test split is the frozen code of the main checkout.

Subcommands:
  dev        D3 (run t51devGoldSonnet-f587, the 101 annotated dev claims, reference = annotation as written) before and
             after R-a, R-b, R-a + R-b: five matrices; the full dev split (run devFullT19routed-055d, 908 claims)
             before and after: review share and share by stage; the choice of the rules file section 6
             -> data/interim/t53/dev.json, table.zh.md, table.en.md (counts only)
  test       the owner's post-test replay on the stored test-split readings (three groups x variants A and B), before
             and after the rule switched on in config/rules.yaml (all three candidates when none is): prints counts
             only; writes under --out (default <work>/t53); changes no manifest, final_tables.json or run folder
  rehearse   `test` on the test-day rehearsal clone (synthetic data), run from the clone as the owner will
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]                       # the repository this file lives in: the fix, its config, task 52's file
CHECKOUT = Path.cwd().resolve()              # the checkout whose scoring code and data are used
if not (CHECKOUT / "scratch" / "final" / "final_check.py").exists():
    raise SystemExit(f"run from a checkout of the repository (no scratch/final/final_check.py in {CHECKOUT})")
sys.path[:0] = [str(CHECKOUT / "scratch" / d) for d in ("final", "eval", "annotation", "autorun")]

FIRST_LINE = "post-test replay: the fix was designed after the test result was seen; not an independent test"
D3_RUN = "20261201-145459-t51devGoldSonnet-f587"
FULL_RUN = "20261115-170854-devFullT19routed-055d"
OUT_DEV = ROOT / "data" / "interim" / "t53"
OFF = {"unconfirmed_mapping": False, "outside_examples": False}
CANDIDATES = {"R-a": {"unconfirmed_mapping": True, "outside_examples": False},
              "R-b": {"unconfirmed_mapping": False, "outside_examples": True},
              "R-a+R-b": {"unconfirmed_mapping": True, "outside_examples": True}}
LIMIT_PP = 15.0
TIE_ORDER = ["R-a", "R-b", "R-a+R-b"]
SEND = ("attention", "return")
SEV_ORDER = {"attention": 0, "return": 1, "info": 2}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


T52 = _load("t53_t52", ROOT / "scratch" / "eval" / "t52_split_matrices.py")
CR = _load("t53_category_review", ROOT / "src" / "freight_lineitems" / "category_review.py")
NEW = set(CR.CODES)


def fix_config() -> dict:
    """Everything the two rules and their flags need, from this repository's config (not the scoring checkout's)."""
    cfg = {n: yaml.safe_load((ROOT / "config" / f"{n}.yaml").read_text())
           for n in ("rules", "flag_types", "charge_map", "taxonomy")}
    tax = cfg["taxonomy"]["codes"]
    return {"severity": {c: cfg["rules"]["flags"][c]["severity"] for c in CR.CODES},
            "types": {c: cfg["flag_types"]["codes"][c] for c in CR.CODES},
            "relations": {c: e["relation"] for c, e in cfg["charge_map"]["codes"].items()},
            "phrasings": {c: list(v.get("phrasings") or []) for c, v in tax.items()},
            "category_of": {c: v["category"] for c, v in tax.items()},
            "switches": CR.configured_switches(cfg["rules"]), "rules_version": cfg["rules"]["version"],
            "flag_types_version": cfg["flag_types"]["version"]}


# --------------------------------------------------------------------------------------------------- the replay
def new_flags(diags: list, fc: dict) -> list[dict]:
    """The flags of the two new codes, built field by field as disposition.flags_from builds a flag (severity from
    this repository's rules.yaml, type / point / reason from its flag_types.yaml, targets by flag_types.targets_of of
    the scoring checkout). `dev` checks they equal flags_from's own output where the importing package knows the codes."""
    from freight_lineitems.flag_types import _fill, targets_of
    by: dict[str, list] = {}
    for d in diags:
        by.setdefault(d.code, []).append(d)
    out = []
    for code, ds in by.items():
        t, sev = fc["types"][code], fc["severity"][code]
        targets, seen = [], set()
        for d in ds:
            sentence = _fill(t["reason"], [d.evidence])
            for x in targets_of(code, d, t["point"]):
                k = tuple(sorted(x.items()))
                if k not in seen:
                    seen.add(k)
                    targets.append(x | {"reason": sentence})
        out.append({"code": code, "severity": sev, "unconfigured": False, "origin": "CODE_RULE",
                    "paths": sorted({d.path for d in ds}), "evidence": [d.evidence for d in ds], "points_to": None,
                    "review_group": None, "review_type": t["type"] if sev in SEND else None,
                    "reason": _fill(t["reason"], [d.evidence for d in ds]) if sev in SEND else None,
                    "targets": targets})
    return out


def reflag(e: dict, switches: dict, fc: dict, shown: list | None, page: bool) -> tuple[dict, int]:
    """A copy of one stored claim with the new flags added (reading, amounts and other flags untouched), its
    recommendation recomputed and, when `page`, its page state. Returns (copy, number of new findings)."""
    from freight_lineitems.disposition import recommend
    from freight_lineitems.ledger import parse_state
    out = copy.deepcopy(e)
    f = e["facts"]
    if f.get("parse_status") != "PASSED_CHECKS" or not f.get("reading"):
        return out, 0
    nd = CR.review_diagnostics(f["reading"], switches=switches, relations=fc["relations"],
                               phrasings=fc["phrasings"], category_of=fc["category_of"])
    if not nd:
        return out, 0
    j = out["judgment"]
    j["diagnostics"] = list(j.get("diagnostics") or []) + [d.model_dump() for d in nd]
    j["flags"] = sorted(list(j["flags"]) + new_flags(nd, fc), key=lambda x: SEV_ORDER[x["severity"]])
    keep = j.get("rules_version")
    j |= recommend(j["flags"])
    j["rules_version"], j["t53_switches"] = keep, dict(switches)
    if page:
        j["parse_state"] = parse_state(out, shown)
    return out, len(nd)


def shown_on(ships: dict) -> dict[str, list]:
    """Shipment flags shown on each claim, as final_check.side_from_dir collects them."""
    from freight_lineitems.ledger import flag_claims
    shown: dict[str, list] = {}
    for sh in ships.values():
        for fl in sh.get("flags") or []:
            for d in flag_claims(sh, fl):
                shown.setdefault(d, []).append(fl)
    return shown


def points_of(ex: dict, ships: dict) -> dict[str, set]:
    """task 52's stage_points, on claims and shipments in memory."""
    from freight_lineitems.ledger import flag_claims
    out: dict[str, set] = {}
    for rid, e in ex.items():
        pts = out.setdefault(rid, set())
        for fl in e["judgment"]["flags"]:
            if fl.get("review_type"):
                pts |= {t.get("point") for t in fl.get("targets") or [] if t.get("point")}
    for sh in ships.values():
        for fl in sh.get("flags") or []:
            if fl.get("review_type"):
                p = {t.get("point") for t in fl.get("targets") or [] if t.get("point")}
                for d in flag_claims(sh, fl):
                    out.setdefault(d, set()).update(p)
    return out


def read_dir(rd: Path) -> tuple[dict, dict]:
    ex = {json.loads(x)["record_id"]: json.loads(x) for x in (rd / "records.jsonl").read_text().splitlines() if x.strip()}
    ships = {json.loads(x)["shipment_key"]: json.loads(x) for x in (rd / "shipments.jsonl").read_text().splitlines() if x.strip()}
    return ex, ships


def reflag_dir(src: Path, dst: Path, switches: dict, fc: dict) -> dict:
    """records.jsonl re-flagged and shipments.jsonl copied unchanged from a stored run folder into `dst` (a new
    folder; the stored one is only read). Returns counts."""
    ex, ships = read_dir(src)
    shown = shown_on(ships)
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    lines, n_claims, n_find = [], 0, 0
    for x in (src / "records.jsonl").read_text().splitlines():
        if not x.strip():
            continue
        e = json.loads(x)
        e2, k = reflag(e, switches, fc, shown.get(e["record_id"]), page=e["judgment"].get("parse_state") is not None)
        n_claims += bool(k)
        n_find += k
        lines.append(json.dumps(e2))
    (dst / "records.jsonl").write_text("\n".join(lines) + "\n")
    shutil.copy2(src / "shipments.jsonl", dst / "shipments.jsonl")
    return {"claims_with_new_flag": n_claims, "new_findings": n_find}


def number_stage_same(before: dict, after: dict, pb: dict, pa: dict) -> dict:
    """Rules file section 5, claim by claim: reading, amounts, every flag but the two new codes, and the number-stage
    points the same. Raises SystemExit on the first difference."""
    num = T52.NUM_POINTS
    for k, b in before.items():
        a = after[k]
        for fld in ("view", "sum", "rows", "shipment_key", "new_total", "table_changed"):
            if b.get(fld) != a.get(fld):
                raise SystemExit(f"number stage changed: field {fld} of a claim")
        fb = [f for f in b["result"]["judgment"]["flags"] if f["code"] not in NEW]
        fa = [f for f in a["result"]["judgment"]["flags"] if f["code"] not in NEW]
        if sorted(json.dumps(f, sort_keys=True) for f in fb) != sorted(json.dumps(f, sort_keys=True) for f in fa):
            raise SystemExit("number stage changed: a flag other than the two new codes differs")
        if (pb.get(k, set()) & num) != (pa.get(k, set()) & num):
            raise SystemExit("number stage changed: the number-stage points of a claim differ")
    return {"claims": len(before), "identical": True}


def positives_same(ref_all: dict, sb: dict, sa: dict, key: dict, pb: dict, pa: dict) -> dict:
    """Matrix 1 and 3-number positives, and the claims sent at the number stage, identical claim by claim."""
    out = Counter()
    for i, ref in ref_all.items():
        x = key[i]["explanation"]
        rb = T52.claim_row(sb[x], ref, pb.get(x, set()))
        ra = T52.claim_row(sa[x], ref, pa.get(x, set()))
        for m in ("m1", "m3num"):
            if (rb["in"][m], rb["pos"][m]) != (ra["in"][m], ra["pos"][m]):
                raise SystemExit(f"number stage changed: {m} positives differ")
        if (rb["sent"] and rb["num_stage"]) != (ra["sent"] and ra["num_stage"]):
            raise SystemExit("number stage changed: the claims sent at the number stage differ")
        out["newly_sent"] += (not rb["sent"]) and ra["sent"]
        out["newly_sent_m3num_positive"] += (not rb["sent"]) and ra["sent"] and rb["pos"]["m3num"]
        out["newly_sent_m1_positive"] += (not rb["sent"]) and ra["sent"] and rb["in"]["m1"] and rb["pos"]["m1"]
    return dict(out)


def check_new_flags_native(dirs: dict[str, Path]) -> int:
    """Where the importing package knows the two codes (the dev run in this worktree), the flags built here equal
    disposition.flags_from's own. Returns the number of flags compared."""
    from freight_lineitems.disposition import flags_from
    from freight_lineitems.schemas import Diagnostic
    n = 0
    for rd in dirs.values():
        ex, _ = read_dir(rd)
        for e in ex.values():
            mine = [f for f in e["judgment"]["flags"] if f["code"] in NEW]
            if not mine:
                continue
            ds = [Diagnostic(**d) for d in e["judgment"]["diagnostics"] if d["code"] in NEW]
            native = {f["code"]: f for f in flags_from(ds)}
            for f in mine:
                if json.dumps(f, sort_keys=True) != json.dumps(native[f["code"]], sort_keys=True):
                    raise SystemExit(f"the replay's {f['code']} flag differs from flags_from's")
                n += 1
    return n


# --------------------------------------------------------------------------------------------------- dev
def full_split(fc: dict) -> dict:
    """The 908 claims of run 055d replayed by the frozen code (t19_eval.views: stored readings, today's flags and
    roll-up), before and after each candidate: review share and share by stage (routing definition)."""
    import compare_variants as cv
    import confusion as C
    import t19_eval as T19
    ex, ships = C.system_view(FULL_RUN)
    recs = cv.records_for(next(iter(ex.values()))["facts"]["source"]["source"])
    sup = {rid: T19.supplement(e, recs) for rid, e in ex.items()}
    _, _, sent_t19 = T19.views(FULL_RUN)

    def share(exs: dict) -> dict:
        pts = points_of(exs, ships)
        rows = [{"in": {"m3a": True}, "pos": {"m3a": False}, "page_sent": False, "claim_level": False,
                 "sent": C.sent(e, ships[e["facts"]["source"]["shipment_key"]]) or sup[rid],
                 "num_stage": bool(pts.get(rid, set()) & T52.NUM_POINTS),
                 "cat_stage": bool(pts.get(rid, set()) & T52.CAT_POINTS)} for rid, e in exs.items()]
        return {"sent_ids": {r for r, row in zip(exs, rows) if row["sent"]}, **T52.matrix(rows, "m3a")["share"]}

    before = share(ex)
    if before["sent_ids"] != {r for r, s in sent_t19.items() if s}:
        raise SystemExit("the 908 replay's sent claims differ from t19_eval.views")
    out = {"run": FULL_RUN, "claims": len(ex), "before": before}
    for name, sw in CANDIDATES.items():
        ex2, nflag = {}, 0
        for rid, e in ex.items():
            ex2[rid], k = reflag(e, sw, fc, None, page=False)
            nflag += bool(k)
        after = share(ex2)
        if not before["sent_ids"] <= after["sent_ids"]:
            raise SystemExit(f"{name}: a claim sent before is no longer sent")
        for rid, e in ex.items():           # number stage: everything but the two new codes unchanged
            fb = [f for f in e["judgment"]["flags"] if f["code"] not in NEW]
            fa = [f for f in ex2[rid]["judgment"]["flags"] if f["code"] not in NEW]
            if fb != fa or e["facts"] != ex2[rid]["facts"]:
                raise SystemExit(f"{name}: the 908 replay changed something other than the new flags")
        out[name] = {"claims_with_new_flag": nflag, **after,
                     "rise_pp": round(after["sent"]["value"] - before["sent"]["value"], 1)}
    for v in out.values():
        if isinstance(v, dict) and "sent_ids" in v:
            v["sent_ids"] = len(v["sent_ids"])
    return out


def choose(d3: dict, full: dict) -> dict:
    """Rules file section 6."""
    cand = []
    for name in CANDIDATES:
        rec = d3[name]["m3cat"]["recall"]["value"]
        cand.append({"rule": name, "m3cat_recall": rec, "rise_pp": full[name]["rise_pp"],
                     "within_limit": full[name]["rise_pp"] <= LIMIT_PP})
    ok = [c for c in cand if c["within_limit"]]
    if not ok:
        return {"chosen": None, "candidates": cand, "why": f"all three rise by more than {LIMIT_PP} points: the owner decides"}
    best = sorted(ok, key=lambda c: (-(c["m3cat_recall"] or 0), c["rise_pp"], TIE_ORDER.index(c["rule"])))[0]
    return {"chosen": best["rule"], "candidates": cand,
            "why": f"highest 3-category recall on D3 among the candidates whose 908 review share rises by at most {LIMIT_PP} points"}


def dev() -> dict:
    import final_check as F
    sys.path.insert(0, str(ROOT / "scratch" / "eval"))
    import t51_dev_rescore as T
    fc = fix_config()
    key, item_of_record, _ = T.pack_key()
    raw = T.load_layer("raw")
    view, _fine, ann_rows = T.reference(raw, item_of_record)
    side_b, info = T.side_for(D3_RUN, key, ann_rows)
    pb = T52.stage_points([D3_RUN])
    from freight_lineitems.config import RUNS_DIR
    src = RUNS_DIR / D3_RUN
    ex0, ships0 = read_dir(src)
    if points_of(ex0, ships0) != pb:
        raise SystemExit("points_of differs from task 52's stage_points on the stored run")
    res = {"D3 before": T52.split(view, side_b, key, pb)}
    t52 = T52.OUT_DEV / "dev.json"           # task 52's D3, if present: 'before' must reproduce it
    t52_check = None
    if t52.exists():
        old = json.loads(t52.read_text())["rows"]["D3"]
        t52_check = json.dumps(old, sort_keys=True, default=str) == json.dumps(
            json.loads(json.dumps(res["D3 before"], default=str)), sort_keys=True, default=str)
        if not t52_check:
            raise SystemExit("D3 before differs from task 52's dev.json")
    dirs, counts, moves = {}, {}, {}
    orig = F.system_side
    for name, sw in CANDIDATES.items():
        dst = OUT_DEV / "runs" / name / D3_RUN
        counts[name] = reflag_dir(src, dst, sw, fc)
        dirs[name] = dst
        F.system_side = lambda run, _d=dst: F.side_from_dir(_d, run)
        try:
            side_a, _ = T.side_for(D3_RUN, key, ann_rows)
        finally:
            F.system_side = orig
        ex_a, ships_a = read_dir(dst)
        pa = points_of(ex_a, ships_a)
        number_stage_same(side_b, side_a, pb, pa)
        moves[name] = positives_same(view, side_b, side_a, key, pb, pa)
        res[f"D3 {name}"] = T52.split(view, side_a, key, pa)
    native = check_new_flags_native(dirs)
    full = full_split(fc)
    choice = choose({n: res[f"D3 {n}"] for n in CANDIDATES}, full)
    F.ensure_ignored(OUT_DEV)
    out = {"label": "post-test fix (task 53), development split; rules docs/eval/post_val_fix_rules.en.md",
           "d3_run": D3_RUN, "full_run": FULL_RUN, "side_info": info, "t52_check": t52_check,
           "new_flags_equal_flags_from": native, "reflag_counts": counts, "number_stage": "identical claim by claim",
           "moves_in_m1_m3num": moves, "rows": res, "full": full, "choice": choice}
    (OUT_DEV / "dev.json").write_text(json.dumps(out, indent=1, default=str))
    for lang in ("zh", "en"):
        (OUT_DEV / f"table.{lang}.md").write_text(T52.render(res, lang) + "\n" + full_table(full, lang))
    return out


def full_table(full: dict, lang: str) -> str:
    head = {"en": ["Rule", "Claims", "Claims with a new flag", "Sent share", "Rise (pp)", "Sent at number stage",
                   "Sent at category stage", "Both stages", "Stage not shown"],
            "zh": ["\u89c4\u5219", "claim", "\u6709\u65b0\u6807\u8bc6\u7684 claim", "\u9001\u5ba1\u5360\u6bd4", "\u4e0a\u5347\uff08\u767e\u5206\u70b9\uff09", "\u6570\u5b57\u73af\u8282\u9001\u5ba1", "\u7c7b\u522b\u73af\u8282\u9001\u5ba1",
                   "\u4e24\u73af\u8282\u90fd\u9001", "\u73af\u8282\u672a\u663e\u793a"]}[lang]
    md = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for name in ["before"] + list(CANDIDATES):
        r = full[name]
        md.append("| " + " | ".join([{"before": "\u4fee\u590d\u524d" if lang == "zh" else "before"}.get(name, name), str(full["claims"]),
                                     str(r.get("claims_with_new_flag", 0)), T52._s(r["sent"]),
                                     "" if name == "before" else f"{r['rise_pp']:+.1f}", T52._s(r["number_stage"]),
                                     T52._s(r["category_stage"]), T52._s(r["both_stages"]),
                                     T52._s(r["stage_not_shown"])]) + " |")
    return "\n".join(md) + "\n"


# --------------------------------------------------------------------------------------------------- test
ALLOWED_SINCE_FREEZE = ("docs/", "STATUS.md", "scratch/eval/t51_dev_rescore.py", "scratch/eval/t52_split_matrices.py")


def code_unchanged_problems() -> list[str]:
    """Replaces the frozen-tree check of disagreements.bind (manifests.frozen_tree_problems) for this post-test
    replay: after the test day the main checkout also holds the ledger, the method file's section 14 and tasks 51 and
    52 (documents and two scripts that score nothing of the system). The tag must exist, and every tracked file
    outside docs/, STATUS.md and those two scripts must equal the tag, with no uncommitted change; so the system's
    code and configuration, and the scoring code, are the frozen ones."""
    import run_test_once as RT
    try:
        if not RT.frozen_commit():
            return [f"the tag {RT.TAG!r} does not exist"]
        moved = [n for n in RT.git("diff", "--name-only", RT.TAG, "HEAD").splitlines()
                 if n and not n.startswith(ALLOWED_SINCE_FREEZE)]
        dirty = [x for x in RT.git("status", "--porcelain", "--untracked-files=no").splitlines() if x.strip()]
        out = []
        if moved:
            out.append(f"files changed since the freeze outside docs/ and tasks 51-52 ({', '.join(moved[:5])}): the "
                       "system and scoring code must be the frozen code")
        if dirty:
            out.append("the tracked tree has uncommitted changes")
        return out
    except RT.GitError as e:
        return [f"a git command failed, so the frozen state cannot be checked: {e}"]


def test(a: argparse.Namespace) -> str:
    import disagreements as D
    import final_check as F
    import manifests as MF
    print(FIRST_LINE, flush=True)
    fc = fix_config()
    rules = {n: CANDIDATES[n] for n in CANDIDATES if CANDIDATES[n] == fc["switches"]} or dict(CANDIDATES)
    work = a.work.resolve()
    groups_dir = (a.groups or (a.work / "groups")).resolve()
    out = (a.out or (a.work / "t53")).resolve()
    F.ensure_ignored(out)
    runs = {}
    for spec in a.group_run:
        name, _, r = spec.partition("=")
        runs[name] = r
    if "sonnet" not in runs:
        raise SystemExit("--group-run sonnet=<run>,<run> is needed (the reference is grouped on the sonnet runs)")
    MF.frozen_tree_problems = code_unchanged_problems           # see code_unchanged_problems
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
    from freight_lineitems.config import RUNS_DIR
    res, check, counts = {}, {}, {}
    for name in ("sonnet", "local", "hybrid"):
        if name not in runs:
            continue
        rl = [r.strip() for r in runs[name].split(",") if r.strip()]
        import compare_variants as cv
        src = {r: RUNS_DIR / cv.replay.find_run(r) for r in rl}
        sb = F.system_sides(runs[name])
        if any(key[i]["explanation"] not in sb for i in variants["A"]):
            raise SystemExit(f"group {name}: reference items are missing from its runs")
        pb = T52.stage_points(rl)
        after = {}
        for rule, sw in rules.items():
            sa, pa = {}, {}
            for r, d in src.items():
                dst = out / "runs" / rule / d.name
                counts[f"{name} {rule} {r}"] = reflag_dir(d, dst, sw, fc)
                sa |= F.side_from_dir(dst, r)
                ex_a, ships_a = read_dir(dst)
                pa |= points_of(ex_a, ships_a)
            number_stage_same(sb, sa, pb, pa)
            after[rule] = (sa, pa)
        for v, ref in variants.items():
            res[f"{name} {v} before"] = T52.split(ref, sb, key, pb)
            ft = ((final_t.get(name) or {}).get("variants") or {}).get(v)
            if ft:
                rt = ft["tables"]["routing"]
                check[f"{name} {v}"] = ([rt[k] for k in ("TP", "FP", "FN", "TN")]
                                        == [res[f"{name} {v} before"]["m3a"][k] for k in ("TP", "FP", "FN", "TN")])
            for rule, (sa, pa) in after.items():
                positives_same(ref, sb, sa, key, pb, pa)
                res[f"{name} {v} {rule}"] = T52.split(ref, sa, key, pa)
    if check and not all(check.values()):
        raise SystemExit(f"'before' 3a differs from the final table (final_tables.json): {check}")
    o = {"label": FIRST_LINE, "rules_file": "docs/eval/post_val_fix_rules.en.md", "rules": rules,
         "fix_rules_version": fc["rules_version"], "variants": sorted(variants),
         "before_checked_against_final_tables": check, "number_stage": "identical claim by claim", "rows": res}
    (out / "post_val_fix.json").write_text(json.dumps(o, indent=1, default=str))
    md = (f"{FIRST_LINE}\n\n# Task 53: post-test replay of the fix on the stored test-split readings\n\n"
          f"Rules: {', '.join(rules)} ({fc['rules_version']}); docs/eval/post_val_fix_rules.en.md. Matrices: task 52's "
          "definitions. The primary result is unchanged: the final table of 2026-12-01.\n\n"
          "'before' 3a checked against final_tables.json: "
          + (", ".join(f"{k} {'equal' if v else 'DIFFERS'}" for k, v in check.items()) or "final_tables.json not found")
          + "\nNumber stage before and after: identical claim by claim (readings, amounts, every other flag, matrix 1 "
          "and 3-number positives, claims sent at the number stage).\n\n" + T52.render(res, "en"))
    (out / "post_val_fix.md").write_text(md)
    return md.split("\n", 1)[1]


# --------------------------------------------------------------------------------------------------- rehearse
def rehearse(log: Path) -> str:
    sys.path[:0] = [str(ROOT / "scratch" / "final"), str(ROOT / "tests")]
    import rehearse_test_day as RH
    import t38_chain as C
    d = RH.rehearse(log, keep=True)
    c = Path(d["clone"])
    try:
        runs = {g: ",".join(d["manifests"][(g, h)]["run_id"] for h in (1, 2)) for g in ("sonnet", "local", "hybrid")}
        args = ["test", "--work", "data/interim/rehearsal/work", "--reference",
                "data/interim/rehearsal/import/reference_answers.csv", "--groups", "data/interim/rehearsal/groups",
                "--out", "data/interim/rehearsal/t53"]
        args += [x for g in ("sonnet", "local", "hybrid") for x in ("--group-run", f"{g}={runs[g]}")]
        stored = {p: p.read_bytes() for p in sorted((c / "data" / "interim").rglob("*"))
                  if p.is_file() and "t53" not in p.parts}
        r = C.py(c, str(HERE), *args, check=False)
        (log / "t53-test.txt").write_text(f"return code {r.returncode}\n\n{r.stdout}\n{r.stderr}")
        if r.returncode:
            raise SystemExit(f"t53 test on the rehearsal clone failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
        if not r.stdout.startswith(FIRST_LINE + "\n"):
            raise SystemExit("the first printed line is not the post-test label")
        again = C.py(c, str(HERE), *args, check=False)
        if again.stdout != r.stdout:
            raise SystemExit("a second run printed different tables")
        changed = [str(p.relative_to(c)) for p, b in stored.items() if not p.exists() or p.read_bytes() != b]
        status = C.git(c, "status", "--porcelain", "--untracked-files=no")
        if changed or status:
            raise SystemExit(f"the replay changed stored files: {changed[:5]} {status}")
        return (r.stdout + "\n(second run: identical output; stored run folders, manifests and final tables "
                "unchanged; tracked files changed in the clone: none)\n")
    finally:
        shutil.rmtree(c.parent, ignore_errors=True)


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
    r.add_argument("--log", type=Path, default=ROOT / "data" / "interim" / "t53" / "rehearsal")
    a = ap.parse_args()
    if a.cmd == "dev":
        res = dev()
        print(json.dumps({k: res[k] for k in ("d3_run", "full_run", "side_info", "t52_check",
                                                "new_flags_equal_flags_from", "reflag_counts", "moves_in_m1_m3num",
                                                "choice")}, indent=1, default=str))
        print(T52.render(res["rows"], "en"))
        print(full_table(res["full"], "en"))
    elif a.cmd == "test":
        print(test(a))
    else:
        a.log.mkdir(parents=True, exist_ok=True)
        print(rehearse(a.log))


if __name__ == "__main__":
    main()
