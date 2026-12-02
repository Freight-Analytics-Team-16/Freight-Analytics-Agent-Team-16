"""Tasks 37 and 38: the outcome tables of the independent check, per group and per reference variant
(docs/eval/final_check_method.md sections 7 and 8, committed before the freeze). No model call. Counts only in what it
returns; per-item rows stay in the git-ignored output folder of disagreements.py.

The system's result for a claim is never right or wrong; it is either **passed** or **sent for review**. Task 38
(method 8.1, audits A02 / F-03): that is the claim's state on the review page, as the run stored it
(judgment.parse_state, written by ledger.parse_state, the function the page uses): "Parsed" = passed; "Parsed,
flagged" or "No reading" = sent for review. A shipment flag counts for a claim only when the page shows it on that
claim. Recall keeps the task-15 definition (final_check.final_tables: a claim is sent when it or its shipment is not
PASSED_CHECKS); the claims the page shows as Parsed although their shipment carries a flag are counted on their own
line.

Against the reference reading of a claim (after the resolution of method 5.3, variant A or B):

  reading agrees, passed            the claim was left alone and needed nothing
  reading agrees, sent for review   a person looks at a claim the reference reads the same way
  reading differs, sent for review  a person looks at a claim the reference reads differently
  reading differs, passed           a SILENT MISREAD: the reading is not the reference's and no person is asked

"Reading agrees" = no G8 condition (final_check.differences). A claim whose reference has an Unclear cell is counted
on its own line (sent for review / passed).

Balance amounts (method 7.4, judged by arithmetic as method 8.2 says): a number whose three preceding words
(disagreements.context) contain one of BALANCE_WORDS. With the resolved reference's code for it:
  adds up     the balance equals the signed sum of the other amounts of the same claim that the reference marks
              COUNTED or CREDIT (tolerance 0.005); "no addable amounts" when there is none (not judged)
  COUNTED     only: does the claim's counted sum equal the balance (total reflects it)
  NOT_TOTAL   adds up: role recognised (stated amount due) and total reflects it; does not add up: the correct result
              is sent for review, passed is a silent misread; no addable amounts: its own line
  UNCLEAR     the correct result is sent for review; passed is a silent misread
A claim without a reading has no counted sum: "total reflects it" is false for it (audit F-02). The balances between
1.03 and 1.07 times the addable sum (an amount plus tax) are counted apart.
"""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal

import final_check as F

CELLS = ("agree_passed", "agree_sent", "differ_sent", "differ_passed")
UNCLEAR_CELLS = ("unclear_sent", "unclear_passed")
CELL_LABEL = {"agree_passed": "Reading agrees, passed", "agree_sent": "Reading agrees, sent for review",
              "differ_sent": "Reading differs, sent for review", "differ_passed": "Reading differs, passed (silent misread)",
              "unclear_sent": "Reference unclear, sent for review", "unclear_passed": "Reference unclear, passed"}
BALANCE_WORDS = re.compile(r"\b(BALANCE|BAL|DUE|OWED|OWING|OWE)\b")
NO_FLAG = "(no flag)"
TOL = Decimal("0.005")
TAX_RATIO = (Decimal("1.03"), Decimal("1.07"))
PAGE_PASSED = "PARSED"


def sent_for_review(e: dict) -> bool:
    """Sent for review = the page does not show the claim as Parsed (method 8.1). A run stored before task 30 has
    no page state; its claims fall back to the routing definition (claim or shipment not PASSED_CHECKS)."""
    if e.get("parse_state") is not None:
        return e["parse_state"] != PAGE_PASSED
    return bool(e["sent"])


def cell(e: dict, ref: dict[str, dict]) -> str:
    sent = sent_for_review(e)
    if any(a["claim"] == "UNCLEAR" for a in ref.values()):
        return "unclear_sent" if sent else "unclear_passed"
    agree = not F.differences(e, ref)
    return ("agree_" if agree else "differ_") + ("sent" if sent else "passed")


