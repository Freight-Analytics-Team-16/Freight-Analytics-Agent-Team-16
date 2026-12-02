"""Task 38 (audits A10 / F-09): the final table of the independent check, as docs/eval/final_check_method.md sections
4, 7 and 8 ask, item by item. Input: the result dict of `disagreements.py final` (final_tables.json). Output:
Markdown, counts only (may be copied into a tracked report).

Order: silent misreads first, every group and variant; the claims whose number table the spaced-number step rebuilt
(task 49, method section 12: claim level); then each group (sonnet first: the system as frozen, compared
with the targets; local and hybrid beside it as a comparison), each variant A and B, with the four cells, the claims
the page shows as Parsed while their shipment carries a flag, by flag type, by model, the balance amounts, and the
full metrics (recall with its positives and Wilson interval, FOR, precision, met or not met, no conclusion below 20
positives); then the disagreements by group, and the limits the method requires. Words of the review page only:
claim, passed, sent for review, New total.
"""

from __future__ import annotations

MIN_POSITIVES = 20          # method 4: no conclusion from a group with fewer than 20 positives
GROUP_ORDER = ("sonnet", "local", "hybrid")
GROUP_NAME = {"sonnet": "sonnet (Sonnet only; the system as frozen, compared with the targets)",
              "local": "local (local model only; a comparison, its met or not met has no consequence)",
              "hybrid": "hybrid (local model first, Model unsure and No reading claims, and spaced digits it left "
                        "undecided or unclassified, read again by Sonnet; a comparison, its met or not met has no "
                        "consequence)"}
VARIANT_NAME = {"A": "variant A (reference as resolved)", "B": "variant B (open definitions taken the system's way)"}


def pct(v) -> str:
    return "N/A" if v is None else f"{v}%"


def ci(c) -> str:
    return "N/A" if not c else f"[{c[0]:.1f}%, {c[1]:.1f}%]"


def targets(r: dict) -> list[str]:
    """Method 4 and card V7: recall >= 95% and FOR <= 2% (hard), precision >= 60% (soft); no conclusion with fewer
    than 20 positives; N/A with a zero denominator."""
    pos = r["recall"]["positives"]
    if pos < MIN_POSITIVES:
        return [f"Targets: **no conclusion** ({pos} positives, fewer than {MIN_POSITIVES}; method 4)."]
    met = lambda ok, n: "N/A" if not n else ("met" if ok else "not met")  # noqa: E731
    return [f"Targets (card V7): recall >= 95% (hard): {met(r['recall_ge_95'], pos)}; FOR <= 2% (hard): "
            f"{met(r['FOR_le_2'], r['FOR']['n'])}; precision >= 60% (soft): {met(r['precision_ge_60'], r['precision']['n'])}."]


def metrics_md(t: dict) -> list[str]:
    r = t["routing"]
    sh = t["shipment_new_total_equal"]
    num = t["numbers"]
    ex = sh.get("excluded") or {}
    return [
        "| Metric | Value |", "|---|---|",
        f"| Claims | {t['claims']} |",
        f"| Routing TP / FP / FN / TN (task-15 positives G1 to G8; sent = the claim or its shipment carries a flag) | "
        f"{r['TP']} / {r['FP']} / {r['FN']} / {r['TN']} |",
        f"| Recall | {pct(r['recall']['value'])} ({r['recall']['positives']} positives; 95% Wilson {ci(r['recall']['ci95'])}) |",
        f"| FOR (missed among passed) | {pct(r['FOR']['value'])} (n {r['FOR']['n']}; 95% Wilson {ci(r['FOR']['ci95'])}) |",
        f"| Precision | {pct(r['precision']['value'])} (n {r['precision']['n']}; 95% Wilson {ci(r['precision']['ci95'])}) |",
        f"| Claims whose counted sum equals the reference's | {t['reading_sum_equal']['k']} / {t['reading_sum_equal']['n']} "
        f"(95% Wilson {ci(t['reading_sum_equal']['ci95'])}) |",
        f"| Claims whose number table the spaced-number step rebuilt (claim level only; left out of the numbers "
        f"agreeing) | {(t.get('table_changed_by_spaced_step') or {}).get('claims', 0)} |",
        f"| Numbers agreeing: money / counted, not counted or credit / category | {pct(num['money']['percent'])} / "
        f"{pct(num['claim_where_reference_is_money']['percent'])} / {pct(num['category_where_both_count']['percent'])} |",
        f"| Shipments whose New total equals the New total of the reference readings | {sh['k']} / {sh['n']} "
        f"(95% Wilson {ci(sh['ci95'])}); left out: " + (", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(ex.items()))
                                                       or "none") + " |",
        f"| Claims whose reading differs from the reference | {t['claims_differing']} |", ""] + targets(r) + [""]


def silent_table(res: dict) -> list[str]:
    md = ["## Silent misreads (reported first)", "",
          "A silent misread: the claim is passed (the page shows it as Parsed) and its reading is not the reference's, "
          "or a balance the reference marks Unclear, or marks NOT_TOTAL while the amounts do not add up to it, is "
          "passed. Each claim is counted once.", "",
          "| Group | Variant | Claims | Silent misreads (claims) | Reading differs, passed | Balance NOT_TOTAL not "
          "adding up, passed | Balance Unclear, passed |", "|---|---|---|---|---|---|---|"]
    for g in _groups(res):
        for v, x in res["group_results"][g]["variants"].items():
            s = x["outcomes"]["silent_misreads"]
            md.append(f"| {g} | {v} | {x['outcomes']['claims']} | **{s['claims']}** | {s['reading_differs_passed']} | "
                      f"{s['balance_not_total_does_not_add_up_passed']} | {s['balance_unclear_passed']} |")
    return md + [""]


