"""Task 25 section 3.2: the final check on the held-out test split, as written in docs/eval/final_check_method.md
(committed first; this script follows it). No model call anywhere in this file.

Subcommands (each one step of the method):
  pack      write the pack the external annotator sees (redacted text, number table, instructions, codes, fill-in
            template) and, OUTSIDE the pack, the key item id -> explanation
  simulate  (trials only) write an answers file without an annotator: from the dev human annotations (--from-gold)
            or from a run's own reading with noise (--from-run); never used on the test split
  build     read the system output and the external answers, compute the disagreements, choose the items to
            adjudicate (method 3.1-3.2) and write the adjudication workbook (Answer 1 / Answer 2 in random order) and
            its key
  final     read the filled workbook, form the reference (method 3.4) and write the final tables (method 4)

Splits: dev, mock4 (public mock round 4) and test. `test` is refused unless --owner-allows-held-out-split is given AND
FL_ALLOW_TEST_SPLIT=1 is set (the project owner runs it; this script never decides that).
Everything row-level is written under the --work directory, which must be git-ignored (checked).

Trial (dev, the 101 explanations with human annotations):
  uv run python scratch/final/final_check.py pack --split dev --work data/interim/final_trial/dev --only-gold
  uv run python scratch/final/final_check.py simulate --work data/interim/final_trial/dev --from-gold
  uv run python scratch/final/final_check.py build --work data/interim/final_trial/dev --run devFullT19routed-055d
  uv run python scratch/final/final_check.py final --work data/interim/final_trial/dev --run devFullT19routed-055d --auto-fill
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "annotation"), str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
from annot_schema import CATEGORY, CLAIM, CLAIM_COARSE, CONFIDENT, NO_CHARGE_NAMED, WHAT  # noqa: E402

SEED = 20261129
BUDGET, HARD_LIMIT, RANDOM_AGREED = 90, 120, 15            # method 3.2
INSTRUCTIONS = ROOT / "docs" / "eval" / "external_annotator_instructions.md"
ANSWER_COLUMNS = ["item_id", "number_id", "as_written", "what", "claim", "category", "confident", "note"]
TAXWORD = re.compile(r"\b(GST|HST|PST|QST|TAX)\b")
COARSE_CLAIM = ("COUNTED", "NOT_COUNTED", "CREDIT", "UNCLEAR")
LABEL = {"COUNTED": "Counted", "NOT_COUNTED": "Not counted", "CREDIT": "Credit", "UNCLEAR": "Unclear"}


# --------------------------------------------------------------------------------------------------- inputs
def load_split(split: str, owner_allows: bool = False) -> list:
    """Records of one split. `test` needs both the owner flag and FL_ALLOW_TEST_SPLIT=1."""
    from freight_lineitems.records import _from_frame, load_dev, load_mock_r4
    if split == "dev":
        return load_dev()
    if split == "mock4":
        return load_mock_r4()
    if split != "test":
        raise SystemExit(f"unknown split {split!r}")
    if not (owner_allows and os.environ.get("FL_ALLOW_TEST_SPLIT") == "1"):
        raise SystemExit("refused: the held-out split is the project owner's step. It needs both "
                         "--owner-allows-held-out-split and FL_ALLOW_TEST_SPLIT=1.")
    import pandas as pd
    from freight_lineitems.config import PROTECTED_READS, assert_readable
    return _from_frame(pd.read_csv(assert_readable(PROTECTED_READS[0]), dtype=str), "test", "test")


def ensure_ignored(path: Path) -> None:
    """Row-level output only under git-ignored paths."""
    path.mkdir(parents=True, exist_ok=True)
    probe = path / ".probe"
    r = subprocess.run(["git", "check-ignore", "-q", str(probe)], cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"{path} is not git-ignored; row-level files must not be tracked")


def item_id(record_id: str) -> str:
    """Opaque, stable id for one explanation (the annotator never sees our record ids)."""
    return "X" + hashlib.sha256(f"{SEED}:{record_id}".encode()).hexdigest()[:8].upper()


# --------------------------------------------------------------------------------------------------- pack
def numbers_of(prep: dict) -> list[dict]:
    p = prep["parse"]
    toks = sorted([(n.span, n.id, n.raw) for n in p.numbers] + [(u.span, u.id, u.raw) for u in p.unrecognized])
    return [{"number_id": i, "as_written": raw} for _, i, raw in toks]


def codes_markdown() -> str:
    out = ["# Allowed codes", "", "Write the code (left column) in the answers file, not the label.", ""]
    for title, opts in (("what", WHAT), ("claim (only when what = MONEY)", CLAIM),
                        ("category (only when claim = COUNTED)", CATEGORY), ("confident (first row of each item)", CONFIDENT)):
        out += [f"## {title}", "", "| Code | Meaning |", "|---|---|", *[f"| {k} | {v[0]} |" for k, v in opts.items()], ""]
    return "\n".join(out)


def build_pack(split: str, work: Path, owner_allows: bool = False, only_ids: set[str] | None = None) -> dict:
    """Write work/pack/ (what the annotator sees) and work/key.json (never in the pack)."""
    from freight_lineitems.pipeline import prepare
    from freight_lineitems.records import group_explanations
    ensure_ignored(work)
    pack = work / "pack"
    pack.mkdir(parents=True, exist_ok=True)
    groups = group_explanations(load_split(split, owner_allows))
    if only_ids is not None:
        groups = [g for g in groups if any(r.record_id in only_ids for r in g)]
    items, key = [], {}
    for g in groups:
        prep = prepare(g[0])
        iid = item_id(g[0].record_id)
        key[iid] = {"explanation": g[0].record_id, "rows": [r.record_id for r in g]}
        items.append({"item_id": iid, "text": prep["redacted"], "numbers": numbers_of(prep)})
    random.Random(SEED).shuffle(items)
    with (pack / "items.jsonl").open("w") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    with (pack / "answers_template.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(ANSWER_COLUMNS)
        for it in items:
            for n in it["numbers"] or [{"number_id": "", "as_written": ""}]:
                w.writerow([it["item_id"], n["number_id"], n["as_written"], "", "", "", "", ""])
    (pack / "INSTRUCTIONS.md").write_text(INSTRUCTIONS.read_text())
    (pack / "codes.md").write_text(codes_markdown())
    (work / "key.json").write_text(json.dumps({"split": split, "items": key}, indent=1))
    return {"items": len(items), "numbers": sum(len(i["numbers"]) for i in items)}


# --------------------------------------------------------------------------------------------------- answers
def read_answers(path: Path, pack_items: list[dict]) -> dict[str, dict]:
    """item id -> {'numbers': {number id: {'what','claim','category'}}, 'confident': bool, 'note'}. Stops with the list
    of problems when an item or number is missing, repeated, extra or has a value outside the codes (method 2)."""
    want = {(it["item_id"], n["number_id"]) for it in pack_items for n in it["numbers"]}
    want |= {(it["item_id"], "") for it in pack_items if not it["numbers"]}
    out: dict[str, dict] = {}
    seen, problems = set(), []
    with path.open() as f:
        for k, row in enumerate(csv.DictReader(f), 2):
            row = {c: (row.get(c) or "").strip() for c in ANSWER_COLUMNS}
            kk = (row["item_id"], row["number_id"])
            if kk not in want:
                problems.append(f"line {k}: {kk} is not in the pack")
                continue
            if kk in seen:
                problems.append(f"line {k}: {kk} answered twice")
                continue
            seen.add(kk)
            it = out.setdefault(row["item_id"], {"numbers": {}, "confident": None, "note": ""})
            if row["confident"]:
                if row["confident"] not in CONFIDENT:
                    problems.append(f"line {k}: confident {row['confident']!r}")
                it["confident"] = row["confident"] == "YES"
            if row["note"]:
                it["note"] = row["note"]
            if not row["number_id"]:
                continue
            w, c, g = row["what"], row["claim"], row["category"]
            if w not in WHAT:
                problems.append(f"line {k}: what {w!r}")
            elif w == "MONEY" and c not in CLAIM:
                problems.append(f"line {k}: claim {c!r} for a money amount")
            elif w == "MONEY" and c == "COUNTED" and g not in CATEGORY:
                problems.append(f"line {k}: category {g!r} for a counted amount")
            it["numbers"][row["number_id"]] = {"what": w, "claim": c if w == "MONEY" else "", "category": g if c == "COUNTED" else ""}
    problems += [f"missing answer for {kk}" for kk in sorted(want - seen)]
    problems += [f"item {i}: no confident / not sure on any row" for i, it in out.items() if it["confident"] is None]
    if problems:
        raise SystemExit("answers file rejected:\n  " + "\n  ".join(problems[:50]) + (f"\n  ... {len(problems)} in all" if len(problems) > 50 else ""))
    return out


def external_view(ans: dict) -> dict[str, dict]:
    """External answer of one item in the comparison vocabulary: is_money, claim (COUNTED / NOT_COUNTED / CREDIT /
    UNCLEAR), category."""
    out = {}
    for nid, a in ans["numbers"].items():
        money = a["what"] == "MONEY"
        claim = (CLAIM_COARSE[a["claim"]] if money else "NOT_COUNTED")
        out[nid] = {"is_money": money, "claim": claim, "category": a["category"] if claim == "COUNTED" else ""}
    return out


# --------------------------------------------------------------------------------------------------- system side
def system_sides(runs: str) -> dict[str, dict]:
    """system_side of several runs (comma-separated run ids; task 37: the two halves of one group), merged. The runs
    must not share an explanation."""
    out: dict[str, dict] = {}
    for run in [r.strip() for r in runs.split(",") if r.strip()]:
        side = system_side(run)
        both = set(side) & set(out)
        if both:
            raise SystemExit(f"runs {runs} share {len(both)} explanations, e.g. {sorted(both)[:3]}")
        out |= side
    return out


def system_side(run: str) -> dict[str, dict]:
    """Explanation id -> what the comparison needs from the system: its reading in the comparison vocabulary, the
    signed counted sum, whether it was sent to a person, the number table, text and source-row PKs. A run with a
    stored shipments.jsonl (any run after task 20, so the final run) is read as stored; an older run is recomputed by
    the replay path of tasks 20-23c (t19_eval.views)."""
    from freight_lineitems.config import RUNS_DIR
    import compare_variants as cv
    return side_from_dir(RUNS_DIR / cv.replay.find_run(run), run)


def side_from_dir(rd: Path, run: str) -> dict[str, dict]:
    """system_side of the run stored in folder `rd` (task 38: tests and the rehearsal call it on a folder)."""
    import metrics as M
    from mock_eval import signed_sum
    if (rd / "shipments.jsonl").exists():
        ex = {json.loads(x)["record_id"]: json.loads(x) for x in (rd / "records.jsonl").read_text().splitlines() if x.strip()}
        ships = {json.loads(x)["shipment_key"]: json.loads(x) for x in (rd / "shipments.jsonl").read_text().splitlines() if x.strip()}
        sent = {k: e["judgment"]["recommendation"] != "PASSED_CHECKS"
                or ships[e["facts"]["source"]["shipment_key"]]["shipment_flags_recommendation"] != "PASSED_CHECKS"
                for k, e in ex.items()}
        from freight_lineitems.ledger import flag_claims, parse_state
        ship_types: dict[str, set] = {}          # task 37: review types of the shipment flags shown on each claim
        shown: dict[str, list] = {}              # task 38: the shipment flags shown on each claim (as on the page)
        for sh in ships.values():
            for f in sh.get("flags") or []:
                for d in flag_claims(sh, f):
                    shown.setdefault(d, []).append(f)
                if f.get("review_type"):
                    for d in flag_claims(sh, f):
                        ship_types.setdefault(d, set()).add(f["review_type"])
        # task 38 (audits A02 / F-03, method section 8.1): the page state of each claim is the one the run stored
        # (judgment.parse_state, the review page's Parsed / Parsed, flagged / No reading). It is computed again here
        # with the page's own function (ledger.parse_state) from the stored flags; a difference stops the scoring.
        page = {}
        for k, e in ex.items():
            again = parse_state(e, shown.get(k))
            stored = e["judgment"].get("parse_state")
            if stored is not None and stored != again:
                raise SystemExit(f"run {run}: claim {k} is stored as {stored} but its flags give {again}; the scoring "
                                 "uses the page state and cannot go on")
            page[k] = stored or again
    else:
        import t19_eval as T19
        ex, ships, sent = T19.views(run)
        ship_types, page = {}, {}
    import spaced_tables as ST
    out = {}
    for k, e in ex.items():
        view = M.model_view(e)
        # task 49 (F01 / E-01, method section 12): the spaced-number step rebuilt this claim's table, so the reference
        # (keyed by the pack's ids = the parser's own table) is compared at claim level, with the parser's table
        changed = bool(e["facts"].get("spaced_numbers")) and ST.table_changed(e)
        ptable = ST.parser_table(e) if changed else None
        sys_v = {}
        for _, nid, _raw in M.table_rows(e):
            m = (view or {}).get(nid)
            if m is None:
                sys_v[nid] = {"is_money": None, "claim": "MISSING", "categories": set()}
            else:
                sys_v[nid] = {"is_money": bool(m["is_money"]), "claim": m["claim3"], "categories": set(m["categories"])}
        out[k] = {"view": sys_v, "sum": signed_sum(e["facts"].get("reading"), e["facts"]["number_table"]),
                  "sent": bool(sent[k]), "rows": M.table_rows(e), "text": e["facts"].get("text_redacted") or "",
                  "pks": [s.get("pk") for s in e["facts"].get("source_rows") or []],
                  "shipment_key": e["facts"]["source"]["shipment_key"], "result": e,
                  "new_total": (ships.get(e["facts"]["source"]["shipment_key"]) or {}).get("new_total"),
                  # task 37 (method 7): the review types a person sees on this claim (its own flags and the shipment
                  # flags shown on it), and the model of its final reading (a group run records it)
                  "review_types": {f["review_type"] for f in e["judgment"]["flags"] if f.get("review_type")}
                  | ship_types.get(k, set()),
                  "reading_model": ((e.get("process") or {}).get("model_route") or {}).get("reading_model"),
                  "stated_amount_due_id": (e["facts"].get("reading") or {}).get("stated_amount_due_id"),
                  # task 38: the page state (None for a run before task 30, which stored none)
                  "parse_state": page.get(k),
                  # task 49: compared at claim level; the reference's rows are the parser's table
                  "table_changed": changed, "parser_table": ptable,
                  "ref_rows": M.table_rows({"facts": {"number_table": ptable}}) if changed else None}
    return out


# Task 38 (audit A03): the reference reading of a claim is built from the reference and the claim's full number table
# only; nothing of the system's reading, kind, codes, status or failure is kept. Codes come from the reference
# category at category level: a category with one taxonomy code takes it (FUEL -> FUEL.SURCHARGE), TAX takes
# TAX.UNSPECIFIED, a category with several codes takes OTHER with the category as its phrase (so two amounts of the
# same category count as the same charge, two of different categories never do), NO_CHARGE_NAMED takes none.
REF_KIND_OF_WHAT = {"WEIGHT": "QUANTITY", "QUANTITY": "QUANTITY", "RATE": "RATE", "PERCENT": "RATE", "DATE": "REFERENCE",
                    "ID": "REFERENCE"}


class NotBuildable(ValueError):
    """The reference reading of a claim cannot be built (the reason is the message)."""


def reference_codes(category: str) -> tuple[list[str], str | None]:
    from freight_lineitems.config import CODES
    if category == NO_CHARGE_NAMED or not category:
        return [], None
    if category == "TAX":
        return ["TAX.UNSPECIFIED"], None
    codes = [c for c, v in CODES.items() if v["category"] == category]
    if len(codes) == 1 and codes[0] != "OTHER":
        return codes, None
    if category in CATEGORY or codes:
        return ["OTHER"], f"{category} (reference category)"
    raise NotBuildable(f"category {category!r} is not a taxonomy category")


def reference_judgment(nid: str, h: dict, fine: str | None) -> dict:
    """One number of the reference reading (a NumberJudgment) from its reference cell (coarse, and the fine claim code
    when known: NOT_HISTORY, NOT_TOTAL, NOT_REFERENCE)."""
    j = {"id": nid, "is_credit": False, "charge_codes": [], "other_phrase": None, "evidence_phrase": "(reference)",
         "exclusion_phrase": None}
    if not h["is_money"]:
        what = (fine or "").removeprefix("NOT_MONEY:")
        return j | {"kind": REF_KIND_OF_WHAT.get(what, "REFERENCE"), "status": "NONE"}
    if h["claim"] == "COUNTED":
        codes, phrase = reference_codes(h["category"])
        kind = "TAX_AMOUNT" if h["category"] == "TAX" else ("UNSPECIFIED_AMOUNT" if not codes else "CHARGE_AMOUNT")
        return j | {"kind": kind, "status": "CLAIMED", "charge_codes": codes, "other_phrase": phrase}
    if h["claim"] == "CREDIT":
        return j | {"kind": "UNSPECIFIED_AMOUNT", "status": "CLAIMED", "is_credit": True}
    if h["claim"] == "UNCLEAR":
        raise NotBuildable(f"{nid} is Unclear in the reference")
    if fine == "NOT_TOTAL":
        return j | {"kind": "TOTAL", "status": "NONE"}
    if fine == "NOT_REFERENCE":
        return j | {"kind": "REFERENCE", "status": "NONE"}
    return j | {"kind": "CHARGE_AMOUNT", "status": "BILLED"}       # NOT_HISTORY, or not counted without a reason


def reading_from_reference(result: dict, ref: dict[str, dict], fine: dict[str, str] | None = None) -> dict:
    """A pipeline result for one claim whose reading is the reference's (method 4, shipment totals; task 38, A03):
    the claim's source, rows and full number table, a reading built from the reference cell of every number
    (reference_judgment) with one line item per counted or credit amount, parse status PASSED_CHECKS, no flags. The
    system's reading, its kind and codes, its failure and its flags are not used. Raises NotBuildable when a number
    of the table has no reference cell, a reference cell names a number the table does not have, or a cell is
    Unclear."""
    f = result["facts"]
    nt = f["number_table"]
    ids = [n["id"] for n in nt["numbers"]] + [u["id"] for u in nt["unrecognized"]]
    extra = sorted(set(ref) - set(ids))
    if extra:
        raise NotBuildable(f"the reference names numbers the table does not have: {extra}")
    lacking = [i for i in ids if i not in ref]
    if lacking:
        raise NotBuildable(f"numbers of the table without a reference cell: {lacking}")
    from annot_schema import CATEGORY as CAT_LABEL
    unrec = {u["id"]: u for u in nt["unrecognized"]}
    numbers, reads, items = [], [], []
    for nid in ids:
        j = reference_judgment(nid, ref[nid], (fine or {}).get(nid))
        if nid in unrec:
            reads.append({"region_id": nid, "digits_read": "".join(ch for ch in unrec[nid]["raw"] if ch.isdigit()),
                          "as_number": j})
        else:
            numbers.append(j)
        if j["status"] == "CLAIMED":
            cat = ref[nid]["category"]
            items.append({"amount_ref": nid, "charge_codes": [],
                          "raw_charge_label": CAT_LABEL[cat][0] if cat in CAT_LABEL else None,
                          "carrier_stated_reason": None, "carrier_stated_basis_type": "NONE", "carrier_stated_basis": None})
    reading = {"response_type": "FIRST", "reason": None, "numbers": numbers, "line_items": items, "relations": [],
               "unrecognized_reads": reads, "earlier_claim_quote": None, "stated_amount_due_id": None,
               "stated_amount_due_evidence": None}
    facts = {k: json.loads(json.dumps(v, default=str)) for k, v in f.items()
             if k in ("source", "source_rows", "n_rows", "n_orders", "number_table", "text_redacted", "invoice_key",
                      "origin_country", "destination_country", "currency", "currency_basis")}
    facts |= {"parse_status": "PASSED_CHECKS", "reading": reading, "claim": None, "stated_amount_due": None}
    return {"schema_version": result.get("schema_version"), "record_id": result["record_id"], "facts": facts,
            "judgment": {"flags": [], "recommendation": "PASSED_CHECKS", "diagnostics": []},
            "process": {"model_ran": False, "reference_reading": True}}


def shipment_totals(references: dict[str, dict], side: dict, key: dict, fine: dict | None = None) -> dict:
    """Share of shipments whose default New total equals the one the same roll-up code gives on the reference readings
    (reading_from_reference: built from the reference and the number table only, task 38 A03). A shipment is left out,
    and counted by why, when not every claim of it has a reference, when a claim's reference has an Unclear cell, or
    when a claim's reference reading cannot be built. Not independent of the roll-up rules (method 4).

    Task 41 (audit R02): the shipments are those of the run (`side`), so a shipment none of whose claims has a
    reference is counted under not_every_claim_has_a_reference too (missing_reference tells whole and part apart)."""
    from freight_lineitems.history_sources import NO_HISTORY
    from freight_lineitems.pipeline import shipments_of
    item_of = {v["explanation"]: iid for iid, v in key.items()}
    claims_of: dict[str, list[str]] = {}
    for cid, e in side.items():
        claims_of.setdefault(e["shipment_key"], []).append(cid)
    n = eq = 0
    excluded: Counter = Counter()
    missing_ref: Counter = Counter()
    examples: dict[str, list] = {}
    for sk, cids in sorted(claims_of.items()):
        iids = [item_of[c] for c in cids if c in item_of and item_of[c] in references]
        if len(iids) != len(cids):
            excluded["not_every_claim_has_a_reference"] += 1
            missing_ref["whole_shipment" if not iids else "part_of_shipment"] += 1
            continue
        if any(ref_sum(references[i], reference_rows(side[key[i]["explanation"]])) is None for i in iids):
            excluded["reference_unclear"] += 1
            continue
        try:
            res = [reading_from_reference(_result_for_reference(side[key[i]["explanation"]]), references[i],
                                          (fine or {}).get(i)) for i in iids]
        except NotBuildable as e:
            excluded["reference_reading_not_buildable"] += 1
            examples.setdefault("reference_reading_not_buildable", []).append(str(e)[:120])
            continue
        ref_total = shipments_of(res, prior_history=NO_HISTORY)[0]["new_total"]     # task 31: said explicitly
        sys_total = side[key[iids[0]]["explanation"]]["new_total"]
        n += 1
        eq += ref_total is not None and sys_total is not None and abs(Decimal(ref_total) - Decimal(sys_total)) <= Decimal("0.005")
    return {"k": eq, "n": n, "ci95": wilson(eq, n), "skipped_shipments": sum(excluded.values()),
            "excluded": dict(excluded), "missing_reference": dict(missing_ref), "not_buildable_examples": examples.get("reference_reading_not_buildable", [])[:3],
            "note": "computed by our roll-up code from reference readings built from the reference and the number "
                    "table only; charges compared at category level; not independent of the roll-up rules"}


def _result_for_reference(e: dict) -> dict:
    """The stored result whose number table the reference reading is built on: the run's, or for a claim whose table
    the spaced-number step rebuilt, the same result with the parser's own table (task 49, method section 12)."""
    if not e.get("table_changed"):
        return e["result"]
    r = e["result"]
    return r | {"facts": r["facts"] | {"number_table": e["parser_table"]}}


