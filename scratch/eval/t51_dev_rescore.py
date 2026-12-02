"""Task 51: the dev split scored with the test split's scoring code, so the gap between the dev numbers (task 39) and
the test numbers (12/1) can be cut into parts, each with a number. No model call except `run` (D3).

Rows (brief docs/tasks/claude_brief_t51_dev_rescore.md, section 3), all on the 101 human-annotated dev claims:
  D0'   the task-39 dev numbers recomputed with the dev evaluation code (eval_annotations.py, t19_eval.annotation_rows
        + confusion.py), the annotation parts of task 39's metrics_replay.py
  D1    stored run 20261115-170854-devFullT19routed-055d replayed by the frozen code, reference = annotation after the
        three correction layers (task 15 rejudge.json, task 17 t17_corrections.json, D-97 t20_corrections.json),
        scored by the test code (final_check.differences / gates / final_tables, disagreements.number_agreement,
        outcomes.outcome_table)
  D2    same run, reference = final_gold.csv as written; intermediate rows add the layers one by one
  D3    a new Sonnet run of the full shipments of the 101 claims (frozen code, `run`), reference as written
  D3-B  D3 with the reference's groups equal to test groups G02 / G03 (condition, system value, reference value)
        taken the system's way (REPORT_BOTH -> system), every other group keeping the reference
  D3-U  D3 without the claims whose reference has an Unclear cell
  D3-61 D3 on the 61 claims not used while tuning (not in sample-A run 20261110-201831-rdAallowlist-49dd)

The reference cells are built per (record id, number id) as confusion.annotation_rows() layers them, then put in the
answers vocabulary of final_check.read_answers (what / claim / category) and turned into the comparison view by
final_check.external_view. A claim whose annotated number ids / as-written values differ from the run's number
table is not dropped: it is compared at claim level as method section 12 does (counted sum against the reference's
sum on the annotated numbers), and counted in `number_id_mismatch`.

Subcommands:
  d0        D0' -> data/interim/t51/d0.json
  pack      the pack (key.json, items.jsonl) of the 101 claims with the frozen parser -> data/interim/t51/pack
  records   how many records / claims / shipments `run` would read (no model call)
  run       D3 run (pipeline.run_batch, group sonnet; --est, --workers); writes the tracked budget ledger
  score     every row -> data/interim/t51/rows.json, groups_D3.json, categories.json (counts; no text)
  tables    the summary table (zh, en) from d0.json, rows.json and the test counts of the brief -> table.*.md
  selftest  the layering, the mismatch handling and the variant-B choice on synthetic data

Per-claim files stay under data/interim/t51/ (git-ignored). Prints counts only.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "final"), str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "annotation"),
                str(ROOT / "scratch" / "autorun")]

DEV_RUN = "20261115-170854-devFullT19routed-055d"
SAMPLE_A_RUN = "20261110-201831-rdAallowlist-49dd"
ANN = ROOT / "data" / "interim" / "annotation"
GOLD = ANN / "final" / "final_gold.csv"
DELIV = ANN / "deliverable"
OUT = ROOT / "data" / "interim" / "t51"
PACK = OUT / "pack"
LAYERS = ("raw", "rejudge", "t17", "t20")
LAYER_NAME = {"raw": "as written (final_gold.csv)", "rejudge": "+ task 15 rejudge", "t17": "+ task 17 corrections",
              "t20": "+ D-97 corrections (= D0's reference)"}
# test groups G02 / G03 (brief section 6): (condition, system value, reference value) -> REPORT_BOTH
TEST_REPORT_BOTH = {("claim", "COUNTED", "NOT_TOTAL"), ("claim", "NOT_COUNTED", "COUNTED")}
MONEY_CLAIMS = ("COUNTED", "NOT_HISTORY", "NOT_TOTAL", "NOT_REFERENCE", "CREDIT", "UNCLEAR")


# --------------------------------------------------------------------------------------------------- reference
def gold_cells(path: Path = GOLD) -> dict[str, dict[str, dict]]:
    """record id -> number id -> {what, claim, category, raw, confident} as written (one row per cell)."""
    out: dict[str, dict[str, dict]] = {}
    for r in csv.DictReader(path.open()):
        cells = out.setdefault(r["record_id"], {})
        if r["number_id"] in cells:
            raise SystemExit("final_gold.csv has a cell twice")
        cells[r["number_id"]] = {"what": r["what"], "claim": r["claim"], "category": r["category"],
                                 "raw": r["number_raw"], "confident": r["confident"]}
    return out


def layered(gold: dict, layer: str, rejudge: dict, corrections: dict | None, log: Counter | None = None) -> dict:
    """The annotation after `layer`, in the order of confusion.annotation_rows(): the corrections' restore and
    quantity_one cells, then the task-15 rejudge overrides (minus drop_rejudge), then the corrections' category
    cells. raw: as written; rejudge: + rejudge only; t17 / t20: rejudge + that corrections file."""
    g = copy.deepcopy(gold)
    log = log if log is not None else Counter()
    if layer == "raw":
        return g
    rej = dict(rejudge)

    def put(rid: str, nid: str, claim: str, cat: str, why: str) -> None:
        c = (g.get(rid) or {}).get(nid)
        if c is None:                     # annotation_rows' .loc on an empty index: nothing happens
            log[f"{why}: cell not in the annotation"] += 1
            return
        if claim in MONEY_CLAIMS and c["what"] != "MONEY":
            log[f"{why}: what set to MONEY"] += 1
            c["what"] = "MONEY"
        if (c["claim"], c["category"]) != (claim, cat):
            log[f"{why}: cells changed"] += 1
        c["claim"], c["category"] = claim, cat

    if corrections:
        for rid in corrections.get("drop_rejudge", []):
            rej.pop(rid, None)
        for part in ("restore", "quantity_one"):
            for rid, nums in corrections.get(part, {}).items():
                for nid, v in nums.items():
                    put(rid, nid, v["claim"], v["category"], part)
    for rid, j in rej.items():
        for nid, o in j["gold_overrides"].items():
            put(rid, nid, o["claim"], o["category"], "rejudge")
    if corrections:
        for rid, v in corrections.get("category", {}).items():
            c = (g.get(rid) or {}).get(v["number_id"])
            if c is None:
                log["category: cell not in the annotation"] += 1
                continue
            log["category: cells changed"] += c["category"] != v["category"]
            c["category"] = v["category"]
    return g


def load_layer(layer: str, log: Counter | None = None) -> dict:
    gold = gold_cells()
    rej = json.loads((DELIV / "rejudge.json").read_text())
    corr = {"t17": "t17_corrections.json", "t20": "t20_corrections.json"}.get(layer)
    return layered(gold, layer, rej, json.loads((DELIV / corr).read_text()) if corr else None, log)


def as_answer(cells: dict[str, dict]) -> dict:
    """One claim in final_check.read_answers' output shape (codes checked against the annotation schema)."""
    from annot_schema import CATEGORY, CLAIM, WHAT
    nums = {}
    for nid, c in cells.items():
        w, cl, cat = c["what"], c["claim"], c["category"]
        if w not in WHAT:
            raise SystemExit(f"what {w!r} is not a code")
        if w == "MONEY" and cl not in CLAIM:
            raise SystemExit(f"claim {cl!r} for a money amount")
        if w == "MONEY" and cl == "COUNTED" and cat not in CATEGORY:
            raise SystemExit(f"category {cat!r} for a counted amount")
        nums[nid] = {"what": w, "claim": cl if w == "MONEY" else "", "category": cat if cl == "COUNTED" else ""}
    return {"numbers": nums, "confident": True, "note": ""}


