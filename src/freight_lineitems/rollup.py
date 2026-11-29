"""Shipment roll-up (task 14 / T12-03; T12 adjustment plan section 4.3, option A). Pure code, no model call.

One shipment (SHIPMENT_GID, shown with its SAP BOL) can have several explanations; each explanation was read once by
the model. This module turns the stored readings into the client's table: the original amount (Shipment Amount),
each charge line (tax on its own line), the new total and the change from the original amount. It always gives a
default total, and for every 'possible duplicate' it also gives the total under the other reading (client decision
A4). It never decides whether a charge should be paid.

Rules, in order (numbers as in the adjustment plan):
 1. Order: Event Date, then the first source row number. A replacement whose direction rests on that row order
    (equal Event Dates) raises SHIP.ROLLUP.ORDER_TIED.
 2. Same charge, later explanation: a later explanation's non-tax line with the same charge as an earlier counted
    line replaces it (A3). "Same charge" compares the finest internal code (OTHER also compares its phrase), never
    the client name a code maps to: purchased transportation, a base-rate correction, a weight correction and a
    minimum charge all sit under the client's Freight and must not replace each other. SUPERSEDED_SAME_CHARGE.
 3. Tax follows its explanation and never takes part in rule 2: when every non-tax line of an explanation is
    replaced, its tax lines go with them; when only some are, the tax stays and TAX_PARTLY_ORPHANED is raised.
 4. Different charges add up.
 5. Same amount as an earlier still-counted line with another code: added by default, SAME_AMOUNT_EARLIER carries
    the total with the amount counted once.
 6. Ratio 1.03-1.07 (A5, thresholds in rules.yaml `rollup`):
    a. In one explanation, the first '$' amount after BALANCE DUE at ratio x an earlier '$' amount of the same text:
       only the BALANCE DUE amount counts. Code decides this default; the model's reading is kept, and when the
       two count different amounts BALANCE_DUE_READING_DIFFERS is raised. RATIO_SUPERSEDED.
    b. Two adjacent explanations with one counted amount each, the later at ratio x the earlier: the later
       replaces the earlier even when the codes differ or the later names no charge. RATIO_SUPERSEDED. (When both
       name the same charge, rule 2 already applies and raises SUPERSEDED_SAME_CHARGE instead.)
    c. (task 20, decision D-95) Otherwise, wherever BALANCE DUE is written, the first '$' amount after it is compared
       with the explanation's other '$' amounts: no other amount -> it is the amount asked for, no flag; 'amount +
       tax' (every other amount is a tax the reading names, or the total of the amount and those taxes, and it adds
       up) -> amount and taxes count separately, BALANCE_DUE_READING_DIFFERS when the reading counts something else;
       the BALANCE DUE amount is 1.03-1.07x another amount, or one amount is the sum of all the others -> a decided
       relation, the model's reading stands; none of these -> BALANCE_DUE_UNRESOLVED (the model's reading stands).
 7. Undecidable relation (OTHER with a different phrase on either side, an amount with no charge name, one amount
    for several overlapping codes): added by default, RELATION_UNDECIDED.
 8. An explanation without a usable reading: the default total leaves it out, the shipment is incomplete, INCOMPLETE.
 9. (task 17) A later counted amount equal to, or 1.03-1.07x, an amount an earlier explanation read as history:
    ECHO_OF_HISTORY_AMOUNT (the earlier reading may have missed a claim the later one restates). No total changes.
Switches (task 25, rules.yaml `rollup`; the defaults are the rules above, see `rollup_switches`):
 - same_charge_later = add: rule 2 replaces nothing; the later line is added and SAME_CHARGE_ADDED (info) carries the
   total with the earlier line replaced as its other reading.
 - notify_on_supersede = false: SUPERSEDED_SAME_CHARGE and RATIO_SUPERSEDED are shown as info, so a replacement alone
   no longer sends the shipment to a person (the line table still shows it).
 - balance_due_ratio = review: rule 6a and 6b replace nothing (the model's reading stands); RATIO_FOR_REVIEW
   (attention) carries the replaced total as its other reading (6a: when the model already counted only the BALANCE
   DUE amount, the other reading counts the earlier amount as well). A 6c 'ratio' relation raises it too, without one.
 - balance_due_ratio = add: rule 6a and 6b replace nothing and both amounts count (6a: code counts whichever of the
   two the model did not, and BALANCE_DUE_READING_DIFFERS is raised then); RATIO_ADDED (info) carries the update
   reading as its other reading. A 6c 'ratio' relation keeps the model's reading.
 - suspected_duplicate = flag (task 40): a later claim with the same wording and the same counted amounts as an
   earlier claim of the shipment, entered within rules.yaml `rollup.duplicate_window_minutes` of it, raises
   SUSPECTED_DUPLICATE (attention). Both claims count. That claim's lines are not compared again with the claim it
   repeats (rules 2, 5 and 7), so one relation gives one flag. off (the value before task 40): no such check.
Task 40 (rules.yaml sets same_charge_later = add, balance_due_ratio = review, suspected_duplicate = flag): code never
takes an amount out of the total across claims. Every relation found is a flag, and each relation whose other reading
is "leave these counted lines out" is also listed in `suggestions` (which lines, the change, the reason); a suggestion
counts for nothing until a reviewer confirms it on the review page. With same_charge_later = add a replacement word
in the later text no longer replaces the earlier line (it did in task 25); the word is kept in the flag's evidence.
Credits are negative lines and add up like any other line. Every SHIP.ROLLUP.* severity is in rules.yaml.
The shipment's recommendation is the worst of its explanations' recommendations and its own flags.

Gap (task 20, concepts.gap): per explanation and per shipment three numbers: the line total (the counted amounts),
the stated amount due (facts.stated_amount_due, or empty) and gap = stated amount due - line total (empty, not 0,
when nothing is stated). A shipment with one explanation takes that explanation's numbers; with several, the
shipment-level stated amount and gap stay empty and SHIP.GAP.MULTI_EXPLANATION (info) is raised when any
explanation states an amount. A gap other than 0 raises SHIP.GAP.NONZERO (info). The gap is never a line and never
enters a total or a per-charge count; the default total is unchanged.

Extension points (task 20 section 2.5), each with a default implementation:
- prior_history: a `PriorHistory` source (cross-batch history). The default `NoPriorHistory` answers NOT_PROVIDED;
  the output shows that state as is, which never means "no earlier claim".
- relation_suggestions: suggestions for rule-7 relations (a possible history-reading skill). Default empty; they
  are copied into the output next to the undecided relations and change no total.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from freight_lineitems.checks import diag, region_value
from freight_lineitems.claim import is_counted, is_history, is_money_kind, signed_amount
from freight_lineitems.claim import judgments as _judgments
from freight_lineitems.config import RULES, category
from freight_lineitems.disposition import flags_from, recommend
from freight_lineitems.flag_types import lowered
from freight_lineitems.schemas import Diagnostic

CFG = RULES["rollup"]
DUP_WINDOW_MIN = float(CFG.get("duplicate_window_minutes", 10))   # task 40
RATIO_MIN, RATIO_MAX = Decimal(str(CFG["ratio_min"])), Decimal(str(CFG["ratio_max"]))
BALANCE_DUE = re.compile(CFG["balance_due_pattern"])
TOL = Decimal(str(RULES["tolerances"]["amount_abs"]))
REL_TOL = Decimal(str(RULES["tolerances"]["relation_abs"]))
REC_ORDER = ["HUMAN_REVIEW", "RETURN_SUGGESTED", "PASSED_CHECKS"]
SWITCH_VALUES = {"same_charge_later": ("supersede", "add"), "notify_on_supersede": (True, False),
                 "balance_due_ratio": ("update", "review", "add"), "suspected_duplicate": ("off", "flag")}
# task 40: how sure a suggestion is. STRICT: same wording, same amounts, entered abnormally close in time.
STRICT, POSSIBLE = "STRICT", "POSSIBLE"
SUPERSEDE_FLAGS = ("SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", "SHIP.ROLLUP.RATIO_SUPERSEDED", "SHIP.HISTORY.REPLACES_EARLIER_EXPORT")
HIST_CFG = RULES.get("history", {})
REPLACEMENT_WORDS = re.compile(r"\b(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in HIST_CFG.get("replacement_words", [])) + r")\b") \
    if HIST_CFG.get("replacement_words") else None


def replacement_word(text: str) -> str | None:
    """Task 25 section 3.3: the first word of rules.yaml `history.replacement_words` in the text (REVISED, REBILL, ...),
    which says the explanation replaces an earlier one; None when there is none."""
    m = REPLACEMENT_WORDS.search((text or "").upper()) if REPLACEMENT_WORDS else None
    return " ".join(m.group(1).split()) if m else None


def text_key(text: str) -> str:
    """Identity of an explanation's wording across exports: upper case, whitespace collapsed."""
    return " ".join((text or "").upper().split())


