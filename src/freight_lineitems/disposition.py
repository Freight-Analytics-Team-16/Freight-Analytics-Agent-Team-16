"""Flags and the recommendation (R1a). Everything is read from rules.yaml; the model has no say here.

Order (decision 2.3): anything that needs a person -> HUMAN_REVIEW; else anything returnable -> RETURN_SUGGESTED;
else PASSED_CHECKS. Every record goes to a reviewer whatever the recommendation; the system takes no action
(decision 2.2). A return draft is text for the reviewer to use or edit; nothing is sent.
"""

from __future__ import annotations

from collections import defaultdict

from freight_lineitems.config import RULES
from freight_lineitems.flag_types import review_fields
from freight_lineitems.schemas import Diagnostic

FLAG_RULES: dict = RULES["flags"]
REVIEW_GROUPS: dict[str, list[str]] = RULES.get("review_groups", {})
GROUP_OF = {c: g for g, cs in REVIEW_GROUPS.items() for c in cs}
GROUP_RANK = {g: i for i, g in enumerate(REVIEW_GROUPS)}
RECOMMENDATIONS = {"HUMAN_REVIEW": "\u5efa\u8bae\u4eba\u5de5\u5ba1\u6838", "RETURN_SUGGESTED": "\u5efa\u8bae\u9000\u56de\u627f\u8fd0\u5546", "PASSED_CHECKS": "\u89e3\u6790\u901a\u8fc7\u68c0\u67e5"}


def flags_from(diags: list[Diagnostic]) -> list[dict]:
    """Group diagnostics by code. A code missing from rules.yaml becomes an `attention` flag marked unconfigured,
    so a forgotten rule is visible instead of silently ignored. Task 28: every flag also carries `review_type`,
    `reason` and `targets` (flag_types.review_fields, config/flag_types.yaml); they are display only and change
    neither the severity nor the recommendation."""
    groups: dict[str, list[Diagnostic]] = defaultdict(list)
    for d in diags:
        groups[d.code].append(d)
    out = []
    for code, ds in groups.items():
        cfg = FLAG_RULES.get(code)
        out.append({
            "code": code,
            "severity": cfg["severity"] if cfg else "attention",
            "unconfigured": cfg is None,
            "origin": "MODEL_REPORTED" if any(d.origin == "MODEL_REPORTED" for d in ds) else "CODE_RULE",
            "paths": sorted({d.path for d in ds}),
            "evidence": [d.evidence for d in ds],
            "points_to": next((d.evidence.get("points_to_record_id") for d in ds if d.evidence.get("points_to_record_id")), None),
            "review_group": GROUP_OF.get(code),
        })
    present = set(groups)
    for f in out:   # rules.yaml `subsumption`: implied by a code-decided fact on the same record -> shown as info
        by = [c for c in RULES.get("subsumption", {}).get(f["code"], []) if c in present]
        if by and f["severity"] != "info":
            f["severity_before_subsumption"], f["severity"], f["subsumed_by"] = f["severity"], "info", by
    for f in out:   # task 28: after subsumption, so a flag lowered to info carries no review type
        f |= review_fields(f["code"], f["severity"], groups[f["code"]])
    order = {"attention": 0, "return": 1, "info": 2}
    # task 14 C6: within a severity, internal inconsistencies first, then unclear wording, then the rest
    return sorted(out, key=lambda f: (order[f["severity"]], GROUP_RANK.get(f["review_group"], len(GROUP_RANK)), f["code"]))


def recommend(flags: list[dict]) -> dict:
    attention = [f["code"] for f in flags if f["severity"] == "attention"]
    ret = [f["code"] for f in flags if f["severity"] == "return"]
    if attention:
        rec, decisive = "HUMAN_REVIEW", attention
    elif ret:
        rec, decisive = "RETURN_SUGGESTED", ret
    else:
        rec, decisive = "PASSED_CHECKS", []
    draft = None
    if ret:   # the draft is prepared whenever a returnable issue exists; the reviewer decides whether to use it
        draft = {"issues": ret, "requested_changes": [FLAG_RULES[c]["carrier_fix"] for c in ret if FLAG_RULES[c].get("carrier_fix")],
                 "sent": False}
    return {"recommendation": rec, "recommendation_zh": RECOMMENDATIONS[rec], "decisive_flags": decisive,
            "return_draft": draft, "rules_version": RULES["version"]}