def _value(nid: str, raw: str) -> Decimal:
    from agreement import number_value
    return number_value(nid, raw)


def balance_numbers(e: dict) -> list[tuple[str, str]]:
    """(number id, raw) of the balance amounts of one claim: the three words before the number name a balance."""
    from disagreements import context
    out = []
    spans = {n["id"]: n for n in e["result"]["facts"]["number_table"]["numbers"]}
    spans |= {u["id"]: u for u in e["result"]["facts"]["number_table"]["unrecognized"]}
    for _, nid, raw in e["rows"]:
        if BALANCE_WORDS.search(context(e["text"], tuple(spans[nid]["span"]), raw)):
            out.append((nid, raw))
    return out


def addable_sum(ref: dict[str, dict], rows: list, balance_id: str) -> Decimal | None:
    """Signed sum of the other amounts of the claim the reference marks COUNTED or CREDIT; None when there is none."""
    raw = {nid: r for _, nid, r in rows}
    parts = [(-1 if a["claim"] == "CREDIT" else 1) * _value(nid, raw[nid]) for nid, a in ref.items()
             if nid != balance_id and a["claim"] in ("COUNTED", "CREDIT") and nid in raw]
    return sum(parts, Decimal(0)) if parts else None


def total_reflects(e: dict, value: Decimal) -> bool:
    """The claim's counted sum equals the balance; a claim without a reading (sum None) does not (audit F-02)."""
    return e.get("sum") is not None and abs(e["sum"] - value) <= TOL


def balances(ref_all: dict, side: dict, key: dict, fine: dict) -> dict:
    """Method 7.4 as method 8.2 judges it. `ref_all`: the resolved reference (coarse cells); `fine`: item -> number
    -> the resolved reference's own claim code (NOT_TOTAL, UNCLEAR, COUNTED, ...)."""
    rows = Counter()
    by_code = Counter()
    silent_items = set()
    left_out = 0
    for iid, ref in ref_all.items():
        e = side[key[iid]["explanation"]]
        if e.get("table_changed"):                # task 49 (method section 12): claim level only, no per-number test
            left_out += 1
            continue
        sent = sent_for_review(e)
        for nid, raw in balance_numbers(e):
            code = (fine.get(iid) or {}).get(nid) or "NO_ANSWER"
            by_code[code] += 1
            v = _value(nid, raw)
            s = addable_sum(ref, e["rows"], nid)
            adds_up = s is not None and abs(s - v) <= TOL
            if s is not None and s > 0 and TAX_RATIO[0] <= v / s <= TAX_RATIO[1]:
                rows["ratio_1_03_1_07"] += 1
                rows[f"ratio_1_03_1_07_{'sent' if sent else 'passed'}"] += 1
            if s is None:
                rows["no_addable"] += 1
                rows[f"no_addable_{code}"] += 1
            if code == "COUNTED":
                rows["counted"] += 1
                rows["counted_role_recognised"] += e.get("stated_amount_due_id") == nid
                rows["counted_total_reflects_it"] += total_reflects(e, v)
            elif code == "NOT_TOTAL":
                rows["not_total"] += 1
                if s is None:
                    rows["not_total_no_addable"] += 1
                    rows["not_total_no_addable_sent"] += sent
                elif adds_up:
                    rows["not_total_adds_up"] += 1
                    rows["not_total_role_recognised"] += e.get("stated_amount_due_id") == nid
                    rows["not_total_total_reflects_it"] += total_reflects(e, v)
                else:
                    rows["not_total_not_adding_up"] += 1
                    rows["not_total_not_adding_up_sent"] += sent
                    if not sent:
                        rows["not_total_not_adding_up_passed"] += 1
                        silent_items.add(iid)
            elif code == "UNCLEAR":
                rows["does_not_add_up"] += 1
                rows["does_not_add_up_sent"] += sent
                if not sent:
                    rows["does_not_add_up_passed_silent"] += 1
                    silent_items.add(iid)
    return {"balance_amounts": sum(by_code.values()), "by_reference_code": dict(sorted(by_code.items())),
            "no_addable_amounts": {"n": rows["no_addable"],
                                   "by_reference_code": {k: rows[f"no_addable_{k}"] for k in sorted(by_code)
                                                         if rows[f"no_addable_{k}"]}},
            "counted": {"n": rows["counted"], "role_recognised": rows["counted_role_recognised"],
                        "total_reflects_it": rows["counted_total_reflects_it"]},
            "not_total": {"n": rows["not_total"],
                          "adds_up": {"n": rows["not_total_adds_up"], "role_recognised": rows["not_total_role_recognised"],
                                      "total_reflects_it": rows["not_total_total_reflects_it"]},
                          "does_not_add_up": {"n": rows["not_total_not_adding_up"],
                                              "sent_for_review": rows["not_total_not_adding_up_sent"],
                                              "passed_silent_misread": rows["not_total_not_adding_up_passed"]},
                          "no_addable_amounts": {"n": rows["not_total_no_addable"],
                                                 "sent_for_review": rows["not_total_no_addable_sent"]}},
            "unclear": {"n": rows["does_not_add_up"], "sent_for_review": rows["does_not_add_up_sent"],
                        "passed_silent_misread": rows["does_not_add_up_passed_silent"]},
            "ratio_1_03_to_1_07": {"n": rows["ratio_1_03_1_07"], "sent_for_review": rows["ratio_1_03_1_07_sent"],
                                   "passed": rows["ratio_1_03_1_07_passed"]},
            "claims_left_out_table_changed_by_spaced_step": left_out,
            "_silent_items": sorted(silent_items)}