def rollup_switches() -> dict:
    """The task-25 switches and the task-40 switch as read from rules.yaml `rollup` at call time (a missing key takes the first, i.e.
    the pre-task-25, value). Raises ValueError on a value outside SWITCH_VALUES, so a typo never silently picks a
    behaviour."""
    out = {}
    for k, allowed in SWITCH_VALUES.items():
        v = RULES["rollup"].get(k, allowed[0])
        if v not in allowed:
            raise ValueError(f"rules.yaml rollup.{k} = {v!r}; allowed: {allowed}")
        out[k] = v
    return out

COUNTED, SUPERSEDED, NOT_COUNTED = "COUNTED", "SUPERSEDED", "NOT_COUNTED"
SHIPMENT_SCHEMA_VERSION = "shipment-output-1.1"     # docs/shipment_output_contract.md (1.1, task 28: review fields on flags)

# ------------------------------------------------------------------ extension point: cross-batch history (task 20)
HISTORY_FOUND, HISTORY_NONE, HISTORY_NOT_PROVIDED = "FOUND", "CHECKED_NONE", "NOT_PROVIDED"


class PriorHistory:
    """Cross-batch history of a shipment (earlier batches' explanations). Three states, never collapsed:
    FOUND (earlier items exist; `items` lists them), CHECKED_NONE (a history source was asked and has nothing for this
    shipment), NOT_PROVIDED (no history source was given; nothing is known). Subclass and override `lookup`."""

    def lookup(self, shipment_key: str) -> dict:
        raise NotImplementedError


class NoPriorHistory(PriorHistory):
    """Default: no history source. Every shipment is NOT_PROVIDED, which must never be read as 'no earlier claim'."""

    def lookup(self, shipment_key: str) -> dict:
        return {"status": HISTORY_NOT_PROVIDED, "items": [], "source": None}


class ResultsHistory(PriorHistory):
    """Task 25 section 3.3: history from earlier exports, built from their stored pipeline results (one result per
    explanation, as in records.jsonl). Each item is one earlier explanation: export label, explanation id, Event
    Date, wording key, replacement word and its counted lines (amount, codes, charge identity). A shipment that none
    of the given exports has is CHECKED_NONE. Totals of earlier exports are never recomputed here."""

    def __init__(self, exports: list[tuple[str, list[dict]]]):
        self.labels = [lab for lab, _ in exports]
        self.items: dict[str, list[dict]] = {}
        for lab, results in exports:
            for r in results:
                e = explanation_from_result(r)
                self.items.setdefault(r["facts"]["source"]["shipment_key"], []).append({
                    "export": lab, "explanation": e.expl_id,
                    "event_date": e.event_date.isoformat() if e.event_date else None, "text_key": text_key(e.text),
                    "replacement_word": replacement_word(e.text),
                    "lines": [{"number_id": ln.number_id, "amount": str(ln.amount), "codes": list(ln.codes),
                               "label": ln.label, "key": ln.key, "is_tax": ln.is_tax} for ln in e.lines]})

    @classmethod
    def from_runs(cls, run_ids: list[str]) -> "ResultsHistory":
        """Earlier exports given as stored runs (data/interim/runs/<run>/records.jsonl), oldest first."""
        import json
        from freight_lineitems.config import RUNS_DIR
        return cls([(rid, [json.loads(x) for x in (RUNS_DIR / rid / "records.jsonl").read_text().splitlines() if x.strip()])
                    for rid in run_ids])

    def lookup(self, shipment_key: str) -> dict:
        found = list(self.items.get(shipment_key, []))
        return {"status": HISTORY_FOUND if found else HISTORY_NONE, "items": found,
                "source": "earlier exports: " + ", ".join(self.labels)}