def reference(layer_cells: dict, item_of_record: dict[str, str]) -> tuple[dict, dict, dict]:
    """item id -> comparison view (final_check.external_view), fine codes (as disagreements.load), annotated rows."""
    import final_check as F
    view, fine, rows = {}, {}, {}
    for rid, cells in layer_cells.items():
        iid = item_of_record[rid]
        a = as_answer(cells)
        view[iid] = F.external_view(a)
        fine[iid] = {n: (c["claim"] or ("NOT_MONEY:" + c["what"])) for n, c in a["numbers"].items()}
        rows[iid] = [((0, 0), nid, c["raw"]) for nid, c in cells.items()]
    return view, fine, rows


# --------------------------------------------------------------------------------------------------- system side
def side_for(run: str, key: dict, ann_rows: dict) -> tuple[dict, dict]:
    """final_check.system_side of the run, restricted to nothing (the scoring iterates the reference), with two
    additions, both written down in the report:
    - a run stored before task 30 (no shipments.jsonl, e.g. 055d) has no stored page state; system_side leaves it
      None and outcomes falls back to the routing definition. Here it takes the page state the replay computes
      (t19_eval.views -> pipeline.finish_batch -> ledger.parse_state), as task 39's four cells did;
    - a claim whose annotated (number id, as written) pairs differ from the table the reference is compared on is
      compared at claim level (method section 12): table_changed True, ref_rows = the annotated numbers."""
    import final_check as F
    side = F.system_side(run)
    info = Counter()
    for iid, v in key.items():
        e = side[v["explanation"]]
        if e.get("parse_state") is None:
            ps = (e["result"].get("judgment") or {}).get("parse_state")
            if ps is not None:
                e["parse_state"] = ps
                info["page_state_from_replay"] += 1
        want = sorted((n, r) for _, n, r in ann_rows[iid])
        on = e["ref_rows"] if e.get("table_changed") else e["rows"]
        if e.get("table_changed"):
            info["table_rebuilt_by_spaced_step"] += 1
        if sorted((n, r) for _, n, r in on) != want:
            info["number_id_mismatch"] += 1
            e["table_changed"] = True
            e["ref_rows"] = ann_rows[iid]
            e["mismatch"] = True
    return side, dict(info)