def outcome_table(ref_all: dict, side: dict, key: dict, fine: dict) -> dict:
    """The four cells (and the unclear line) for one group and one reference variant, overall, by review type and by
    the model of the final reading; the claims the page shows as Parsed while their shipment carries a flag; the
    balance table; the silent misreads (four-cell and balance) as one count of claims."""
    from freight_lineitems.flag_types import TYPES
    label = {t: v["label"] for t, v in TYPES.items()} | {NO_FLAG: NO_FLAG}
    cells, by_type, by_model = Counter(), {}, {}
    silent = set()
    parsed_ship_flagged = 0
    for iid, ref in ref_all.items():
        e = side[key[iid]["explanation"]]
        c = cell(e, ref)
        cells[c] += 1
        if c == "differ_passed":
            silent.add(iid)
        parsed_ship_flagged += e.get("parse_state") == PAGE_PASSED and bool(e["sent"])
        for t in sorted(e.get("review_types") or {NO_FLAG}):
            by_type.setdefault(label.get(t, t), Counter())[c] += 1
        by_model.setdefault(e.get("reading_model") or "(no model called)", Counter())[c] += 1
    bal = balances(ref_all, side, key, fine)
    from_balance = set(bal.pop("_silent_items"))
    order = list(CELLS) + list(UNCLEAR_CELLS)
    as_dict = lambda c: {k: c.get(k, 0) for k in order}  # noqa: E731
    return {"claims": len(ref_all), "cells": as_dict(cells),
            "by_review_type": {k: as_dict(v) for k, v in sorted(by_type.items())},
            "by_reading_model": {k: as_dict(v) for k, v in sorted(by_model.items())}, "balance": bal,
            "parsed_on_page_but_shipment_flagged": parsed_ship_flagged,
            "silent_misreads": {"claims": len(silent | from_balance), "reading_differs_passed": cells["differ_passed"],
                                "balance_not_total_does_not_add_up_passed": bal["not_total"]["does_not_add_up"]["passed_silent_misread"],
                                "balance_unclear_passed": bal["unclear"]["passed_silent_misread"]}}