class DictPriorHistory(PriorHistory):
    """A history source backed by a dict shipment key -> earlier items (tests, or an export of earlier runs). A
    shipment missing from the dict was checked and has none."""

    def __init__(self, items: dict[str, list[dict]], source: str = "dict"):
        self.items, self.source = items, source

    def lookup(self, shipment_key: str) -> dict:
        found = list(self.items.get(shipment_key, []))
        return {"status": HISTORY_FOUND if found else HISTORY_NONE, "items": found, "source": self.source}


@dataclass
class Line:
    """One amount of one explanation's reading. `status` is the roll-up's verdict, not the model's."""
    line_id: str
    expl: int                       # index of the explanation in roll-up order
    number_id: str
    amount: Decimal                 # signed: credits are negative
    codes: tuple[str, ...]
    label: str                      # the text's charge name (raw_charge_label, or the OTHER phrase), '' if none
    is_tax: bool
    status: str = COUNTED
    replaced_by: str | None = None  # line_id that replaces this one
    event: str | None = None        # id of the replacement event (one per flag that carries another reading)
    added_by_code: bool = False     # rule 6a: the BALANCE DUE amount, counted by code although the model did not

    @property
    def key(self) -> str | None:
        """Finest-level charge identity, or None when it cannot be compared (no charge name, several codes)."""
        if len(self.codes) != 1:
            return None
        c = self.codes[0]
        return "OTHER:" + " ".join(self.label.upper().split()) if c == "OTHER" else c


@dataclass
class Explanation:
    expl_id: str                    # the representative record id
    event_date: datetime | None
    first_row: int
    text: str                       # redacted text (number spans point into it)
    numbers: list[dict]             # number table: id, value, span, has_dollar
    usable: bool                    # the reading passed the mandatory checks
    lines: list[Line] = field(default_factory=list)
    recommendation: str = "PASSED_CHECKS"
    n_rows: int = 1
    n_orders: int = 0
    pks: set = field(default_factory=set)
    model_counted: dict[str, Decimal] = field(default_factory=dict)   # number id -> amount the model counted
    history_amounts: list[tuple[str, Decimal]] = field(default_factory=list)   # (number id, amount) read as history
    judged: dict[str, dict] = field(default_factory=dict)             # number id -> the model's judgment
    stated_due: Decimal | None = None   # facts.stated_amount_due value (concepts.stated_amount_due), None if not stated
    replacement_word: str | None = None   # task 25: a word of rules.yaml history.replacement_words in the text


def explanation_from_result(res: dict) -> Explanation:
    """Build an Explanation from a pipeline result (stored records.jsonl or a fresh run). Lines are the counted
    money amounts of the final reading (status CLAIMED/UNPAID, kind charge/unspecified/tax)."""
    f = res["facts"]
    s = f["source"]
    ed = s.get("event_date")
    ed = datetime.fromisoformat(ed) if isinstance(ed, str) and ed not in ("", "None") else (ed if isinstance(ed, datetime) else None)
    rows = f.get("source_rows") or [{"record_id": res["record_id"], "row_number": s["row_number"], "pk": s.get("pk")}]
    nt = f["number_table"]
    numbers = [{"id": n["id"], "value": Decimal(str(n["value"])), "span": tuple(n["span"]), "has_dollar": n["has_dollar"]}
               for n in nt["numbers"]]
    e = Explanation(expl_id=res["record_id"], event_date=ed, first_row=min(r["row_number"] for r in rows),
                    text=f.get("text_redacted") or "", numbers=numbers,
                    usable=f["parse_status"] == "PASSED_CHECKS" and bool(f.get("reading")),
                    recommendation=res["judgment"]["recommendation"], n_rows=f.get("n_rows", len(rows)),
                    n_orders=f.get("n_orders", len({r["pk"] for r in rows if r.get("pk")})),
                    pks={r["pk"] for r in rows if r.get("pk")})
    e.replacement_word = replacement_word(e.text)
    sad = f.get("stated_amount_due") or {}
    if sad.get("value") not in (None, "", "None"):
        e.stated_due = Decimal(str(sad["value"]))
    if not e.usable:
        return e
    reading = f["reading"]
    val = {n["id"]: n["value"] for n in numbers} | {u["id"]: region_value(u["raw"]) for u in nt["unrecognized"]}
    labels = {li["amount_ref"]: li.get("raw_charge_label") for li in reading.get("line_items", []) if li.get("amount_ref")}
    for j in _judgments(reading):
        e.judged[j["id"]] = j
        if is_history(j["status"]) and is_money_kind(j["kind"]) and j["id"] in val:
            e.history_amounts.append((j["id"], val[j["id"]]))
        if not is_counted(j["kind"], j["status"]):
            continue
        amt = signed_amount(val[j["id"]], j.get("is_credit"))
        codes = tuple(j.get("charge_codes") or ())
        label = (j.get("other_phrase") if "OTHER" in codes else None) or labels.get(j["id"]) or ""
        e.lines.append(Line(line_id="", expl=-1, number_id=j["id"], amount=amt, codes=codes, label=label,
                            is_tax=j["kind"] == "TAX_AMOUNT" or any(category(c) == "TAX" for c in codes)))
        e.model_counted[j["id"]] = amt
    return e


def _ratio_ok(later: Decimal, earlier: Decimal) -> bool:
    return earlier > 0 and later > 0 and RATIO_MIN <= later / earlier <= RATIO_MAX


def _same_amount(a: Decimal, b: Decimal) -> bool:
    return abs(abs(a) - abs(b)) <= TOL


def _undecidable(a: Line, b: Line) -> str | None:
    """Rule 7: why lines a and b of different explanations cannot be compared by code, or None."""
    if not a.codes or not b.codes:
        return "no charge name"
    if (len(a.codes) > 1 or len(b.codes) > 1) and set(a.codes) & set(b.codes):
        return "one amount for several codes"
    if ("OTHER" in a.codes or "OTHER" in b.codes) and a.key != b.key:
        return "OTHER with a different phrase"
    return None


def _ev(line: Line) -> dict:
    return {"line_id": line.line_id, "number_id": line.number_id, "amount": str(line.amount), "codes": list(line.codes),
            "label": line.label}