# --------------------------------------------------------------------------------------------------- one row
def score(view: dict, fine: dict, side: dict, key: dict, items: list[str] | None = None) -> dict:
    """The test split's measures for one row, on `items` (default: every item of the reference)."""
    import disagreements as D
    import final_check as F
    import outcomes as O
    items = sorted(view) if items is None else sorted(items)
    ref = {i: view[i] for i in items}
    fc = {i: fine[i] for i in items}
    t = F.final_tables(ref, side, key, {i: "dev" for i in items})
    rows = t.pop("_rows")
    o = O.outcome_table(ref, side, key, fc)
    r = t["routing"]
    return {"claims": len(items), "positives": r["TP"] + r["FN"],
            "TP": r["TP"], "FP": r["FP"], "FN": r["FN"], "TN": r["TN"],
            "recall": r["recall"], "FOR": r["FOR"], "precision": r["precision"],
            "silent_misreads": o["cells"]["differ_passed"],
            "silent_misreads_with_balance": o["silent_misreads"]["claims"],
            "cells": o["cells"], "numbers": D.number_agreement(ref, side, key),
            "sum_equal": t["reading_sum_equal"], "gate_counts": t["gate_counts"],
            "claims_with_unclear_reference": sum(1 for i in items if any(a["claim"] == "UNCLEAR" for a in ref[i].values())),
            "claim_level": {"spaced_step": sum(1 for i in items if side[key[i]["explanation"]].get("table_changed")
                                               and not side[key[i]["explanation"]].get("mismatch")),
                            "number_id_mismatch": sum(1 for i in items if side[key[i]["explanation"]].get("mismatch"))},
            "parsed_on_page_but_shipment_flagged": o["parsed_on_page_but_shipment_flagged"],
            "_rows": rows}


def variant_b(view: dict, fine: dict, side: dict, key: dict) -> tuple[dict, dict, list[dict]]:
    """Groups as disagreements.build_groups makes them; those equal to test G02 / G03 REPORT_BOTH taken the system's
    way, every other group KEEP_REFERENCE (disagreements.resolve_with_codes)."""
    import disagreements as D
    groups = D.build_groups(key, side, view, fine)
    cls = {g["group_id"]: {"resolution": "REPORT_BOTH" if (g["condition"], g["system_value"], g["reference_value"])
                           in TEST_REPORT_BOTH else "KEEP_REFERENCE", "fixed_value": ""} for g in groups}
    ref_b, fine_b = D.resolve_with_codes(view, side, key, groups, cls, True, fine)
    return ref_b, fine_b, [{k: g[k] for k in ("group_id", "condition", "system_value", "reference_value", "items",
                                              "numbers")} | {"resolution": cls[g["group_id"]]["resolution"]}
                           for g in groups]