# --------------------------------------------------------------------------------------------------- comparison
def reference_rows(e: dict) -> list:
    """The number rows the reference's ids refer to: the run's table, or for a claim whose table the spaced-number
    step rebuilt, the parser's own table (task 49, method section 12)."""
    return e.get("ref_rows") or e["rows"]


def ref_sum(ref: dict[str, dict], rows: list) -> Decimal | None:
    """Signed sum of the counted amounts of a reference; None when any cell is Unclear."""
    from agreement import number_value
    raw = {nid: r for _, nid, r in rows}
    s = Decimal(0)
    for nid, a in ref.items():
        if a["claim"] == "UNCLEAR":
            return None
        if a["claim"] in ("COUNTED", "CREDIT"):
            v = number_value(nid, raw[nid])
            s += -v if a["claim"] == "CREDIT" else v
    return s


def differences(sys_e: dict, ref: dict[str, dict]) -> list[str]:
    """The G8 conditions (task 15 section 1.1) of the system's reading against a reference reading: per number money or
    not, counted / not counted / credit, category of an amount both count; and the counted sum. Unclear numbers of
    the reference are skipped (they are G1).

    Task 49 (F01 / E-01, method section 12): a claim whose number table the spaced-number step rebuilt is compared at
    claim level only: its counted sum against the reference's (on the parser's table); no number-by-number
    condition."""
    if sys_e.get("table_changed"):
        rs = ref_sum(ref, reference_rows(sys_e))
        return ["sum"] if rs is not None and rs != sys_e["sum"] else []
    out = []
    for nid, h in ref.items():
        if h["claim"] == "UNCLEAR":
            continue
        m = sys_e["view"].get(nid) or {"is_money": None, "claim": "MISSING", "categories": set()}
        if h["is_money"] != m["is_money"]:
            out.append(f"{nid}:money")
        if h["claim"] != m["claim"]:
            out.append(f"{nid}:claim")
        elif h["claim"] == "COUNTED" and h["category"] and h["category"] not in m["categories"]:
            out.append(f"{nid}:category")
    rs = ref_sum(ref, sys_e["rows"])
    if rs is not None and rs != sys_e["sum"]:
        out.append("sum")
    return out


