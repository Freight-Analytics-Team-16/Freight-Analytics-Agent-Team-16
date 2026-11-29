"""Task 25 section 2 item 2: build the case cards for the 2026-11-29 client meeting from the stored dev readings
(devFullT19routed-055d; no model call). Per card: redacted text, the charges we read and their totals, the reminders
raised (plain words, no internal codes), our suggestion and the question (hand-written in the notes file), and the
total under the other value of the switch the question decides (task 25 section 3.1).

Input:  data/interim/meeting_2026-11-29/cards_notes.yaml (git-ignored)
Output: data/interim/meeting_2026-11-29/case_cards.md (git-ignored; contains redacted client text)
Usage:  uv run python scratch/eval/t25_meeting_cards.py
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval"), str(ROOT / "scratch" / "autorun")]
import t19_eval as T19  # noqa: E402

from freight_lineitems.config import RULES  # noqa: E402
from freight_lineitems.pipeline import shipments_of  # noqa: E402
from freight_lineitems.history_sources import NO_HISTORY  # noqa: E402

DIR = ROOT / "data" / "interim" / "meeting_2026-11-29"
DEV = "devFullT19routed-055d"

PLAIN = {   # reminder -> plain words for the client (no internal codes)
    "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE": "A later claim names the same charge; by default the later amount replaces the earlier one.",
    "SHIP.ROLLUP.RATIO_SUPERSEDED": "BALANCE DUE is 3-7% above an earlier amount; by default it replaces that amount.",
    "SHIP.ROLLUP.ORDER_TIED": "Both claims have the same date, so which one is 'later' rests on row order.",
    "SHIP.ROLLUP.SAME_AMOUNT_EARLIER": "The same amount appears in an earlier claim; by default both are added.",
    "SHIP.ROLLUP.RELATION_UNDECIDED": "We cannot tell whether two amounts are the same charge (one names no charge); by default both are added.",
    "SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED": "BALANCE DUE does not match the other amounts in any way we can check.",
    "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS": "Our reading and the BALANCE DUE default count different amounts.",
    "SHIP.COPY.SAME_OR_NO_PK": "The same claim appears in more than one row without a distinct order number.",
    "ITEM.AMOUNT.UNNAMED": "An amount is asked for without naming the charge.",
    "REC.TEXT.NUMBERS_ONLY": "The claim is only a number, with no words.",
    "RUN.AGENT.UNCERTAINTY_REPORTED": "The parser reported a doubt about how to read an amount.",
    "CLAIM.RECON.TOTAL_MISMATCH": "The amounts in the claim do not add up to the total it states.",
    "NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM": "An amount was written with a space inside it ('8 400.00').",
    "ITEM.AMOUNT.LEADING_DOT_COUNTED": "An amount written as '.68' may be a rate rather than an amount.",
}
OTHER = {  # other reading of a default -> plain words
    "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE": "the earlier claim's amount is not replaced",
    "SHIP.ROLLUP.RATIO_SUPERSEDED": "the earlier amount is not replaced by BALANCE DUE",
    "SHIP.ROLLUP.SAME_AMOUNT_EARLIER": "the same amount is counted once",
    "SHIP.ROLLUP.RATIO_FOR_REVIEW": "the other way of reading the 3-7% higher BALANCE DUE",
}


def money(x) -> str:
    return f"${Decimal(str(x)):,.2f}" if x not in (None, "") else "-"


def reminders(s: dict, ex: dict) -> list[str]:
    codes = [f["code"] for f in s["flags"] if f["severity"] == "attention"]
    for x in s["explanations"]:
        codes += [f["code"] for f in ex[x["expl_id"]]["judgment"]["flags"] if f["severity"] in ("attention", "return")]
    seen, out = set(), []
    for c in codes:
        if c in seen:
            continue
        seen.add(c)
        if c not in PLAIN:
            raise SystemExit(f"no plain wording for {c}")
        out.append(PLAIN[c])
    return out


def total_under(results: list[dict], switches: dict) -> dict:
    """Roll the shipment up again with some task-25 switches set (rules.yaml `rollup`), then restore them."""
    saved = dict(RULES["rollup"])
    RULES["rollup"].update(switches)
    try:
        return shipments_of(results, prior_history=NO_HISTORY)[0]
    finally:
        RULES["rollup"].clear()
        RULES["rollup"].update(saved)


def main() -> None:
    notes = yaml.safe_load((DIR / "cards_notes.yaml").read_text())
    ex, ships, _ = T19.views(DEV)
    out = ["# Case cards for the 2026-11-29 meeting", "",
           "Development data only. Text is shown after personal names and emails were replaced. Amounts are as "
           "written. 'Change' is the sum of the charges we count; 'new total' is the original amount plus the change. "
           "We never say whether a charge should be paid.", ""]
    for n in notes:
        s = ships[n["shipment"]]
        res = [ex[x["expl_id"]] for x in s["explanations"]]
        out += [f"## Card {n['id']}: {n['title']}", "",
                f"SAP BOL {s.get('sap_bol') or '-'}; original amount {money(s['original_amount'])}; "
                f"{len(s['explanations'])} claim(s).", ""]
        for k, x in enumerate(s["explanations"], 1):
            rows = f", appears in {x['n_rows']} rows" if x["n_rows"] > 1 else ""
            out.append(f"- Claim {k} ({(x['event_date'] or '')[:10]}{rows}): `{ex[x['expl_id']]['facts']['text_redacted']}`")
        idx = {x["expl_id"]: k for k, x in enumerate(s["explanations"], 1)}
        out += ["", "| Claim | Charge (as written) | Amount | Counted by default? |", "|---|---|---|---|"]
        for ln in s["lines"]:
            st = {"COUNTED": "yes", "SUPERSEDED": "no, replaced by a later claim", "NOT_COUNTED": "no, replaced in the same claim"}[ln["status"]]
            out.append(f"| {idx[ln['explanation']]} | {ln['label'] or '(no charge named)'} | {money(ln['amount'])} | {st} |")
        counted = {(ln["explanation"], ln["number_id"]) for ln in s["lines"]}
        left = [f"{money(nb['value'])} (claim {idx[x['expl_id']]})" for x in s["explanations"]
                for nb in ex[x["expl_id"]]["facts"]["number_table"]["numbers"]
                if nb["has_dollar"] and (x["expl_id"], nb["id"]) not in counted]
        if left:
            out += ["", "Dollar amounts in the claims that are not charge lines: " + ", ".join(left) + "."]
        out += ["", f"**Default:** change {money(s['default_change'])}, new total {money(s['new_total'])}, " + ("sent to a reviewer." if s["recommendation"] != "PASSED_CHECKS" else "not sent to a reviewer.")]
        for a in s["other_readings"]:
            out.append(f"Other reading shown to the reviewer ({OTHER[a['flag']]}): change {money(a['change'])}, "
                       f"new total {money(a['new_total'])}.")
        for a in n.get("alts") or []:
            alt = total_under(res, a["set"])
            sent = "sent to a reviewer" if alt["recommendation"] != "PASSED_CHECKS" else "not sent to a reviewer"
            seen = sorted({o["change"] for o in alt["other_readings"] if o["change"] != alt["default_change"]}, key=Decimal)
            extra = f"; the reviewer also sees change {', '.join(money(x) for x in seen)}" if seen else ""
            out.append(f"**{a['label']}:** change {money(alt['default_change'])}, new total {money(alt['new_total'])}, "
                       f"{sent}{extra}.")
        out += ["", "**Reminders raised:**", *[f"- {r}" for r in reminders(s, ex)], "",
                f"**Our suggestion:** {n['suggestion']}", "", f"**Question for you:** {n['question']}", ""]
    (DIR / "case_cards.md").write_text("\n".join(out))
    print(f"{len(notes)} cards -> {DIR / 'case_cards.md'}")


if __name__ == "__main__":
    main()