# --------------------------------------------------------------------------------------------------- d0
def d0() -> dict:
    """The annotation parts of task 39's metrics_replay.py (CC-response/2026-11-29-13-24-T40c-.../scripts/), same
    functions: eval_annotations.py --run --detail, t19_eval.annotation_rows with t20 and t17 corrections, four cells
    on the counted sum with the page state of the replay."""
    import t19_eval as T19
    from freight_lineitems.flag_types import TYPES
    from freight_lineitems.ledger import flag_claims
    import confusion as C

    def rate(k, n):
        return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None, "ci95": C.wilson(k, n)}

    def matrix(rows, key):
        c = Counter(("TP" if r["sent"] else "FN") if r[key] else ("FP" if r["sent"] else "TN") for r in rows)
        tp, fp, fn, tn = c["TP"], c["FP"], c["FN"], c["TN"]
        return {"TP": tp, "FP": fp, "FN": fn, "TN": tn, "recall": rate(tp, tp + fn), "FOR": rate(fn, fn + tn),
                "precision": rate(tp, tp + fp)}

    ex, ships, sent = T19.views(DEV_RUN)
    ship_types: dict[str, set] = {}
    for sh in ships.values():
        for f in sh.get("flags") or []:
            if f.get("review_type"):
                for d in flag_claims(sh, f):
                    ship_types.setdefault(d, set()).add(f["review_type"])
    page = {k: {"parse_state": e["judgment"].get("parse_state"),
                "types": {f["review_type"] for f in e["judgment"]["flags"] if f.get("review_type")} | ship_types.get(k, set()),
                "sent": bool(sent[k])} for k, e in ex.items()}
    ea = json.loads(subprocess.run([sys.executable, str(ROOT / "scratch" / "eval" / "eval_annotations.py"), "--run",
                                    DEV_RUN, "--detail"], capture_output=True, text=True, check=True, cwd=ROOT).stdout)
    detail = json.loads((ROOT / "data" / "interim" / "eval" / "annotations" / f"{DEV_RUN}.json").read_text())
    mm = ea["main_metric"]
    res = {"reading": {k: rate(mm[s]["correct"], mm[s]["scored"]) | {"claims": mm[s]["scored"] + mm[s]["not_scored"]}
                       for k, s in (("tuning", "in_sample_a=yes"), ("not_tuning", "in_sample_a=no"), ("all", "all"))},
           "number_level": ea["number_level_pooled"]}
    by_rec = {s["record_id"]: e for e in ex.values() for s in e["facts"]["source_rows"]}
    label = {t: v["label"] for t, v in TYPES.items()} | {"(no flag)": "(no flag)"}
    order = ["agree_passed", "agree_sent", "differ_sent", "differ_passed", "unclear_sent", "unclear_passed"]
    cells, by_type, rows4 = Counter(), {}, []
    for r in detail:
        p = page[by_rec[r["record_id"]]["record_id"]]
        passed = p["parse_state"] == "PARSED"
        c = ("unclear_" if not r["scored"] else "agree_" if r["correct"] else "differ_") + ("passed" if passed else "sent")
        cells[c] += 1
        rows4.append({"record_id": r["record_id"], "passed": passed})
        for t in sorted(p["types"] or {"(no flag)"}):
            by_type.setdefault(label.get(t, t), Counter())[c] += 1
    res["four_cells"] = {k: cells.get(k, 0) for k in order}
    res["four_cells_by_type"] = {t: {k: v.get(k, 0) for k in order} for t, v in sorted(by_type.items())}
    passed_of = {r["record_id"]: r["passed"] for r in rows4}
    for tag, corr in (("t20", "t20_corrections.json"), ("t17", "t17_corrections.json")):
        T19.CORRECTIONS = corr
        ar = T19.annotation_rows(DEV_RUN)
        res[f"needs_person_{tag}"] = matrix(ar, "positive") | {"claims": len(ar)}
        if tag == "t20":
            res["g8"] = {"differs": sum("G8" in r["gates"] for r in ar),
                         "differs_passed_on_page": sum(1 for r in ar if "G8" in r["gates"] and passed_of[r["record_id"]])}
    return res


# --------------------------------------------------------------------------------------------------- pack / run
def gold_record_ids() -> set[str]:
    return set(gold_cells())


def make_pack() -> dict:
    import final_check as F
    return F.build_pack("dev", PACK, only_ids=gold_record_ids())


def pack_key() -> tuple[dict, dict[str, str], list[dict]]:
    import final_check as F
    key = json.loads((PACK / "key.json").read_text())["items"]
    item_of_record = {r: iid for iid, v in key.items() for r in v["rows"]}
    return key, item_of_record, F._pack_items(PACK)


def run_records():
    from freight_lineitems.records import group_explanations, load_dev
    recs = load_dev()
    gold = gold_record_ids()
    ships = {r.shipment_key for r in recs if r.record_id in gold}
    sel = [r for r in recs if r.shipment_key in ships]
    return sel, len(group_explanations(sel)), len(ships)


def run(est: float, workers: int) -> str:
    from freight_lineitems.pipeline import run_batch
    sel, n_claims, n_ships = run_records()
    run_id, _ = run_batch(sel, "t51devGoldSonnet", est, workers=workers, group="sonnet", stop_at_cap=True,
                          note=f"task 51: dev, full shipments of the 101 annotated claims ({n_claims} claims, "
                               f"{n_ships} shipments), group sonnet, frozen code")
    return run_id


# --------------------------------------------------------------------------------------------------- score all
def tuning_records() -> set[str]:
    from freight_lineitems.config import RUNS_DIR
    return {json.loads(x)["record_id"] for x in (RUNS_DIR / SAMPLE_A_RUN / "records.jsonl").open()}