def balance_due_relation(due: dict, others: list[dict], judged: dict[str, dict]) -> tuple[str | None, list[str]]:
    """Task 20 (D-95): how the first '$' amount after BALANCE DUE relates to the explanation's other '$' amounts.
    Returns (relation, tax number ids). Relations, in order: 'single_amount' (no other '$' amount), 'ratio' (the
    BALANCE DUE amount is ratio_min..ratio_max times another amount), 'amount_plus_tax' (every other amount is a tax
    the reading names, or the total of the BALANCE DUE amount and those taxes), 'total' (one of the amounts is the
    sum of all the others); None when none holds."""
    if not others:
        return "single_amount", []
    if any(_ratio_ok(due["value"], o["value"]) for o in others):
        return "ratio", []
    taxes = [o for o in others if (judged.get(o["id"]) or {}).get("kind") == "TAX_AMOUNT"]
    rest = [o for o in others if o not in taxes]
    with_tax = due["value"] + sum((t["value"] for t in taxes), Decimal(0))
    if taxes and len(rest) <= 1 and all(abs(o["value"] - with_tax) <= REL_TOL for o in rest):
        return "amount_plus_tax", [t["id"] for t in taxes]
    allv = [due] + others
    for t in allv:
        if abs(t["value"] - sum((o["value"] for o in allv if o["id"] != t["id"]), Decimal(0))) <= REL_TOL * len(allv):
            return "total", []
    return None, []


def _balance_due(e: Explanation, diags: list[Diagnostic], events: list[dict], k: int, mode: str = "update") -> None:
    """Rule 6a / 6c inside one explanation. `mode` is the switch balance_due_ratio: update (rule 6a), review (a ratio
    match replaces nothing and raises RATIO_FOR_REVIEW), add (both amounts count, RATIO_ADDED)."""
    review = mode == "review"
    m = BALANCE_DUE.search(e.text.upper())
    if not m:
        return
    dollars = [n for n in e.numbers if n["has_dollar"]]
    before = [n for n in dollars if n["span"][1] <= m.start()]
    after = [n for n in dollars if n["span"][0] >= m.end()]
    if not after:
        return
    due = after[0]
    match = next((b for b in reversed(before) if _ratio_ok(due["value"], b["value"])), None)
    if match is None:                 # rule 6c (D-95): wherever BALANCE DUE is written
        others = [n for n in dollars if n["id"] != due["id"]]
        rel, tax_ids = balance_due_relation(due, others, e.judged)
        where = "after_other_amounts" if before else "first"
        if rel is None:
            diags.append(diag("SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED", f"explanations/{e.expl_id}", {
                "explanation": e.expl_id, "position": where, "balance_due_number": due["id"],
                "other_dollar_numbers": [o["id"] for o in others],
                "earlier_dollar_numbers": [b["id"] for b in before],
                "checked": ["ratio", "amount_plus_tax", "total"], "default": "the model's reading"}, "6"))
        elif rel == "ratio" and review:
            diags.append(diag("SHIP.ROLLUP.RATIO_FOR_REVIEW", f"explanations/{e.expl_id}", {
                "case": "balance_due_ratio_reading_stands", "explanation": e.expl_id, "balance_due_number": due["id"],
                "other_dollar_numbers": [o["id"] for o in others], "default": "the model's reading",
                "switch": "rollup.balance_due_ratio = review"}, "6"))
        elif rel == "amount_plus_tax":
            want = {due["id"], *tax_ids}
            if want != set(e.model_counted):
                diags.append(diag("SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS", f"explanations/{e.expl_id}", {
                    "explanation": e.expl_id, "case": "amount_plus_tax", "position": where,
                    "model_counted": sorted(e.model_counted), "code_expects": sorted(want)}, "6"))
        return
    by_num = {ln.number_id: ln for ln in e.lines}
    earlier_line, due_line = by_num.get(match["id"]), by_num.get(due["id"])
    ratio = str((due["value"] / match["value"]).quantize(Decimal("0.0001")))
    if review:                        # switch: nothing replaced, the model's reading stands
        # other reading: code's 6a default (only the BALANCE DUE amount) when the model's reading differs from it,
        # else (the model already counted only the BALANCE DUE amount) both amounts counted
        alt = (Decimal(0) if due_line is not None else due["value"]) - \
              (earlier_line.amount if earlier_line is not None and earlier_line.status == COUNTED else Decimal(0))
        other = "count only the BALANCE DUE amount"
        if alt == 0 and earlier_line is None:
            alt, other = match["value"], "count the earlier amount as well"
        ev_id = f"E{len(events) + 1}"
        # task 40: a suggestion only when the other reading is "leave the earlier counted amount out"
        rem = [earlier_line.line_id] if (due_line is not None and earlier_line is not None
                                         and earlier_line.status == COUNTED) else []
        events.append({"event": ev_id, "flag": "SHIP.ROLLUP.RATIO_FOR_REVIEW", "alt_change": alt, "fixed": True,
                       "removes": rem, "claim": e.expl_id})
        diags.append(diag("SHIP.ROLLUP.RATIO_FOR_REVIEW", f"explanations/{e.expl_id}", {
            "case": "balance_due_in_one_explanation", "event": ev_id, "explanation": e.expl_id,
            "earlier_number": match["id"], "earlier_amount": str(match["value"]), "balance_due_number": due["id"],
            "balance_due_amount": str(due["value"]), "ratio": ratio, "default": "the model's reading",
            "other_reading": other, "switch": "rollup.balance_due_ratio = review"}, "6"))
        return
    codes = (earlier_line.codes if earlier_line else tuple(e.judged.get(match["id"], {}).get("charge_codes") or ()))
    if mode == "add":                 # switch: the BALANCE DUE amount is asked for on top of the earlier amount
        for nb, ln in ((match, earlier_line), (due, due_line)):
            if ln is None:            # code counts the amount although the model did not
                lab = (earlier_line or due_line).label if (earlier_line or due_line) else ""
                e.lines.append(Line(line_id=f"{e.expl_id}:{nb['id']}", expl=k, number_id=nb["id"], amount=nb["value"],
                                    codes=codes, label=lab, is_tax=False, added_by_code=True))
        ev_id = f"E{len(events) + 1}"
        events.append({"event": ev_id, "flag": "SHIP.ROLLUP.RATIO_ADDED", "alt_change": -match["value"], "fixed": True})
        diags.append(diag("SHIP.ROLLUP.RATIO_ADDED", f"explanations/{e.expl_id}", {
            "case": "balance_due_in_one_explanation", "event": ev_id, "explanation": e.expl_id,
            "earlier_number": match["id"], "earlier_amount": str(match["value"]), "balance_due_number": due["id"],
            "balance_due_amount": str(due["value"]), "ratio": ratio, "default": "both amounts count",
            "other_reading": "count only the BALANCE DUE amount", "switch": "rollup.balance_due_ratio = add"}, "6"))
        if {match["id"], due["id"]} - set(e.model_counted):
            diags.append(diag("SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS", f"explanations/{e.expl_id}", {
                "explanation": e.expl_id, "model_counted": sorted(e.model_counted),
                "code_counted": sorted(set(e.model_counted) | {match["id"], due["id"]})}, "6"))
        return
    if due_line is None:              # code counts the BALANCE DUE amount although the model did not
        due_line = Line(line_id=f"{e.expl_id}:{due['id']}", expl=k, number_id=due["id"], amount=due["value"], codes=codes,
                        label=earlier_line.label if earlier_line else "", is_tax=False, added_by_code=True)
        e.lines.append(due_line)
    ev_id = f"E{len(events) + 1}"
    alt = Decimal(0)
    if earlier_line is not None and earlier_line.status == COUNTED:
        earlier_line.status, earlier_line.replaced_by, earlier_line.event = NOT_COUNTED, due_line.line_id, ev_id
        alt = earlier_line.amount
    else:
        alt = match["value"]          # the other reading counts the earlier amount as well
    events.append({"event": ev_id, "flag": "SHIP.ROLLUP.RATIO_SUPERSEDED", "alt_change": alt})
    diags.append(diag("SHIP.ROLLUP.RATIO_SUPERSEDED", f"explanations/{e.expl_id}", {
        "case": "balance_due_in_one_explanation", "event": ev_id, "explanation": e.expl_id,
        "replaced_number": match["id"], "replaced_amount": str(match["value"]), "balance_due_number": due["id"],
        "balance_due_amount": str(due["value"]), "ratio": ratio,
        "default": "count only the BALANCE DUE amount", "other_reading_change": str(alt)}, "6"))
    code_ids = {ln.number_id for ln in e.lines if ln.status == COUNTED}
    if code_ids != set(e.model_counted):
        diags.append(diag("SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS", f"explanations/{e.expl_id}", {
            "explanation": e.expl_id, "model_counted": sorted(e.model_counted), "code_counted": sorted(code_ids)}, "6"))


