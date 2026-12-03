"""The words people see (task 30 section 1): one loader for config/review_terms.yaml, plus the charge display names.

Every page and output takes its labels and definitions from here, so the repository holds one copy of each word:
review_terms.yaml (handling, reasons, ledger actions and triggers, What it is, flag types, review states, the six
charge-map relations), config/taxonomy.yaml (our definition of each charge code) and config/charge_map.yaml (the name
on the client's accessorial list and the relation). Display only: nothing here changes a reading, a rule or a total.
"""

from __future__ import annotations

from functools import lru_cache

import yaml

from freight_lineitems.charge_map import charge_map, entry
from freight_lineitems.config import CONFIG_DIR, ROOT, TAXONOMY

TERMS: dict = yaml.safe_load((CONFIG_DIR / "review_terms.yaml").read_text())
KINDS: dict = TERMS["kinds"]
HANDLING: dict = TERMS["handling"]
REASONS: dict = TERMS["reasons"]
ACTIONS: dict = TERMS["actions"]
TRIGGERS: dict = TERMS["void_triggers"]
RELATIONS: dict = TERMS["relations"]
FLAG_TYPES: dict = TERMS["flag_types"]
PROCESSED, CONTEXT = "PROCESSED", "CONTEXT"
PROCESS, VOID = "PROCESS", "VOID"
STATED_DUE_KIND = "STATED_AMOUNT_DUE"
READING_KINDS = tuple(k for k, v in KINDS.items() if not v.get("display_only"))   # what the parser can write
MONEY_KINDS = frozenset(k for k, v in KINDS.items() if v["money"])
PARSER_REASONS = tuple(k for k, v in REASONS.items() if v.get("parser", True))
CHARGE_CODES: tuple[str, ...] = tuple(TAXONOMY["codes"])
# task 30 section 2 (c): the client's answers from the confirmation page (git-ignored: the client's own words),
# written by scratch/client/import_feedback.py and read by the dictionary page
FEEDBACK_PATH = ROOT / "data" / "interim" / "client_feedback" / "feedback.json"
ASSUMPTION_RELATIONS = tuple(k for k, v in RELATIONS.items() if v["assumption"])
# task 31 section 1: definitions written for people, overriding taxonomy.yaml (written for the model) code by code
CHARGE_DEFINITIONS: dict = dict(TERMS.get("charge_definitions") or {})


def charge_definition(code: str) -> str:
    """The definition a person reads for a charge code: review_terms.yaml `charge_definitions` when it lists the code,
    else the config/taxonomy.yaml definition ('' when that has none). The model never sees this text."""
    return CHARGE_DEFINITIONS.get(code) or TAXONOMY["codes"][code].get("definition", "")


def handling_of(reason: str) -> str:
    """The handling (PROCESSED or CONTEXT) a reason key sits under."""
    return REASONS[reason]["handling"]


def reason_text(reason: str) -> str:
    """'<handling label>: <reason label>' text of a reason (used in the log and the ledger)."""
    return f"{HANDLING[handling_of(reason)]['label']}: {REASONS[reason]['label']}"


@lru_cache(maxsize=None)
def charge_info(code: str) -> dict:
    """What the page shows for one internal charge code: the display name (charge_map `client_name`) and, for the
    hover text, our definition (`charge_definition`), the names on the client's list (`client_names`), the relation and its
    plain sentence, and the internal code. Unknown codes raise KeyError (every taxonomy code has a charge_map entry)."""
    e = entry(code)
    rel = e["relation"]
    return {"code": code, "name": e["client_name"], "definition": charge_definition(code),
            "ppg_names": list(e.get("client_names") or []), "parent": e.get("parent"), "relation": rel,
            "relation_label": RELATIONS[rel]["label"], "relation_text": RELATIONS[rel]["definition"],
            "assumption": RELATIONS[rel]["assumption"], "category": TAXONOMY["codes"][code]["category"]}


def charge_name(codes) -> str:
    """Display name of an amount's charge codes ('' when none). Several codes are joined with ' + '."""
    if isinstance(codes, str):
        codes = [c for c in codes.split(", ") if c]
    return " + ".join(charge_info(c)["name"] for c in codes or [])


def charge_hover(codes) -> str:
    """Hover text of a Charge cell: definition, client names, relation in words, internal code; one paragraph a code."""
    if isinstance(codes, str):
        codes = [c for c in codes.split(", ") if c]
    out = []
    for c in codes or []:
        i = charge_info(c)
        ppg = "; ".join(i["ppg_names"]) if i["ppg_names"] else "none"
        out.append(f"{i['definition'].rstrip('.')}. On the client's list: {ppg}. {i['relation_text']} Internal code: {c}.")
    return "\n".join(out)


def all_charges() -> list[dict]:
    """Every charge code in taxonomy order, with its display fields."""
    assert set(charge_map()["codes"]) == set(CHARGE_CODES), "charge_map.yaml and taxonomy.yaml list different codes"
    return [charge_info(c) for c in CHARGE_CODES]


def client_feedback(path=None) -> dict:
    """The recorded client answers {item id: {status, comment, date, source}}; {} when no file exists or it cannot be
    read (the dictionary then shows every item as not confirmed yet)."""
    import json
    p = path or FEEDBACK_PATH
    try:
        return dict(json.loads(p.read_text()).get("items") or {})
    except (OSError, ValueError, AttributeError):
        return {}