def classify(sys_side_: dict, ext: dict[str, dict], key: dict) -> dict[str, list[str]]:
    """Method 3.1: item ids by group: disagree, unsure (agree, but not sure or an Unclear cell), agreed."""
    groups = {"disagree": [], "unsure": [], "agreed": []}
    for iid, ans in sorted(ext.items()):
        e = sys_side_[key[iid]["explanation"]]
        ev = external_view(ans)
        if differences(e, ev):
            groups["disagree"].append(iid)
        elif not ans["confident"] or any(a["claim"] == "UNCLEAR" for a in ev.values()):
            groups["unsure"].append(iid)
        else:
            groups["agreed"].append(iid)
    return groups


def select(groups: dict[str, list[str]], seed: int = SEED) -> tuple[list[str], dict]:
    """Method 3.2. Returns the chosen item ids (disagreements first, then not sure, then the random agreed) and the
    counts per group, chosen and available."""
    rng = random.Random(seed)
    d, u, a = (sorted(groups[k]) for k in ("disagree", "unsure", "agreed"))
    agreed = rng.sample(a, min(RANDOM_AGREED, len(a)))
    room = BUDGET - RANDOM_AGREED
    if len(d) + len(u) <= room:
        dd, uu, rule = d, u, "all disagreements and all not-sure items"
    elif len(d) <= room:
        dd, uu, rule = d, rng.sample(u, room - len(d)), "all disagreements; not-sure items sampled"
    elif len(d) <= HARD_LIMIT - RANDOM_AGREED:
        dd, uu, rule = d, [], "all disagreements, no not-sure items (beyond 1.5 h, within the 2 h limit)"
    else:
        dd, uu, rule = rng.sample(d, HARD_LIMIT - RANDOM_AGREED), [], "disagreements sampled at the 2 h limit"
    chosen = sorted(dd) + sorted(uu) + sorted(agreed)
    stats = {"rule": rule, "available": {k: len(v) for k, v in groups.items()},
             "chosen": {"disagree": len(dd), "unsure": len(uu), "agreed": len(agreed)}, "total": len(chosen)}
    return chosen, stats