def spaced_table(res: dict) -> list[str]:
    """Task 49 (audits F01 / E-01, method section 12): per group and variant, the claims whose number table the
    spaced-number step rebuilt, compared at claim level."""
    md = ["## Claims whose number table the spaced-number step rebuilt (claim level, method section 12)", "",
          "For these claims the run's number table is not the one the reference was annotated on, so they are not "
          "compared number by number: the counted sum against the reference's, and whether the claim was sent for "
          "review. A silent misread here: the sum differs and the claim is passed (counted in the silent misreads "
          "above). Each group and half decides which of its claims belong here.", "",
          "| Group | Variant | Claims | Sum equal | Sum differs, sent for review | Sum differs, passed (silent misread) "
          "| Reference unclear | Sent for review |", "|---|---|---|---|---|---|---|---|"]
    for g in _groups(res):
        for v, x in res["group_results"][g]["variants"].items():
            t = x["tables"].get("table_changed_by_spaced_step") or {}
            md.append(f"| {g} | {v} | {t.get('claims', 0)} | {t.get('sum_equal', 0)} | {t.get('sum_differs_sent', 0)} | "
                      f"**{t.get('silent_misread', 0)}** | {t.get('reference_unclear', 0)} | {t.get('sent_for_review', 0)} |")
    return md + [""]


def _groups(res: dict) -> list[str]:
    have = list((res.get("group_results") or {}).keys())
    return [g for g in GROUP_ORDER if g in have] + [g for g in have if g not in GROUP_ORDER]


def limits_md(res: dict) -> list[str]:
    ce = res["codex_error_when_confident"]
    return ["## Limits (method sections 4, 5.2, 6, 7, 8)", "",
            f"- The result holds against an {res['reference_wording']}.",
            "- A claim that the system and the external annotator both read wrongly in the same way, and that the "
            "team member's random sample did not catch, is invisible to this check. Every agreement and every "
            "accuracy above is therefore an **upper bound**. The only estimate of that hidden error is the error rate "
            f"of the external annotator when confident (random sample): {ce['items']['k']}/{ce['items']['n']} items "
            f"(95% Wilson {ci(ce['items']['ci95_percent'])}), {ce['numbers']['k']}/{ce['numbers']['n']} numbers.",
            "- The shipment New total comparison is computed by our own roll-up code from reference readings built "
            "from the reference and the number table only (charges compared at category level); it is not independent "
            "of the roll-up rules.",
            "- Only the sonnet group is the system as frozen and is compared with the targets; the local and hybrid "
            "groups are a comparison on the same claims and the same reference. The groups are never merged into "
            "one number.",
            "- Every recall is given with its number of positives and its interval; no conclusion is drawn from a "
            f"group with fewer than {MIN_POSITIVES} positives.",
            "- Deviations recorded before the run: method section 6 (a to e) and the corrections of section 8.",
            "- The system never decides whether a charge should be paid; nothing here measures that.", ""]


def render(res: dict) -> str:
    import outcomes as O
    md = ["# Independent check: final tables (counts only)", "", f"Reference: {res['reference_wording']}.", ""]
    if res.get("group_results"):
        md += silent_table(res)
        md += spaced_table(res)
        for g in _groups(res):
            md += [f"## Group {GROUP_NAME.get(g, g)}", "", f"Runs: {', '.join(res['group_results'][g]['runs'])}.", ""]
            for v, x in res["group_results"][g]["variants"].items():
                o = x["outcomes"]
                md += [f"### {g}, {VARIANT_NAME[v]}", "",
                       f"Silent misreads: **{o['silent_misreads']['claims']}** claims.", ""]
                md += O.outcome_md(g, o)
                md += metrics_md(x["tables"])
    else:
        md += ["## The runs given (--run), by variant", ""]
        for v in ("A", "B"):
            if res.get(f"variant_{v}"):
                md += [f"### {VARIANT_NAME[v]}", ""] + metrics_md(res[f"variant_{v}"])
    md += ["## Disagreements by group (before resolution)", "",
           f"{res['before_resolution']['claims_differing']} of {res['before_resolution']['claims']} claims differed "
           "from the reference before the resolution.", "",
           "| Group | Condition | System | Reference | Items | Numbers | Class | Guide settles | Resolution |",
           "|---|---|---|---|---|---|---|---|---|"]
    md += [f"| {g['group_id']} | {g['condition']} | {g['system_value']} | {g['reference_value']} | {g['items']} | "
           f"{g['numbers']} | {g['class']} | {g['guideline_settles']} | {g['resolution']} |" for g in res["groups"]]
    md += ["", "Per class: " + (", ".join(f"{k} {v['groups']} groups / {v['items']} items"
                                          for k, v in res["per_class"].items()) or "none"), ""]
    if res["open_definitions"]:
        md += ["Definitions the client must confirm (both ways reported, variant B): " + ", ".join(res["open_definitions"]), ""]
    md += limits_md(res)
    return "\n".join(md)