def category_counts(cells: dict) -> dict:
    c = Counter(x["category"] for cs in cells.values() for x in cs.values() if x["what"] == "MONEY" and x["claim"] == "COUNTED")
    return {"counted_amounts": sum(c.values()), "OTHER": c["OTHER"], "NO_CHARGE_NAMED": c["NO_CHARGE_NAMED"],
            "ACCESSORIAL": c["ACCESSORIAL"], "by_category": dict(sorted(c.items()))}


def pack_check(key: dict, items: list[dict], gold: dict) -> dict:
    """Annotated (number id, as written) pairs against the frozen parser's table (the pack)."""
    by_item = {it["item_id"]: sorted((n["number_id"], n["as_written"]) for n in it["numbers"]) for it in items}
    item_of_record = {r: iid for iid, v in key.items() for r in v["rows"]}
    diff = [rid for rid, cells in gold.items() if sorted((n, c["raw"]) for n, c in cells.items()) != by_item[item_of_record[rid]]]
    return {"claims": len(gold), "differ_from_frozen_parser": len(diff)}


def score_all(d3_run: str | None) -> dict:
    key, item_of_record, items = pack_key()
    logs = {}
    layers = {}
    for layer in LAYERS:
        logs[layer] = Counter()
        layers[layer] = load_layer(layer, logs[layer])
    refs = {layer: reference(layers[layer], item_of_record) for layer in LAYERS}
    ann_rows = refs["raw"][2]
    out = {"pack": pack_check(key, items, layers["raw"]), "layer_changes": {k: dict(v) for k, v in logs.items()},
           "categories_raw": category_counts(layers["raw"]), "rows": {}, "side_info": {}}
    side1, out["side_info"]["D1"] = side_for(DEV_RUN, key, ann_rows)
    out["rows"]["D1"] = score(refs["t20"][0], refs["t20"][1], side1, key)
    for layer in ("raw", "rejudge", "t17"):
        out["rows"]["D2" if layer == "raw" else f"D2+{layer}"] = score(refs[layer][0], refs[layer][1], side1, key)
    if d3_run:
        side3, out["side_info"]["D3"] = side_for(d3_run, key, ann_rows)
        view, fine = refs["raw"][0], refs["raw"][1]
        out["rows"]["D3"] = score(view, fine, side3, key)
        ref_b, fine_b, groups = variant_b(view, fine, side3, key)
        out["rows"]["D3-B"] = score(ref_b, fine_b, side3, key)
        clear = [i for i, v in view.items() if not any(a["claim"] == "UNCLEAR" for a in v.values())]
        out["rows"]["D3-U"] = score(view, fine, side3, key, clear)
        # task 39's 61: the annotated record itself is not in sample A (eval_annotations.py in_sample_a)
        tuned = tuning_records()
        nt = [item_of_record[rid] for rid in layers["raw"] if rid not in tuned]
        out["d3_61"] = {"claims": len(nt), "copy_row_in_sample_a": sum(1 for i in nt if set(key[i]["rows"]) & tuned)}
        out["rows"]["D3-61"] = score(view, fine, side3, key, nt)
        out["groups_D3"] = groups
        out["d3_run"] = d3_run
        # D3's routing on the D1 reference too (system change with the reference held at D1's)
        out["rows"]["D3@t20"] = score(refs["t20"][0], refs["t20"][1], side3, key)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rows_detail.json").write_text(json.dumps(out, indent=1, default=str))
    for r in out["rows"].values():
        r.pop("_rows")
    (OUT / "rows.json").write_text(json.dumps(out, indent=1, default=str))
    return out


# --------------------------------------------------------------------------------------------------- tables
# The test split's numbers are the counts the brief (section 6) gives; this script never reads the test split.
TEST_ROWS = {
    "test-A": {"claims": 380, "positives": 88, "TP": 42, "FP": 40, "FN": 46, "TN": 252,
               "recall": (47.7, 37.6, 58.0), "FOR": (15.4, 298, 11.8, 20.0), "precision": (51.2, 82, 40.6, 61.7),
               "silent": 50, "cells": (276, 26, 50, 28, 0, 0), "numbers": ("99.8%", "89.8%", "86.2%"),
               "sum_equal": (356, 380)},
    "test-B": {"claims": 380, "positives": 68, "TP": 22, "FP": 60, "FN": 46, "TN": 252,
               "recall": (32.4, 22.4, 44.2), "FOR": (15.4, 298, 11.8, 20.0), "precision": (26.8, 82, 18.4, 37.3),
               "silent": 50, "cells": (276, 49, 50, 5, 0, 0), "numbers": ("99.8%", "100.0%", "87.0%"),
               "sum_equal": (379, 380)},
}