def _cells_row(name: str, v: dict) -> str:
    return f"| {name} | " + " | ".join(str(v[x]) for x in order_cells()) + " |"


def order_cells() -> tuple[str, ...]:
    return ("agree_passed", "agree_sent", "differ_sent", "differ_passed", "unclear_sent", "unclear_passed")


def outcome_md(name: str, t: dict) -> list[str]:
    """Markdown lines of the outcome part of one group and variant (counts only): the four cells, the extra line, by
    flag type, by model (when more than one), the balance amounts."""
    c = t["cells"]
    head = ("| | Agrees, passed | Agrees, sent for review | Differs, sent for review | Differs, passed (silent misread) "
            "| Unclear, sent for review | Unclear, passed |")
    md = ["| | Passed | Sent for review |", "|---|---|---|",
          f"| Reading agrees | {c['agree_passed']} | {c['agree_sent']} |",
          f"| Reading differs | **{c['differ_passed']}** (silent misread) | {c['differ_sent']} |",
          f"| Reference unclear | {c['unclear_passed']} | {c['unclear_sent']} |", "",
          f"Claims the page shows as Parsed while their shipment carries a flag: {t['parsed_on_page_but_shipment_flagged']}.",
          "", "By flag type (a claim with several types is counted under each; claims with no flag under (no flag)):", "",
          head, "|---|---|---|---|---|---|---|"]
    md += [_cells_row(k, v) for k, v in t["by_review_type"].items()]
    if len(t["by_reading_model"]) > 1:
        md += ["", "By the model of the final reading:", "", head.replace("| |", "| Model |", 1), "|---|---|---|---|---|---|---|"]
        md += [_cells_row(k, v) for k, v in t["by_reading_model"].items()]
    b = t["balance"]
    nt = b["not_total"]
    md += ["", f"Balance amounts: {b['balance_amounts']} (by the reference's code: "
           + (", ".join(f"{k} {v}" for k, v in b["by_reference_code"].items()) or "none") + ").", "",
           "| Balance amounts | Count | Result |", "|---|---|---|",
           f"| Marked COUNTED | {b['counted']['n']} | the claim's counted sum equals the balance: "
           f"{b['counted']['total_reflects_it']}; stated amount due recognised: {b['counted']['role_recognised']} |",
           f"| Marked NOT_TOTAL, adds up | {nt['adds_up']['n']} | the claim's counted sum equals the balance: "
           f"{nt['adds_up']['total_reflects_it']}; stated amount due recognised: {nt['adds_up']['role_recognised']} |",
           f"| Marked NOT_TOTAL, does not add up | {nt['does_not_add_up']['n']} | sent for review "
           f"{nt['does_not_add_up']['sent_for_review']}; passed (silent misread) {nt['does_not_add_up']['passed_silent_misread']} |",
           f"| Marked NOT_TOTAL, no addable amounts | {nt['no_addable_amounts']['n']} | not judged; sent for review "
           f"{nt['no_addable_amounts']['sent_for_review']} |",
           f"| Marked UNCLEAR | {b['unclear']['n']} | sent for review {b['unclear']['sent_for_review']}; passed (silent "
           f"misread) {b['unclear']['passed_silent_misread']} |",
           f"| No addable amounts (any code) | {b['no_addable_amounts']['n']} | not judged by arithmetic |",
           f"| 1.03 to 1.07 times the addable amounts (amount plus tax) | {b['ratio_1_03_to_1_07']['n']} | sent for review "
           f"{b['ratio_1_03_to_1_07']['sent_for_review']}; passed {b['ratio_1_03_to_1_07']['passed']} |", ""]
    if b.get("claims_left_out_table_changed_by_spaced_step"):
        md += [f"Claims left out of the balance table because the spaced-number step rebuilt their number table "
               f"(compared at claim level, method section 12): {b['claims_left_out_table_changed_by_spaced_step']}.", ""]
    return md
