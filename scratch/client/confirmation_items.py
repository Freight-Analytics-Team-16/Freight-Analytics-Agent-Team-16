"""Task 30 section 2: the items of the client confirmation page, in page order, built from the configuration only.

Sources: the three rule questions of docs/client/meeting_2026-11-29/agenda_and_rule_questions.md (text and options
taken from that file, not rewritten), config/charge_map.yaml and config/taxonomy.yaml (37 charge categories), and
config/review_terms.yaml (What it is, Handling, Reason, the processing actions, the six flag types). The only number
from data is how many amounts of the development run carry each charge code (a count; no text, no amount).

Every item has a stable id (`rule:A`, `charge:<code>`, `kind:<key>`, `handling:<key>`, `reason:<key>`,
`action:<key>`, `entry_state:<key>`, `flag_type:<key>`); the HTML page, the Excel file and the import script all use these ids.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from pathlib import Path

from freight_lineitems import terms as T

ROOT = Path(__file__).resolve().parents[2]
AGENDA = ROOT / "docs" / "client" / "meeting_2026-11-29" / "agenda_and_rule_questions.md"
CHOICES = T.TERMS["confirmation_choices"]          # CORRECT / NEEDS_CHANGE / NOT_SURE -> label
PAGE_ID = "ppg-definitions-confirmation"
VERSION = f"{T.TERMS['version']}+{T.charge_map()['version']}+{T.TAXONOMY['version']}"
INTRO = ("This page lists the rules and the words our system uses for carrier claims about freight invoice "
         "changes. For each item, choose Correct, Needs change or Not sure, and add a comment if you like. For the "
         "three rule questions, choose the answer that fits the client. Every item is optional: skip anything you cannot or "
         "do not want to answer. Your answers stay in this browser until you send them. When you are done, use "
         "\"Download my answers\" at the bottom and email us the file, or use \"Copy as text\" and paste it into an "
         "email.")
SECTIONS = {"rule": "Rule questions", "charge": "Charge categories", "kind": "What it is",
            "handling": "Handling", "reason": "Reason", "action": "Processing actions", "entry_state": "Proposed or decided",
            "flag_type": "Flag types", "total": "Totals and suggestions"}


def rule_questions(path: Path = AGENDA) -> list[dict]:
    """Questions A, B, C of the agenda: title, the question, what we do today, what is affected, and the answer
    table (first column = the options). Raises ValueError if the agenda no longer has three questions."""
    text = path.read_text()
    out = []
    for m in re.finditer(r"^## Question ([A-Z])\. (.+?)\n(.*?)(?=^## |^---|\Z)", text, re.S | re.M):
        letter, title, body = m.group(1), m.group(2).strip(), m.group(3)

        def para(label: str) -> str:
            p = re.search(r"\*\*" + re.escape(label) + r"\*\*\s*(.+?)(?:\n\s*\n|\Z)", body, re.S)
            return " ".join(p.group(1).split()) if p else ""

        rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in body.splitlines()
                if ln.strip().startswith("|")]
        header, data = rows[0], [r for r in rows[2:]]
        out.append({"id": f"rule:{letter}", "section": "rule", "letter": letter,
                    "label": f"Question {letter}. {title}", "question": para("The question."),
                    "today": para("What we do today."), "affected": para("Affected in the development data."),
                    "table_header": header, "table": data, "options": [r[0] for r in data]})
    if [q["letter"] for q in out] != ["A", "B", "C"]:
        raise ValueError(f"expected questions A, B, C in {path}, found {[q['letter'] for q in out]}")
    return out


def dev_counts(db: Path | None) -> dict[str, int]:
    """Per charge code, how many money amounts of the stored dev run's final readings carry it (any handling).
    Opens the run database read-only; returns {} when no database is given."""
    if db is None:
        return {}
    import json
    from freight_lineitems.claim import judgments
    con = sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro", uri=True)
    n: Counter = Counter()
    q = """SELECT pa.raw_submission FROM parse_run pr JOIN parse_attempt pa ON pa.attempt_id = pr.final_attempt_id
           WHERE pa.raw_submission IS NOT NULL"""
    for (raw,) in con.execute(q):
        for j in judgments(json.loads(raw)):
            if j.get("kind") in T.MONEY_KINDS:
                for c in j.get("charge_codes") or []:
                    n[c] += 1
    con.close()
    return dict(n)


def items(db: Path | None = None) -> list[dict]:
    """All items in page order. Charges: the 25 with an assumption (every relation but EXACT) by development count,
    most first, then the 12 EXACT ones (`collapsed`), also by count."""
    counts = dev_counts(db)
    out = rule_questions()
    charges = []
    for c in T.all_charges():
        ppg = "; ".join(c["ppg_names"]) if c["ppg_names"] else "(not on the list)"
        charges.append({"id": f"charge:{c['code']}", "section": "charge", "label": c["name"],
                        "definition": c["definition"], "ppg_names": ppg, "relation": c["relation"],
                        "relation_text": f"{c['relation_label']}. {c['relation_text']}",
                        "count": counts.get(c["code"], 0) if counts else None, "collapsed": not c["assumption"],
                        "code": c["code"]})
    key = (lambda x: (x["collapsed"], -(x["count"] or 0), T.CHARGE_CODES.index(x["code"])))
    out += sorted(charges, key=key)
    for k, v in T.KINDS.items():
        out.append({"id": f"kind:{k}", "section": "kind", "label": v["label"], "definition": v["definition"]})
    for k, v in T.HANDLING.items():
        out.append({"id": f"handling:{k}", "section": "handling", "label": v["label"], "definition": v["definition"]})
    for k, v in T.REASONS.items():
        out.append({"id": f"reason:{k}", "section": "reason", "label": v["label"],
                    "definition": f"{T.HANDLING[v['handling']]['label']}. {v['definition']}"})
    for k, v in T.ACTIONS.items():
        out.append({"id": f"action:{k}", "section": "action", "label": v["label"], "definition": v["definition"]})
    for k, v in T.TERMS["proposal"]["entry_states"].items():     # task 31 section 3
        out.append({"id": f"entry_state:{k}", "section": "entry_state", "label": v["label"], "definition": v["definition"]})
    for k, v in T.FLAG_TYPES.items():
        out.append({"id": f"flag_type:{k}", "section": "flag_type", "label": v["label"], "definition": v["definition"]})
    # task 40: what New total is (every amount asked for; the system takes nothing out) and what a suggestion is
    nt, sg = T.TERMS["export_scope"]["new_total"], T.TERMS["suggestions"]
    out.append({"id": "total:new_total", "section": "total", "label": nt["label"], "definition": nt["definition"]})
    out.append({"id": "total:suggestion", "section": "total", "label": sg["label"], "definition": sg["definition"]})
    for k, v in sg["strength"].items():
        out.append({"id": f"total:strength:{k}", "section": "total", "label": v["label"], "definition": v["definition"]})
    return out


def choices_of(item: dict) -> list[tuple[str, str]]:
    """(key, label) of the answers one item offers: a rule question's own options (key = the option text), else
    Correct / Needs change / Not sure."""
    if item["section"] == "rule":
        return [(o, o) for o in item["options"]]
    return list(CHOICES.items())