# --------------------------------------------------------------------------------------------------- workbook
def system_as_answer(e: dict) -> dict[str, dict]:
    """The system's reading in the coarse vocabulary shown to the adjudicator."""
    out = {}
    for nid, m in e["view"].items():
        cats = sorted(m["categories"]) if m["claim"] == "COUNTED" else []
        out[nid] = {"is_money": m["is_money"], "claim": m["claim"] if m["claim"] in COARSE_CLAIM else "NOT_COUNTED",
                    "category": " + ".join(cats)}
    return out


def _show(a: dict | None) -> tuple[str, str, str]:
    if a is None:
        return ("(no answer)", "", "")
    money = "Money" if a["is_money"] else ("Not money" if a["is_money"] is False else "(no answer)")
    claim = LABEL.get(a["claim"], "") if a["is_money"] else ""
    cat = " + ".join(CATEGORY[c][0] if c in CATEGORY else c for c in a["category"].split(" + ") if c) if a["claim"] == "COUNTED" else ""
    return (money, claim, cat)


def write_workbook(work: Path, chosen: list[str], sys_side_: dict, ext: dict, key: dict, members: int) -> None:
    """Method 3.3: one block per item; Answer 1 / Answer 2 in random order (key kept outside the workbook)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.worksheet.datavalidation import DataValidation
    rng = random.Random(SEED + 1)
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    for row in [
        ["Adjudication workbook (one round)"], [""],
        ["Each item is one carrier explanation: the text, every number our code found, and two answers side by side."],
        ["The answers are labelled 1 and 2 at random. Do not try to find out which one came from where."],
        ["For each item choose in column 'Choice' (first row of the item): 1, 2, or OWN."],
        ["OWN: fill the three 'Own' columns on every row of the item, and write a reason."],
        ["Own values: money = Money / Not money; claim = Counted / Not counted / Credit / Unclear; category = one label of the list."],
        ["Judge from the text only, with the annotation guide. Never judge whether a charge should be paid."],
        ["Write your member number in column 'Member' if the item is yours (rule: item number modulo members)."],
        ["Record the minutes you spent at the end, on this sheet, cell B12."],
        [""], ["Minutes spent:", ""], ["Members:", members],
        [""], ["Category labels:"], *[[v[0]] for v in CATEGORY.values()]]:
        ins.append(row)
    ws = wb.create_sheet("Items")
    head = ["Item", "Member", "Text", "Number", "As written", "Answer 1: money", "Answer 1: claim", "Answer 1: category",
            "Answer 2: money", "Answer 2: claim", "Answer 2: category", "Choice", "Own: money", "Own: claim",
            "Own: category", "Reason"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    order = {}
    dv = DataValidation(type="list", formula1='"1,2,OWN"', allow_blank=True)
    ws.add_data_validation(dv)
    for k, iid in enumerate(chosen):
        e = sys_side_[key[iid]["explanation"]]
        sys_a, ext_a = system_as_answer(e), external_view(ext[iid])
        first_is_system = rng.random() < 0.5
        order[iid] = {"answer_1": "system" if first_is_system else "external", "member": k % members + 1}
        a1, a2 = (sys_a, ext_a) if first_is_system else (ext_a, sys_a)
        rows = e["rows"] or [(None, "", "")]
        for j, (_, nid, raw) in enumerate(rows):
            r = [iid if j == 0 else "", k % members + 1 if j == 0 else "", e["text"] if j == 0 else "", nid, raw,
                 *_show(a1.get(nid)), *_show(a2.get(nid)), "", "", "", "", ""]
            ws.append(r)
            if j == 0:
                dv.add(ws.cell(row=ws.max_row, column=12))
                ws.cell(row=ws.max_row, column=3).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDEFGHIJKLMNOP", (11, 8, 60, 7, 14, 11, 12, 22, 11, 12, 22, 8, 11, 12, 22, 30)):
        ws.column_dimensions[col].width = w
    wb.save(work / "adjudication_workbook.xlsx")
    (work / "adjudication_key.json").write_text(json.dumps(order, indent=1))


def read_workbook(path: Path, chosen: list[str], sys_side_: dict, ext: dict, key: dict, order: dict) -> dict[str, dict]:
    """Item id -> {'choice': 'system'|'external'|'own', 'reference': {...}, 'reason'} for every chosen item. Stops on an
    item without a valid choice, or an OWN item without a reason."""
    from openpyxl import load_workbook
    ws = load_workbook(path)["Items"]
    lab_cat = {v[0]: c for c, v in CATEGORY.items()}
    lab_claim = {v: k for k, v in LABEL.items()}
    res, cur, problems = {}, None, []
    for row in ws.iter_rows(min_row=2, values_only=True):
        iid, nid = row[0], row[3]
        if iid:
            cur = str(iid)
            choice = str(row[11] or "").strip().upper()
            res[cur] = {"choice_raw": choice, "own": {}, "reason": str(row[15] or "").strip()}
        if cur and any(row[12:15]):
            res[cur]["own"][nid] = {"is_money": (row[12] or "").strip() == "Money",
                                    "claim": lab_claim.get((row[13] or "").strip(), "NOT_COUNTED"),
                                    "category": lab_cat.get((row[14] or "").strip(), "")}
    out = {}
    for iid in chosen:
        r = res.get(iid)
        if r is None or r["choice_raw"] not in ("1", "2", "OWN"):
            problems.append(f"{iid}: no valid choice")
            continue
        e = sys_side_[key[iid]["explanation"]]
        sys_a, ext_a = system_as_answer(e), external_view(ext[iid])
        if r["choice_raw"] == "OWN":
            if not r["reason"]:
                problems.append(f"{iid}: OWN without a reason")
            lacking = [nid for _, nid, _ in e["rows"] if nid not in r["own"]]
            if lacking:
                problems.append(f"{iid}: OWN without own values for {lacking}")
            out[iid] = {"choice": "own", "reference": dict(r["own"]), "reason": r["reason"]}
        else:
            src = order[iid]["answer_1"] if r["choice_raw"] == "1" else ("external" if order[iid]["answer_1"] == "system" else "system")
            ref = sys_a if src == "system" else ext_a
            out[iid] = {"choice": src, "reference": {k: v | {"category": v["category"].split(" + ")[0]} for k, v in ref.items()},
                        "reason": r["reason"]}
    if problems:
        raise SystemExit("workbook rejected:\n  " + "\n  ".join(problems))
    return out


# --------------------------------------------------------------------------------------------------- final tables
def wilson(k: int, n: int) -> list | None:
    import confusion as C
    w = C.wilson(k, n)
    return [max(0.0, w[0]) + 0.0, min(100.0, w[1])] if w else None


def gates(e: dict, ref: dict[str, dict]) -> list[str]:
    """Task-15 strict definition (G1 here: an Unclear cell in the reference; G2 does not apply)."""
    g = []
    counted = [a for a in ref.values() if a["claim"] == "COUNTED"]
    if any(a["claim"] == "UNCLEAR" for a in ref.values()):
        g.append("G1")
    if any(a["category"] == NO_CHARGE_NAMED for a in counted):
        g.append("G3")
    if any(a["category"] == "OTHER" for a in counted):
        g.append("G4")
    if not e["text"].strip() or not re.search(r"[A-Za-z]", e["text"]):
        g.append("G5")
    if TAXWORD.search(e["text"].upper()) and not any(a["category"] == "TAX" for a in counted):
        g.append("G6")
    pks = [p for p in e["pks"]]
    if len(pks) > 1 and (any(not p for p in pks) or len(set(pks)) < len(pks)):
        g.append("G7")
    if differences(e, ref):
        g.append("G8")
    return g


def final_tables(references: dict[str, dict], sys_side_: dict, key: dict, groups_of: dict[str, str]) -> dict:
    rows = []
    for iid, ref in references.items():
        e = sys_side_[key[iid]["explanation"]]
        g = gates(e, ref)
        rs = ref_sum(ref, reference_rows(e))
        rows.append({"item": iid, "positive": bool(g), "gates": g, "sent": e["sent"], "group": groups_of[iid],
                     "sum_equal": rs == e["sum"], "unclear": rs is None, "table_changed": bool(e.get("table_changed"))})

    def matrix(rs):
        c = Counter(("TP" if r["sent"] else "FN") if r["positive"] else ("FP" if r["sent"] else "TN") for r in rs)
        tp, fp, fn, tn = (c[k] for k in ("TP", "FP", "FN", "TN"))
        pct = lambda k, n: round(100 * k / n, 1) if n else None  # noqa: E731
        return {"TP": tp, "FP": fp, "FN": fn, "TN": tn,
                "recall": {"value": pct(tp, tp + fn), "positives": tp + fn, "ci95": wilson(tp, tp + fn)},
                "FOR": {"value": pct(fn, fn + tn), "n": fn + tn, "ci95": wilson(fn, fn + tn)},
                "precision": {"value": pct(tp, tp + fp), "n": tp + fp, "ci95": wilson(tp, tp + fp)},
                "recall_ge_95": (tp + fn) > 0 and 100 * tp / (tp + fn) >= 95,
                "FOR_le_2": (fn + tn) > 0 and 100 * fn / (fn + tn) <= 2,
                "precision_ge_60": (tp + fp) > 0 and 100 * tp / (tp + fp) >= 60}
    known = [r for r in rows if not r["unclear"]]
    agreed_sample = [r for r in rows if r["group"] == "agreed_sampled"]
    hidden = sum(1 for r in agreed_sample if "G8" in r["gates"])
    return {"claims": len(rows), "routing": matrix(rows),
            "routing_without_unadjudicated_disagreements": matrix([r for r in rows if r["group"] != "disagree_not_adjudicated"]),
            "reading_sum_equal": {"k": sum(r["sum_equal"] for r in known), "n": len(known),
                                  "ci95": wilson(sum(r["sum_equal"] for r in known), len(known))},
            "gate_counts": dict(Counter(g for r in rows for g in r["gates"])),
            "groups": dict(Counter(r["group"] for r in rows)),
            "hidden_error_estimate": {"agreed_sample": len(agreed_sample), "wrong_after_adjudication": hidden,
                                      "ci95": wilson(hidden, len(agreed_sample))},
            "_rows": rows}


# --------------------------------------------------------------------------------------------------- simulate (trials)
def simulate_from_gold(work: Path) -> int:
    """Dev trial: the external answers are the dev human annotations (final_gold.csv), keyed by the pack's items."""
    key = json.loads((work / "key.json").read_text())["items"]
    by_row = {r: iid for iid, v in key.items() for r in v["rows"]}
    gold = list(csv.DictReader((ROOT / "data" / "interim" / "annotation" / "final" / "final_gold.csv").open()))
    items = [json.loads(x) for x in (work / "pack" / "items.jsonl").read_text().splitlines()]
    want = {it["item_id"]: it for it in items}
    rows, seen = [], set()
    for g in gold:
        iid = by_row.get(g["record_id"])
        if iid is None or (iid, g["number_id"]) in seen:
            continue
        seen.add((iid, g["number_id"]))
        claim = g["claim"] if g["what"] == "MONEY" else ""
        rows.append([iid, g["number_id"], g["number_raw"], g["what"], claim, g["category"] if claim == "COUNTED" else "",
                     g["confident"] if g["confident"] else "", ""])
    first = {}
    for r in rows:
        first.setdefault(r[0], r)
    for r in first.values():
        r[6] = r[6] or "YES"
    for r in rows:
        if r is not first[r[0]]:
            r[6] = ""
    covered = {r[0] for r in rows}
    with (work / "external_answers.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(ANSWER_COLUMNS)
        w.writerows(rows)
    # the pack must hold exactly the covered items, with the same numbers
    missing = [(i, n["number_id"]) for i in covered for n in want[i]["numbers"] if (i, n["number_id"]) not in seen]
    if missing:
        raise SystemExit(f"gold does not cover the pack's numbers for {len(missing)} rows, e.g. {missing[:3]}")
    return len(covered)


def simulate_from_run(work: Path, run: str, noise: float) -> int:
    """Mock trial: answers derived from the run's own reading, with a share `noise` of items changed on purpose, to
    exercise every path (disagree / unsure / agreed). Tests the mechanics only, never a measurement."""
    key = json.loads((work / "key.json").read_text())["items"]
    side = system_side(run)
    rng = random.Random(SEED + 2)
    rows = []
    for iid, v in sorted(key.items()):
        e = side[v["explanation"]]
        a = system_as_answer(e)
        change = rng.random() < noise
        unsure = rng.random() < noise
        for j, (_, nid, raw) in enumerate(e["rows"] or [(None, "", "")]):
            if not nid:
                rows.append([iid, "", "", "", "", "", "NO" if unsure else "YES", ""])
                continue
            m = a.get(nid) or {"is_money": False, "claim": "NOT_COUNTED", "category": ""}
            what = "MONEY" if m["is_money"] else "ID"
            claim = {"COUNTED": "COUNTED", "CREDIT": "CREDIT", "NOT_COUNTED": "NOT_TOTAL", "MISSING": "UNCLEAR"}.get(m["claim"], "NOT_TOTAL")
            cat = m["category"].split(" + ")[0] if claim == "COUNTED" else ""
            if cat and cat not in CATEGORY:
                cat = "OTHER"
            if change and j == 0 and what == "MONEY":
                claim, cat = ("NOT_HISTORY", "") if claim == "COUNTED" else ("COUNTED", NO_CHARGE_NAMED)
            rows.append([iid, nid, raw, what, claim if what == "MONEY" else "", cat, ("NO" if unsure else "YES") if j == 0 else "", ""])
    with (work / "external_answers.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(ANSWER_COLUMNS)
        w.writerows(rows)
    return len(key)


def auto_fill(work: Path, rule: str = "external") -> None:
    """Trials only: fill the workbook's Choice column without a person (every item takes the external answer), so
    `final` can be exercised end to end."""
    from openpyxl import load_workbook
    order = json.loads((work / "adjudication_key.json").read_text())
    wb = load_workbook(work / "adjudication_workbook.xlsx")
    ws = wb["Items"]
    for row in ws.iter_rows(min_row=2):
        iid = row[0].value
        if iid:
            row[11].value = "2" if order[iid]["answer_1"] == "system" else "1"
    wb["Instructions"]["B12"] = 0
    wb.save(work / "adjudication_workbook_filled.xlsx")


# --------------------------------------------------------------------------------------------------- CLI
def _pack_items(work: Path) -> list[dict]:
    return [json.loads(x) for x in (work / "pack" / "items.jsonl").read_text().splitlines()]


def main() -> None:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("pack")
    p.add_argument("--split", required=True, choices=["dev", "mock4", "test"])
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--owner-allows-held-out-split", action="store_true")
    p.add_argument("--only-gold", action="store_true", help="dev trial: only the explanations with human annotations")
    p.add_argument("--only-run", help="trial: only the explanations of this stored run")
    s = sp.add_parser("simulate")
    s.add_argument("--work", type=Path, required=True)
    s.add_argument("--from-gold", action="store_true")
    s.add_argument("--from-run")
    s.add_argument("--noise", type=float, default=0.15)
    b = sp.add_parser("build")
    b.add_argument("--work", type=Path, required=True)
    b.add_argument("--run", required=True)
    b.add_argument("--answers", type=Path, help="default: <work>/external_answers.csv")
    b.add_argument("--members", type=int, default=4)
    f = sp.add_parser("final")
    f.add_argument("--work", type=Path, required=True)
    f.add_argument("--run", required=True)
    f.add_argument("--answers", type=Path)
    f.add_argument("--workbook", type=Path, help="default: <work>/adjudication_workbook_filled.xlsx")
    f.add_argument("--auto-fill", action="store_true", help="trials only: fill the workbook without a person")
    a = ap.parse_args()
    work = a.work.resolve()
    ensure_ignored(work)
    if a.cmd == "pack":
        only = None
        if a.only_gold:
            only = {g["record_id"] for g in csv.DictReader((ROOT / "data" / "interim" / "annotation" / "final" / "final_gold.csv").open())}
        if a.only_run:
            from freight_lineitems.config import RUNS_DIR
            import compare_variants as cv
            rd = RUNS_DIR / cv.replay.find_run(a.only_run)
            only = (only or set()) | {s["record_id"] for x in (rd / "records.jsonl").read_text().splitlines() if x.strip()
                                      for s in json.loads(x)["facts"].get("source_rows") or [{"record_id": json.loads(x)["record_id"]}]}
        print(json.dumps(build_pack(a.split, work, a.owner_allows_held_out_split, only)))
        return
    if a.cmd == "simulate":
        if json.loads((work / "key.json").read_text())["split"] == "test":
            raise SystemExit("simulate is for trials only; never on the test split")
        n = simulate_from_gold(work) if a.from_gold else simulate_from_run(work, a.from_run, a.noise)
        print(f"simulated answers for {n} items -> {work / 'external_answers.csv'}")
        return
    key = json.loads((work / "key.json").read_text())["items"]
    items = _pack_items(work)
    ext = read_answers(a.answers or work / "external_answers.csv", items)
    side = system_side(a.run)
    missing = [i for i in ext if key[i]["explanation"] not in side]
    if missing:
        raise SystemExit(f"{len(missing)} pack items are not in run {a.run}, e.g. {missing[:3]}")
    groups = classify(side, ext, key)
    if a.cmd == "build":
        chosen, stats = select(groups)
        write_workbook(work, chosen, side, ext, key, a.members)
        (work / "selection.json").write_text(json.dumps({"stats": stats, "chosen": chosen, "groups": groups}, indent=1))
        print(json.dumps(stats))
        return
    sel = json.loads((work / "selection.json").read_text())
    if a.auto_fill:
        auto_fill(work)
    adj = read_workbook(a.workbook or work / "adjudication_workbook_filled.xlsx", sel["chosen"], side, ext, key,
                        json.loads((work / "adjudication_key.json").read_text()))
    chosen = set(sel["chosen"])
    refs, group_of = {}, {}
    for iid in ext:
        g = next(k for k, v in groups.items() if iid in v)
        if iid in chosen:
            refs[iid] = adj[iid]["reference"]
            group_of[iid] = {"disagree": "disagree_adjudicated", "unsure": "unsure_adjudicated", "agreed": "agreed_sampled"}[g]
        else:
            refs[iid] = external_view(ext[iid])
            group_of[iid] = {"disagree": "disagree_not_adjudicated", "unsure": "unsure_not_adjudicated", "agreed": "agreed"}[g]
    res = final_tables(refs, side, key, group_of)
    res["shipment_new_total_equal"] = shipment_totals(refs, side, key)
    res["adjudication"] = {"stats": sel["stats"], "choices": dict(Counter(v["choice"] for v in adj.values()))}
    (work / "final_rows.json").write_text(json.dumps(res.pop("_rows"), indent=1, default=str))
    (work / "final_tables.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