def _pct(v) -> str:
    return "N/A" if v is None else f"{v:.1f}%"


def _ci(c) -> str:
    return "" if not c else f" [{c[0]:.1f}, {c[1]:.1f}]"


def row_cells(name: str, r: dict) -> list[str]:
    """One table row from a score() result."""
    c, n = r["cells"], r["numbers"]
    return [name, str(r["claims"]), str(r["positives"]), f"{r['TP']} / {r['FP']} / {r['FN']} / {r['TN']}",
            _pct(r["recall"]["value"]) + _ci(r["recall"]["ci95"]),
            f"{_pct(r['FOR']['value'])} (n {r['FOR']['n']}){_ci(r['FOR']['ci95'])}",
            f"{_pct(r['precision']['value'])} (n {r['precision']['n']}){_ci(r['precision']['ci95'])}",
            str(r["silent_misreads"]),
            f"{c['agree_passed']} / {c['agree_sent']} / {c['differ_passed']} / {c['differ_sent']}",
            f"{c['unclear_sent']} / {c['unclear_passed']}",
            " / ".join(_pct(n[k]["percent"]) for k in ("money", "claim_where_reference_is_money", "category_where_both_count")),
            f"{r['sum_equal']['k']} / {r['sum_equal']['n']}"]


def d0_cells(name: str, d: dict) -> list[str]:
    """D0 / D0' in the same columns (the dev evaluation's own definitions: positives with rejudge G1 / G2, four cells
    on the counted sum, 'not scored' as the unclear line)."""
    m, c, nl = d["needs_person_t20"], d["four_cells"], d["number_level"]
    pc = lambda x: f"{100 * x['agree'] / x['n']:.1f}%"  # noqa: E731
    return [name, str(m["claims"]), str(m["TP"] + m["FN"]), f"{m['TP']} / {m['FP']} / {m['FN']} / {m['TN']}",
            _pct(m["recall"]["pct"]) + _ci(m["recall"]["ci95"]),
            f"{_pct(m['FOR']['pct'])} (n {m['FOR']['n']}){_ci(m['FOR']['ci95'])}",
            f"{_pct(m['precision']['pct'])} (n {m['precision']['n']}){_ci(m['precision']['ci95'])}",
            str(d["g8"]["differs_passed_on_page"]),
            f"{c['agree_passed']} / {c['agree_sent']} / {c['differ_passed']} / {c['differ_sent']}",
            f"{c['unclear_sent']} / {c['unclear_passed']}",
            " / ".join(pc(nl[k]) for k in ("is_money", "counted_not_counted_credit", "charge_category")),
            f"{d['reading']['all']['k']} / {d['reading']['all']['n']}"]


def test_cells(name: str, t: dict) -> list[str]:
    c = t["cells"]
    return [name, str(t["claims"]), str(t["positives"]), f"{t['TP']} / {t['FP']} / {t['FN']} / {t['TN']}",
            f"{t['recall'][0]:.1f}% [{t['recall'][1]:.1f}, {t['recall'][2]:.1f}]",
            f"{t['FOR'][0]:.1f}% (n {t['FOR'][1]}) [{t['FOR'][2]:.1f}, {t['FOR'][3]:.1f}]",
            f"{t['precision'][0]:.1f}% (n {t['precision'][1]}) [{t['precision'][2]:.1f}, {t['precision'][3]:.1f}]",
            str(t["silent"]), f"{c[0]} / {c[1]} / {c[2]} / {c[3]}", f"{c[4]} / {c[5]}", " / ".join(t["numbers"]),
            f"{t['sum_equal'][0]} / {t['sum_equal'][1]}"]


# D0: quoted from task 39's numbers_metrics_T39.md (CC-response/2026-11-29-13-24-T40c-.../qa/t39-originals/), not
# computed here: TP 31 FP 15 FN 0 TN 55; recall 100.0% (31/31, [89.0, 100.0]); FOR 0.0% (0/55, [0.0, 6.5]); precision
# 67.4% (31/46, [53.0, 79.1]); four cells 60 / 22 / 0 / 0, unclear 17 / 2; number level 198/198, 156/156, 105/121;
# G8 differs 5, of those passed 0; reading 82 / 82 of 101 (19 not scored).
_D0 = ["D0", "101", "31", "31 / 15 / 0 / 55", "100.0% [89.0, 100.0]", "0.0% (n 55) [0.0, 6.5]",
       "67.4% (n 46) [53.0, 79.1]", "0", "60 / 22 / 0 / 0", "17 / 2", "100.0% / 100.0% / 86.8%", "82 / 82"]