def gap_fields(exps: list[Explanation], lines: list[Line]) -> dict:
    """concepts.gap (task 20, D-96): line total, stated amount due and gap = stated - line total, per explanation and
    for the shipment. The line total of an explanation is the sum of its lines its own reading and rule 6a count
    (lines a later explanation replaced still belong to this one's total); the shipment's line total is the default
    change. Returns the shipment fields, 'per_explanation' (one dict per explanation, in roll-up order) and '_diags'
    (the info flags)."""
    per, diags = [], []
    for k, e in enumerate(exps):
        tot = sum((ln.amount for ln in lines if ln.expl == k and ln.status != NOT_COUNTED), Decimal(0)) if e.usable else None
        gap = (e.stated_due - tot) if (e.stated_due is not None and tot is not None) else None
        per.append({"items_total": str(tot) if tot is not None else None,
                    "stated_amount_due": str(e.stated_due) if e.stated_due is not None else None,
                    "gap": str(gap) if gap is not None else None})
    stated_any = [p for p in per if p["stated_amount_due"] is not None]
    nonzero = [(e.expl_id, p) for e, p in zip(exps, per) if p["gap"] is not None and abs(Decimal(p["gap"])) > TOL]
    if nonzero:
        diags.append(diag("SHIP.GAP.NONZERO", "shipment", {"explanations": [
            {"explanation": x, "items_total": p["items_total"], "stated_amount_due": p["stated_amount_due"],
             "gap": p["gap"]} for x, p in nonzero], "default": "the default total is unchanged"}, "6"))
    if len(exps) == 1:
        ship = {"stated_amount_due": per[0]["stated_amount_due"], "gap": per[0]["gap"], "gap_note": None}
    else:
        ship = {"stated_amount_due": None, "gap": None,
                "gap_note": "MULTI_EXPLANATION_NO_SHIPMENT_GAP" if stated_any else None}
        if stated_any:
            diags.append(diag("SHIP.GAP.MULTI_EXPLANATION", "shipment", {
                "explanations_with_stated_amount": [e.expl_id for e, p in zip(exps, per) if p["stated_amount_due"] is not None],
                "why": "which charges one explanation's stated amount covers is not known (cross-explanation work)"}, "6"))
    items = sum((ln.amount for ln in lines if ln.status == COUNTED), Decimal(0))
    return {"items_total": str(items), **ship, "per_explanation": per, "_diags": diags}


def _history(exps: list[Explanation], hist: dict, diags: list[Diagnostic], events: list[dict]) -> None:
    """Task 25 section 3.3: this export's explanations against earlier exports of the same shipment (prior_history).
    The default total is this export's; every relation found carries the other reading as an event.
    - REPEATED_EXPLANATION: same wording and same Event Date as an earlier export's explanation (exported again);
      other reading: this explanation's counted amounts left out.
    - REPLACES_EARLIER_EXPORT: a counted line with the same charge as an earlier export's line, and the text has a
      replacement word; other reading: the earlier amount netted off (change minus the earlier amount).
    - SAME_CHARGE_EARLIER_EXPORT: the same without a replacement word (correction or new charge is not stated).
    - REPLACEMENT_WITHOUT_EARLIER: the text has a replacement word but no earlier line of the same charge exists in
      this export or in the history (raised also when no history was provided: the earlier claim is not in view)."""
    items = [it for it in hist.get("items", []) if isinstance(it, dict) and "lines" in it]
    for k, e in enumerate(exps):
        if not e.usable:
            continue
        ed = e.event_date.isoformat() if e.event_date else None
        rep_items = [it for it in items if it["text_key"] == text_key(e.text) and it["event_date"] == ed]
        counted = [ln for ln in e.lines if ln.status == COUNTED]
        if rep_items:
            ev_id = f"E{len(events) + 1}"
            events.append({"event": ev_id, "flag": "SHIP.HISTORY.REPEATED_EXPLANATION",
                           "alt_change": -sum((ln.amount for ln in counted), Decimal(0)), "fixed": True,
                           "removes": [ln.line_id for ln in counted], "claim": e.expl_id})
            diags.append(diag("SHIP.HISTORY.REPEATED_EXPLANATION", "shipment", {
                "event": ev_id, "explanation": e.expl_id, "earlier": [{"export": it["export"], "explanation": it["explanation"]}
                                                                      for it in rep_items],
                "default": "counted in this export", "other_reading": "already handled in an earlier export: left out"}, "6"))
            continue
        found_earlier = any(ln.replaced_by and exps[ln.expl] is not e and ln.replaced_by.startswith(e.expl_id + ":")
                            for x in exps[:k] for ln in x.lines)
        for ln in counted:
            if ln.is_tax or ln.key is None:
                continue
            prior = [(it, pl) for it in items for pl in it["lines"] if not pl["is_tax"] and pl["key"] == ln.key]
            if not prior:
                continue
            found_earlier = True
            code = "SHIP.HISTORY.REPLACES_EARLIER_EXPORT" if e.replacement_word else "SHIP.HISTORY.SAME_CHARGE_EARLIER_EXPORT"
            ev_id = f"E{len(events) + 1}"
            events.append({"event": ev_id, "flag": code, "fixed": True,
                           "alt_change": -sum((Decimal(pl["amount"]) for _, pl in prior), Decimal(0))})
            diags.append(diag(code, "shipment", {
                "event": ev_id, "line": _ev(ln), "charge": ln.key,
                "earlier": [{"export": it["export"], "explanation": it["explanation"], "event_date": it["event_date"],
                             "amount": pl["amount"]} for it, pl in prior],
                **({"replacement_word": e.replacement_word} if e.replacement_word else {}),
                "default": "this export's amount counts", "other_reading": "the earlier export's amount netted off"}, "6"))
        if e.replacement_word and not found_earlier:
            diags.append(diag("SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER", "shipment", {
                "explanation": e.expl_id, "replacement_word": e.replacement_word, "history": hist.get("status"),
                "default": "counted as written"}, "6"))


