"""Task 53 (post-test fix, docs/eval/post_val_fix_rules.en.md): send an uncertain category to a person.

Two rules, each behind a switch in config/rules.yaml (`category_review`). Both look only at the accepted reading and
the configuration, and both only add a flag: no reading, amount or category is changed.

- R-a `ITEM.CODE.MAPPING_UNCONFIRMED`: a counted amount carries a code whose relation in config/charge_map.yaml is
  APPROX, ONE_TO_MANY, EXTENSION or TOP_LEVEL (its client name is not confirmed), or a code missing from the map.
- R-b `ITEM.CODE.OUTSIDE_EXAMPLES`: the charge name the reading cites for a counted amount (the line item's
  `raw_charge_label`), normalized, contains none of the code's example wordings (`phrasings` of config/taxonomy.yaml),
  normalized; or it cites no charge name at all. The phrasings are read in one direction only: no match sends the
  amount to a person; a match sets nothing. They never choose or change a category (the rules file, section 2).

Left out of both: `OTHER` (it already raises ITEM.CODE.OTHER) and every code of category PENDING (meaning pending
confirmation: the class waits for one definition from the client and is not sent one by one).

`review_diagnostics` is the pure function (everything it needs is passed in), so a replay of stored readings can
call it with any configuration; `diagnostics_for` reads the configuration of this checkout.
"""

from __future__ import annotations

import re

from freight_lineitems.schemas import Diagnostic

UNCONFIRMED = "ITEM.CODE.MAPPING_UNCONFIRMED"
OUTSIDE = "ITEM.CODE.OUTSIDE_EXAMPLES"
CODES = (UNCONFIRMED, OUTSIDE)
UNCONFIRMED_RELATIONS = frozenset({"APPROX", "ONE_TO_MANY", "EXTENSION", "TOP_LEVEL"})
SWITCHES = {"unconfirmed_mapping": UNCONFIRMED, "outside_examples": OUTSIDE}
_NON_ALNUM = re.compile(r"[^A-Z0-9]+")


def normalize(s: str | None) -> str:
    """Upper case; every run of characters other than A-Z and 0-9 becomes one space; trimmed."""
    return _NON_ALNUM.sub(" ", (s or "").upper()).strip()


def contains_words(label: str, phrase: str) -> bool:
    """True when the normalized `phrase` equals the normalized `label` or appears in it as a run of whole words."""
    lab, ph = normalize(label), normalize(phrase)
    return bool(ph) and f" {ph} " in f" {lab} "


def left_out(code: str, category_of: dict[str, str]) -> bool:
    """OTHER (already flagged by ITEM.CODE.OTHER) and PENDING codes (not sent one by one) raise neither rule."""
    return code == "OTHER" or category_of.get(code) == "PENDING" or code.startswith("PENDING.")


def review_diagnostics(reading: dict | None, *, switches: dict[str, bool], relations: dict[str, str],
                       phrasings: dict[str, list[str]], category_of: dict[str, str]) -> list[Diagnostic]:
    """The R-a / R-b findings on one accepted reading (a `submit_line_items` dict).

    switches: {"unconfirmed_mapping": bool, "outside_examples": bool}; relations: code -> charge_map relation;
    phrasings: code -> example wordings; category_of: code -> taxonomy category. Returns one Diagnostic per line item
    and rule (path `line_items/<k>`, step "4"); empty when both switches are off or there is no reading."""
    if not reading or not any(switches.get(k) for k in SWITCHES):
        return []
    by_id = {n.get("id"): n for n in reading.get("numbers") or []}
    out: list[Diagnostic] = []
    for k, li in enumerate(reading.get("line_items") or []):
        ref = li.get("amount_ref")
        num = by_id.get(ref) if ref else None
        if num is None:
            continue
        codes = [c for c in num.get("charge_codes") or [] if not left_out(c, category_of)]
        label = li.get("raw_charge_label")
        path = f"line_items/{k}"
        if switches.get("unconfirmed_mapping"):
            bad = [c for c in codes if relations.get(c) is None or relations[c] in UNCONFIRMED_RELATIONS]
            if bad:
                rel = [relations.get(c) or "NOT_IN_MAP" for c in bad]
                out.append(Diagnostic(code=UNCONFIRMED, path=path, step="4", evidence={
                    "amount_ref": ref, "code": " + ".join(bad), "relation": " + ".join(rel),
                    "note": "; ".join(f"{c}: {r}" for c, r in zip(bad, rel))}))
        if switches.get("outside_examples"):
            bad = [c for c in codes if not normalize(label)
                   or not any(contains_words(label, p) for p in phrasings.get(c) or [])]
            if bad:
                shown = label if normalize(label) else "no charge name cited"
                out.append(Diagnostic(code=OUTSIDE, path=path, step="4", evidence={
                    "amount_ref": ref, "code": " + ".join(bad), "label": shown,
                    "note": f"{' + '.join(bad)}; charge name: {shown}"}))
    return out


def configured_switches(rules: dict) -> dict[str, bool]:
    """The `category_review` switches of a rules.yaml; a missing section or key is off. Anything but true/false
    raises ValueError."""
    sec = rules.get("category_review") or {}
    out = {}
    for k in SWITCHES:
        v = sec.get(k, False)
        if not isinstance(v, bool):
            raise ValueError(f"rules.yaml category_review.{k} must be true or false, not {v!r}")
        out[k] = v
    return out


def diagnostics_for(reading: dict | None) -> list[Diagnostic]:
    """review_diagnostics with this checkout's configuration (rules.yaml switches, charge map, taxonomy)."""
    from freight_lineitems.charge_map import charge_map
    from freight_lineitems.config import CODES as TAXONOMY, RULES
    sw = configured_switches(RULES)
    if not any(sw.values()):
        return []
    return review_diagnostics(
        reading, switches=sw,
        relations={c: e["relation"] for c, e in charge_map()["codes"].items()},
        phrasings={c: list(v.get("phrasings") or []) for c, v in TAXONOMY.items()},
        category_of={c: v["category"] for c, v in TAXONOMY.items()})