D0_PAGE = {"zh": _D0, "en": _D0}

HEAD = {"zh": ["\u884c", "claim", "\u9633\u6027", "TP / FP / FN / TN", "\u53ec\u56de [Wilson 95%]", "FOR (n) [95%]", "\u7cbe\u786e\u7387 (n) [95%]",
               "\u6084\u6084\u8bfb\u9519", "\u56db\u683c\uff1a\u4e00\u81f4\u901a\u8fc7 / \u4e00\u81f4\u9001\u5ba1 / \u4e0d\u4e00\u81f4\u901a\u8fc7 / \u4e0d\u4e00\u81f4\u9001\u5ba1", "\u53c2\u8003\u8bf4\u4e0d\u6e05\uff1a\u9001\u5ba1 / \u901a\u8fc7",
               "\u6309\u6570\u4e00\u81f4\uff1a\u94b1 / \u8ba1\u5165 / \u7c7b\u522b", "\u8ba1\u5165\u5408\u8ba1\u4e00\u81f4"],
        "en": ["Row", "Claims", "Positives", "TP / FP / FN / TN", "Recall [Wilson 95%]", "FOR (n) [95%]",
               "Precision (n) [95%]", "Silent misreads", "Four cells: agrees passed / agrees sent / differs passed / "
               "differs sent", "Reference unclear: sent / passed", "Numbers agreeing: money / counted / category",
               "Counted sum equal"]}
ORDER = ("D0", "D0'", "D1", "D2+t17", "D2+rejudge", "D2", "D3", "D3-B", "D3-U", "D3-61", "test-A", "test-B")


def tables() -> dict[str, str]:
    d0r = json.loads((OUT / "d0.json").read_text())
    rows = json.loads((OUT / "rows.json").read_text())["rows"]
    out = {}
    for lang in ("zh", "en"):
        md = ["| " + " | ".join(HEAD[lang]) + " |", "|" + "---|" * len(HEAD[lang])]
        for name in ORDER:
            if name == "D0":
                md.append("| " + " | ".join(D0_PAGE[lang]) + " |")
            elif name == "D0'":
                md.append("| " + " | ".join(d0_cells("D0'", d0r)) + " |")
            elif name in TEST_ROWS:
                md.append("| " + " | ".join(test_cells(name, TEST_ROWS[name])) + " |")
            elif name in rows:
                md.append("| " + " | ".join(row_cells(name, rows[name])) + " |")
        out[lang] = "\n".join(md) + "\n"
        (OUT / f"table.{lang}.md").write_text(out[lang])
    return out