def rollup(shipment_key: str, shipment_amount: Decimal | None, explanations: list[Explanation],
           display: dict | None = None, prior_history: "PriorHistory | None" = None,
           relation_suggestions: list[dict] | None = None) -> dict:
    """Roll one shipment's explanations up into the client's table. Returns a dict with the ordered explanations,
    every line and its status, the default change and new total, the other-reading totals, the gap columns, flags
    and the shipment's recommendation. `display` is copied into the result unchanged (e.g. the SAP BOL).
    `prior_history` (default: not provided) and `relation_suggestions` (default: none) are the extension points of
    task 20; neither changes a total today. The task-25 switches are read from rules.yaml (`rollup_switches`)."""
    sw = rollup_switches()
    review, ratio_add = sw["balance_due_ratio"] == "review", sw["balance_due_ratio"] == "add"
    exps = sorted(explanations, key=lambda e: (e.event_date is None, e.event_date or datetime.min, e.first_row))
    diags: list[Diagnostic] = []
    events: list[dict] = []
    for k, e in enumerate(exps):
        for ln in e.lines:
            ln.expl, ln.line_id = k, f"{e.expl_id}:{ln.number_id}"
    # rule 8
    unusable = [e.expl_id for e in exps if not e.usable]
    if unusable:
        diags.append(diag("SHIP.ROLLUP.INCOMPLETE", "shipment", {"explanations_without_reading": unusable,
                                                                 "default": "sum of the other explanations"}, "6"))
    # rule 6a / 6c (within each explanation)
    for k, e in enumerate(exps):
        if e.usable:
            _balance_due(e, diags, events, k, sw["balance_due_ratio"])

    def tied(a: int, b: int) -> bool:
        return exps[a].event_date == exps[b].event_date

    def counted_nontax(upto: int) -> list[Line]:
        return [ln for e in exps[:upto] for ln in e.lines if ln.status == COUNTED and not ln.is_tax]

    for n in range(1, len(exps)):
        e = exps[n]
        if not e.usable:
            continue
        mine = [ln for ln in e.lines if ln.status == COUNTED and not ln.is_tax]
        # task 40: a suspected duplicate (same wording, same counted amounts, entered within the window)
        dup_of: set[int] = set()
        my_counted = [ln for ln in e.lines if ln.status == COUNTED]
        if sw["suspected_duplicate"] == "flag" and my_counted and e.event_date is not None:
            for m in range(n):
                x = exps[m]
                theirs = [ln for ln in x.lines if ln.status == COUNTED]
                if not x.usable or x.event_date is None or text_key(x.text) != text_key(e.text) \
                        or sorted(ln.amount for ln in theirs) != sorted(ln.amount for ln in my_counted):
                    continue
                gap = abs((e.event_date - x.event_date).total_seconds()) / 60
                if gap > DUP_WINDOW_MIN:
                    continue
                dup_of.add(m)
                ev_id = f"E{len(events) + 1}"
                events.append({"event": ev_id, "flag": "SHIP.ROLLUP.SUSPECTED_DUPLICATE", "fixed": True,
                               "alt_change": -sum((ln.amount for ln in my_counted), Decimal(0)),
                               "removes": [ln.line_id for ln in my_counted], "claim": e.expl_id, "strength": STRICT})
                diags.append(diag("SHIP.ROLLUP.SUSPECTED_DUPLICATE", "shipment", {
                    "event": ev_id, "explanation": e.expl_id, "duplicate_of": x.expl_id,
                    "minutes_apart": str(Decimal(str(gap)).quantize(Decimal("0.1"))),
                    "window_minutes": str(DUP_WINDOW_MIN), "lines": [_ev(ln) for ln in my_counted],
                    "earlier": [_ev(ln) for ln in theirs], "default": "both claims count",
                    "other_reading": "the later claim repeats the earlier one: count it once",
                    "switch": "rollup.suspected_duplicate = flag"}, "6"))
        # rule 6b: adjacent explanations, one counted amount each, ratio 1.03-1.07
        prev = exps[n - 1]
        pc = [ln for ln in prev.lines if ln.status == COUNTED]
        cc = [ln for ln in e.lines if ln.status == COUNTED]
        ratio_done: set[str] = set()
        if prev.usable and len(pc) == 1 and len(cc) == 1 and not pc[0].is_tax and not cc[0].is_tax \
                and not (pc[0].key is not None and pc[0].key == cc[0].key) and _ratio_ok(cc[0].amount, pc[0].amount) \
                and (review or ratio_add):
            ev_id = f"E{len(events) + 1}"
            code = "SHIP.ROLLUP.RATIO_FOR_REVIEW" if review else "SHIP.ROLLUP.RATIO_ADDED"
            events.append({"event": ev_id, "flag": code, "alt_change": -pc[0].amount, "fixed": True,
                           "removes": [pc[0].line_id], "claim": e.expl_id})
            diags.append(diag(code, "shipment", {
                "case": "adjacent_explanations", "event": ev_id, "earlier": _ev(pc[0]), "later": _ev(cc[0]),
                "ratio": str((cc[0].amount / pc[0].amount).quantize(Decimal("0.0001"))), "default": "both amounts count",
                "other_reading": "the later amount replaces the earlier one",
                "switch": f"rollup.balance_due_ratio = {sw['balance_due_ratio']}"}, "6"))
            ratio_done.add(cc[0].line_id)
        elif prev.usable and len(pc) == 1 and len(cc) == 1 and not pc[0].is_tax and not cc[0].is_tax \
                and not (pc[0].key is not None and pc[0].key == cc[0].key) and _ratio_ok(cc[0].amount, pc[0].amount):
            ev_id = f"E{len(events) + 1}"
            pc[0].status, pc[0].replaced_by, pc[0].event = SUPERSEDED, cc[0].line_id, ev_id
            events.append({"event": ev_id, "flag": "SHIP.ROLLUP.RATIO_SUPERSEDED", "alt_change": pc[0].amount})
            diags.append(diag("SHIP.ROLLUP.RATIO_SUPERSEDED", "shipment", {
                "case": "adjacent_explanations", "event": ev_id, "replaced": _ev(pc[0]), "by": _ev(cc[0]),
                "ratio": str((cc[0].amount / pc[0].amount).quantize(Decimal("0.0001"))),
                "default": "the later amount replaces the earlier one"}, "6"))
            if tied(n - 1, n):
                diags.append(diag("SHIP.ROLLUP.ORDER_TIED", "shipment", {"event": ev_id, "explanations": [prev.expl_id, e.expl_id]}, "6"))
            ratio_done.add(cc[0].line_id)
        # rule 2: same charge (finest internal code) replaces earlier counted lines
        for ln in mine:
            if ln.line_id in ratio_done or ln.key is None:
                continue
            earlier = [x for x in counted_nontax(n) if x.key == ln.key and x.expl not in dup_of]
            if not earlier:
                continue
            ev_id = f"E{len(events) + 1}"
            if sw["same_charge_later"] == "add":   # switch: both count (task 40: also when the text has a
                # replacement word; code never takes the earlier amount out, the word is kept in the evidence)
                events.append({"event": ev_id, "flag": "SHIP.ROLLUP.SAME_CHARGE_ADDED",
                               "alt_change": -sum((x.amount for x in earlier), Decimal(0)), "fixed": True,
                               "removes": [x.line_id for x in earlier], "claim": e.expl_id})
                diags.append(diag("SHIP.ROLLUP.SAME_CHARGE_ADDED", "shipment", {
                    "event": ev_id, "charge": ln.key, "earlier": [_ev(x) for x in earlier], "later": _ev(ln),
                    "default": "added", "other_reading": "the later explanation's amount replaces the earlier ones",
                    **({"replacement_word": e.replacement_word} if e.replacement_word else {}),
                    "same_amount": any(_same_amount(x.amount, ln.amount) for x in earlier),
                    "switch": "rollup.same_charge_later = add"}, "6"))
                continue
            for x in earlier:
                x.status, x.replaced_by, x.event = SUPERSEDED, ln.line_id, ev_id
            events.append({"event": ev_id, "flag": "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", "alt_change": None})
            diags.append(diag("SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", "shipment", {
                "event": ev_id, "charge": ln.key, "replaced": [_ev(x) for x in earlier], "by": _ev(ln),
                "default": "the later explanation's amount counts once",
                **({"replacement_word": e.replacement_word} if e.replacement_word else {})}, "6"))
            if any(tied(x.expl, n) for x in earlier):
                diags.append(diag("SHIP.ROLLUP.ORDER_TIED", "shipment", {
                    "event": ev_id, "explanations": sorted({exps[x.expl].expl_id for x in earlier} | {e.expl_id})}, "6"))
        # rules 7 and 5 against what is still counted
        for ln in mine:
            if ln.status != COUNTED:
                continue
            earlier = [x for x in counted_nontax(n) if x.expl not in dup_of]
            why = [(x, r) for x in earlier if (r := _undecidable(ln, x))]
            if why:
                diags.append(diag("SHIP.ROLLUP.RELATION_UNDECIDED", "shipment", {
                    "line": _ev(ln), "earlier": [_ev(x) | {"why": r} for x, r in why],
                    "default": "added to the earlier lines"}, "6"))
            # task 40: with same_charge_later = add a pair with the same charge already has SAME_CHARGE_ADDED (its
            # evidence says when the amounts are equal); rule 5 then covers the other charges only: one relation, one flag
            same = [x for x in earlier if _same_amount(x.amount, ln.amount)
                    and not (sw["same_charge_later"] == "add" and x.key is not None and x.key == ln.key)]
            if same:
                ev_id = f"E{len(events) + 1}"
                events.append({"event": ev_id, "flag": "SHIP.ROLLUP.SAME_AMOUNT_EARLIER", "alt_change": -ln.amount,
                               "removes": [ln.line_id], "claim": e.expl_id})
                diags.append(diag("SHIP.ROLLUP.SAME_AMOUNT_EARLIER", "shipment", {
                    "event": ev_id, "line": _ev(ln), "earlier": [_ev(x) for x in same],
                    "default": "added", "other_reading": "count the amount once"}, "6"))
    # rule 9 (task 17, D-76): a later counted amount that equals, or is ratio_min..ratio_max times, an amount an earlier
    # explanation read as history. The earlier reading may have missed a claim that the later one restates.
    for n in range(1, len(exps)):
        e = exps[n]
        hist = [(exps[k].expl_id, nid, v) for k in range(n) for nid, v in exps[k].history_amounts if v > 0]
        for ln in e.lines:
            if ln.status != COUNTED or ln.amount <= 0:
                continue
            hits = [(x, nid, str(v)) for x, nid, v in hist if _same_amount(ln.amount, v) or _ratio_ok(ln.amount, v)]
            if hits:
                diags.append(diag("SHIP.ROLLUP.ECHO_OF_HISTORY_AMOUNT", "shipment", {
                    "line": _ev(ln), "earlier_history_amounts": [{"explanation": x, "number_id": i, "amount": a} for x, i, a in hits]}, "6"))
    # rule 3: tax follows its explanation
    for e in exps:
        nontax = [ln for ln in e.lines if not ln.is_tax and ln.status != NOT_COUNTED]
        taxes = [ln for ln in e.lines if ln.is_tax and ln.status == COUNTED]
        gone = [ln for ln in nontax if ln.status == SUPERSEDED]
        if not taxes or not gone:
            continue
        if len(gone) == len(nontax):
            for t in taxes:
                t.status, t.replaced_by, t.event = SUPERSEDED, gone[0].replaced_by, gone[0].event
        else:
            diags.append(diag("SHIP.ROLLUP.TAX_PARTLY_ORPHANED", "shipment", {
                "explanation": e.expl_id, "taxes_kept": [_ev(t) for t in taxes], "replaced": [_ev(x) for x in gone]}, "6"))
    hist = (prior_history or NoPriorHistory()).lookup(shipment_key)
    _history(exps, hist, diags, events)
    lines = [ln for e in exps for ln in e.lines]
    change = sum((ln.amount for ln in lines if ln.status == COUNTED), Decimal(0))
    for ev in events:                 # the other reading of a replacement adds back everything that event replaced
        hit = [ln.amount for ln in lines if ln.event == ev["event"]]
        if ev["flag"] != "SHIP.ROLLUP.SAME_AMOUNT_EARLIER" and not ev.get("fixed") and hit:
            ev["alt_change"] = sum(hit, Decimal(0))
    original = shipment_amount
    alternatives = [{"event": ev["event"], "flag": ev["flag"], "change": str(change + ev["alt_change"]),
                     "new_total": str(original + change + ev["alt_change"]) if original is not None else None}
                    for ev in events]
    lo = change + sum((ev["alt_change"] for ev in events if ev["alt_change"] < 0), Decimal(0))
    hi = change + sum((ev["alt_change"] for ev in events if ev["alt_change"] > 0), Decimal(0))
    for d in diags:                   # every flag that has another reading names its total
        evid = d.evidence.get("event")
        alt = next((a for a in alternatives if a["event"] == evid), None)
        if alt:
            d.evidence["other_reading_change"], d.evidence["other_reading_new_total"] = alt["change"], alt["new_total"]
    by_line = {ln.line_id: ln for ln in lines}
    suggestions = []                  # task 40: what code would have taken out, as suggestions only
    for ev in events:
        rem = [x for x in ev.get("removes") or [] if x in by_line and by_line[x].status == COUNTED]
        if not rem:
            continue
        suggestions.append({"suggestion_id": f"S{len(suggestions) + 1}", "event": ev["event"], "flag": ev["flag"],
                            "strength": ev.get("strength", POSSIBLE), "claim": ev.get("claim"), "removes": rem,
                            "amount": str(-sum((by_line[x].amount for x in rem), Decimal(0))), "counted": False})
    gaps = gap_fields(exps, lines)
    diags += gaps.pop("_diags")
    undecided = [d.evidence for d in diags if d.code == "SHIP.ROLLUP.RELATION_UNDECIDED"]
    flags = flags_from(diags)
    if not sw["notify_on_supersede"]:   # switch: a replacement alone does not send the shipment to a person
        for f in flags:
            if f["code"] in SUPERSEDE_FLAGS and f["severity"] != "info":
                f["severity_before_switch"], f["severity"], f["switch"] = f["severity"], "info", "rollup.notify_on_supersede = false"
                lowered(f)                  # task 28: an info flag carries no review type
        flags.sort(key=lambda f: {"attention": 0, "return": 1, "info": 2}[f["severity"]])   # stable: keeps the group order
    own = recommend(flags)
    worst = min([own["recommendation"]] + [e.recommendation for e in exps], key=REC_ORDER.index)
    return {
        "schema_version": SHIPMENT_SCHEMA_VERSION,
        "shipment_key": shipment_key, **(display or {}),
        "original_amount": str(original) if original is not None else None,
        "explanations": [{"expl_id": e.expl_id, "event_date": e.event_date.isoformat() if e.event_date else None,
                          "first_row": e.first_row, "n_rows": e.n_rows, "n_orders": e.n_orders, "usable": e.usable,
                          "recommendation": e.recommendation} | g for e, g in zip(exps, gaps.pop("per_explanation"))],
        "n_orders": len(set().union(*[e.pks for e in exps])) if exps else 0,
        "lines": [{"line_id": ln.line_id, "explanation": exps[ln.expl].expl_id, "number_id": ln.number_id,
                   "amount": str(ln.amount), "codes": list(ln.codes), "label": ln.label, "is_tax": ln.is_tax,
                   "status": ln.status, "replaced_by": ln.replaced_by, "event": ln.event,
                   "added_by_code": ln.added_by_code} for ln in lines],
        "default_change": str(change),
        "new_total": str(original + change) if original is not None else None,
        "complete": not unusable,
        "other_readings": alternatives,
        "other_readings_range": ({"min_change": str(lo), "max_change": str(hi),
                                  "min_new_total": str(original + lo) if original is not None else None,
                                  "max_new_total": str(original + hi) if original is not None else None}
                                 if events else None),
        **gaps,
        "prior_history": hist,
        "relation_undecided": bool(undecided),
        "relation_suggestions": list(relation_suggestions or []),
        "suggestions": suggestions,
        "flags": flags,
        "shipment_flags_recommendation": own["recommendation"],
        "recommendation": worst,
    }


def rollup_results(results: list[dict], prior_history: "PriorHistory | None" = None,
                   relation_suggestions: dict[str, list[dict]] | None = None) -> list[dict]:
    """Group pipeline results (one per explanation) by shipment and roll each shipment up. Display fields: SAP BOL
    (from the raw row when present). Returns one roll-up per shipment, in order of first appearance.
    `relation_suggestions` maps a shipment key to its suggestions (default: none for every shipment)."""
    by_ship: dict[str, list[dict]] = {}
    for r in results:
        by_ship.setdefault(r["facts"]["source"]["shipment_key"], []).append(r)
    out = []
    for key, rs in by_ship.items():
        s = rs[0]["facts"]["source"]
        amt = s.get("shipment_amount")
        amt = Decimal(str(amt)) if amt not in (None, "", "None") else None
        bol = (s.get("raw") or {}).get("SAP BOL")
        out.append(rollup(key, amt, [explanation_from_result(r) for r in rs], {"sap_bol": bol}, prior_history,
                          (relation_suggestions or {}).get(key)))
    return out