# --------------------------------------------------------------------------------------------------- selftest
def selftest() -> None:
    """Synthetic: layering order, mismatch -> claim level, variant-B choice, scoring on two invented claims."""
    from decimal import Decimal
    import final_check as F
    gold = {"r1": {"#1": {"what": "MONEY", "claim": "UNCLEAR", "category": "", "raw": "$10.00", "confident": "NO"},
                   "#2": {"what": "MONEY", "claim": "COUNTED", "category": "PENDING", "raw": "$5.00", "confident": ""}},
            "r2": {"#1": {"what": "ID", "claim": "NOT_MONEY", "category": "", "raw": "123", "confident": "YES"}}}
    rej = {"r1": {"class": "R-HIST", "gold_overrides": {"#1": {"claim": "COUNTED", "category": "NO_CHARGE_NAMED"}}},
           "r2": {"class": "R-NONE", "gold_overrides": {}}}
    corr = {"restore": {"r1": {"#2": {"claim": "NOT_TOTAL", "category": ""}}}, "quantity_one": {},
            "drop_rejudge": [], "category": {"r1": {"number_id": "#1", "category": "OTHER"}}}
    assert layered(gold, "raw", rej, None) == gold
    l1 = layered(gold, "rejudge", rej, None)
    assert l1["r1"]["#1"]["claim"] == "COUNTED" and l1["r1"]["#1"]["category"] == "NO_CHARGE_NAMED"
    log = Counter()
    l2 = layered(gold, "t20", rej, corr, log)
    assert l2["r1"]["#2"]["claim"] == "NOT_TOTAL" and l2["r1"]["#1"]["category"] == "OTHER", l2
    assert gold["r1"]["#1"]["claim"] == "UNCLEAR"                 # the input is not changed
    corr2 = dict(corr, drop_rejudge=["r1"])
    assert layered(gold, "t17", rej, corr2)["r1"]["#1"]["claim"] == "UNCLEAR"     # dropped rejudge stays as written
    v, f, rows = reference(l2, {"r1": "X1", "r2": "X2"})
    assert v["X1"]["#1"] == {"is_money": True, "claim": "COUNTED", "category": "OTHER"}
    assert v["X2"]["#1"]["is_money"] is False and f["X2"]["#1"] == "NOT_MONEY:ID" and f["X1"]["#2"] == "NOT_TOTAL"
    # system side: X1 read with the same ids, X2's table differs -> claim level
    e1 = {"view": {"#1": {"is_money": True, "claim": "COUNTED", "categories": {"OTHER"}},
                   "#2": {"is_money": True, "claim": "NOT_COUNTED", "categories": set()}},
          "sum": Decimal("10.00"), "rows": [((0, 6), "#1", "$10.00"), ((7, 12), "#2", "$5.00")], "text": "FEE $10.00 $5.00",
          "pks": ["a"], "sent": False, "parse_state": "PARSED"}
    e2 = {"view": {}, "sum": Decimal(0), "rows": [((0, 1), "#1", "1"), ((2, 4), "#2", "23")], "text": "X 1 23",
          "pks": ["b"], "sent": True, "parse_state": "PARSED_FLAGGED"}
    assert F.differences(e1, v["X1"]) == []
    e2c = dict(e2, table_changed=True, ref_rows=rows["X2"])
    assert F.differences(e2c, v["X2"]) == []                   # claim level: both sums 0
    assert F.gates(e1, v["X1"]) == ["G4"]
    # variant B: a (claim, COUNTED, NOT_TOTAL) group is taken the system's way, a category group keeps the reference
    import disagreements as D
    key = {"X1": {"explanation": "E1", "rows": ["r1"]}}
    e1b = dict(e1, view={"#1": {"is_money": True, "claim": "COUNTED", "categories": {"ACCESSORIAL"}},
                         "#2": {"is_money": True, "claim": "COUNTED", "categories": {"OTHER"}}},
               sum=Decimal("15.00"))
    side = {"E1": e1b}
    rb, fb, groups = variant_b({"X1": v["X1"]}, {"X1": f["X1"]}, side, key)
    res = {(g["condition"], g["system_value"], g["reference_value"]): g["resolution"] for g in groups}
    assert res == {("claim", "COUNTED", "NOT_TOTAL"): "REPORT_BOTH", ("category", "ACCESSORIAL", "OTHER"): "KEEP_REFERENCE"}, res
    assert rb["X1"]["#2"]["claim"] == "COUNTED" and rb["X1"]["#1"]["category"] == "OTHER"
    assert fb["X1"]["#2"] == "COUNTED"
    # category counts
    cc = category_counts(gold)
    assert cc["counted_amounts"] == 1 and cc["by_category"] == {"PENDING": 1}
    # mismatch detection in side_for's rule
    want = sorted((n, r) for _, n, r in rows["X2"])
    assert sorted((n, r) for _, n, r in e2["rows"]) != want
    print("selftest passed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("d0")
    sp.add_parser("pack")
    sp.add_parser("records")
    r = sp.add_parser("run")
    r.add_argument("--est", type=float, required=True)
    r.add_argument("--workers", type=int, default=6)
    s = sp.add_parser("score")
    s.add_argument("--d3-run")
    sp.add_parser("tables")
    sp.add_parser("selftest")
    a = ap.parse_args()
    import final_check as F
    F.ensure_ignored(OUT)
    if a.cmd == "d0":
        res = d0()
        (OUT / "d0.json").write_text(json.dumps(res, indent=1, default=str))
        print(json.dumps(res, indent=1, default=str))
    elif a.cmd == "pack":
        print(json.dumps(make_pack()))
    elif a.cmd == "records":
        sel, n, ns = run_records()
        print(json.dumps({"records": len(sel), "claims": n, "shipments": ns}))
    elif a.cmd == "run":
        print(run(a.est, a.workers))
    elif a.cmd == "score":
        res = score_all(a.d3_run)
        print(json.dumps({k: v for k, v in res.items() if k != "rows"} | {
            "rows": {k: {x: v[x] for x in ("claims", "positives", "TP", "FP", "FN", "TN", "silent_misreads", "cells",
                                           "claim_level")} for k, v in res["rows"].items()}}, indent=1, default=str))
    elif a.cmd == "tables":
        print(tables()["zh"])
    else:
        selftest()


if __name__ == "__main__":
    main()
