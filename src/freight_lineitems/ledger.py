"""The processing ledger (task 30 section 4): the roll-up result written as postings. Output layer only.

The roll-up (rollup.py) decides which line counts, which is replaced and which flag is raised; nothing here changes
that. This module rewrites its result in the shape a reviewer reads, the way an accounting system keeps a journal:
a posted entry is never changed, only voided by a later entry of the opposite amount.

Per number of a claim: `handling` (PROCESSED or CONTEXT), `reason` (a key of review_terms.yaml `reasons`) and `what`
(the reading's kind, or STATED_AMOUNT_DUE for display; see `number_rows`).

Per shipment, one ordered ledger: an opening row (the original amount), then claim by claim in roll-up order the
entries of that claim's processing block. Only two actions exist:
 - PROCESS: the claim posts one of its amounts (a credit is negative);
 - VOID: the claim cancels an amount an earlier claim posted (the opposite amount). A claim's VOIDs come before its
   own PROCESS entries.
Conversion of the roll-up line statuses:
 - COUNTED: PROCESS in its own claim.
 - SUPERSEDED (rule 2 same charge, rule 6b ratio of adjacent claims, rule 3 tax following its claim): PROCESS in its
   own claim (it was posted then), and VOID in the claim that holds the line replacing it (`replaced_by`). Trigger:
   `tax_follows` for a tax line, else `same_charge` (SUPERSEDED_SAME_CHARGE) or `ratio` (RATIO_SUPERSEDED), read
   from the event's flag.
 - NOT_COUNTED (rule 6a, another amount of the same claim covers it): context, reason `covered`, no entry.
 - a number with no line: context, `history` (read as billed, paid or deducted) or `not_asked`, no entry.
 - a claim without a usable reading: no entry; the opening row carries the shipment's incomplete state.
Anything the two actions cannot express is not forced: the shipment gets `ledger_complete: false` and the rule is
named in `ledger_problems`; the stored totals stay the ones to show.

Flags (`flag_links`): every shipment flag about two claims gets `review_claim` (the later claim(s) that triggered it,
where a reviewer handles it) and every shipment flag gets `ledger_entry` (the entry ids it is about). Both are lists,
because one flag groups every finding of its code on the shipment. `targets` are not changed.

Every PROCESS and VOID entry has `state` PROPOSED (task 31): the pipeline proposes, a reviewer decides; the review
page shows ACCEPTED or CHANGED on top of it (review_views). The opening row has state null.

A reviewer's corrections that the roll-up cannot express (task 30 section 6) are passed as `adjust` to `build`:
voids removed or added, amounts forced in or out. The roll-up itself always runs first (pipeline.shipments_of).
"""

from __future__ import annotations

from decimal import Decimal

from freight_lineitems.claim import is_history, judgments
from freight_lineitems.terms import CONTEXT, PROCESS, PROCESSED, STATED_DUE_KIND, TERMS, VOID

SHIPMENT_SCHEMA_VERSION = "shipment-output-1.4"   # docs/shipment_output_contract.md (1.2, task 30: the ledger;
                                                  # 1.3, task 32: ledger[].state of task 31; 1.4, task 40: suggestions)
COUNTED, SUPERSEDED, NOT_COUNTED = "COUNTED", "SUPERSEDED", "NOT_COUNTED"
# task 31 section 3: every entry the pipeline writes is a proposal; the review page overlays ACCEPTED or CHANGED
PROPOSED = "PROPOSED"
TRIGGER_OF_FLAG = {"SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE": "same_charge", "SHIP.ROLLUP.RATIO_SUPERSEDED": "ratio"}
# shipment flags about the relation between two claims of the shipment (rollup.py rules 2, 3, 5, 6b, 7, 9, 1 and
# the adjacent-claim cases of the task-25 switches); each finding names the later claim
RELATION_CODES = ("SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", "SHIP.ROLLUP.RATIO_SUPERSEDED", "SHIP.ROLLUP.RATIO_FOR_REVIEW",
                  "SHIP.ROLLUP.RATIO_ADDED", "SHIP.ROLLUP.SAME_AMOUNT_EARLIER", "SHIP.ROLLUP.RELATION_UNDECIDED",
                  "SHIP.ROLLUP.ORDER_TIED", "SHIP.ROLLUP.ECHO_OF_HISTORY_AMOUNT", "SHIP.ROLLUP.TAX_PARTLY_ORPHANED",
                  "SHIP.ROLLUP.SAME_CHARGE_ADDED", "SHIP.ROLLUP.SUSPECTED_DUPLICATE")


def claim_of(line_id: str | None) -> str | None:
    """The claim (explanation id) of a line id `<explanation>:<number id>`."""
    return line_id.rsplit(":", 1)[0] if line_id else None


def _d(x) -> Decimal:
    return Decimal(str(x))


# ---------------------------------------------------------------------------------------------- numbers
def number_handling(j: dict | None, line: dict | None) -> tuple[str, str]:
    """(handling, reason) of one number: `j` the reading's judgment (None when the reading has none for it), `line`
    the roll-up line of this number (None when it has none)."""
    if line is not None and line["status"] in (COUNTED, SUPERSEDED):
        return PROCESSED, ("credit" if _d(line["amount"]) < 0 else "added")
    if line is not None:                              # NOT_COUNTED: rule 6a, another amount of this claim covers it
        return CONTEXT, "covered"
    if j is not None and is_history(j.get("status")):
        return CONTEXT, "history"
    return CONTEXT, "not_asked"


def stated_due_display(kind: str | None, handling: str, is_stated_due: bool) -> tuple[str | None, bool]:
    """(What it is to show, mark) of one number: the stated amount due shows as STATED_AMOUNT_DUE when it is not
    processed; when it is processed its kind stays and the mark 'also the stated amount due' is set."""
    if not is_stated_due:
        return kind, False
    return (kind, True) if handling == PROCESSED else (STATED_DUE_KIND, False)


def number_rows(did: str, reading: dict | None, lines: list[dict], stated_due_id: str | None = None,
                known_ids: set[str] | None = None) -> list[dict]:
    """Handling, reason and What it is of every number of claim `did`: the reading's judgments in reading order,
    then any roll-up line of this claim the reading did not judge. `what` is the reading's kind, except that the
    stated amount due (`stated_due_id`, the reading's own pointer; shown only when it is a number of the claim's
    table, `known_ids`) is shown as STATED_AMOUNT_DUE when it is not processed; when it is processed the kind stays
    and `stated_amount_due` is true (the page adds a small mark)."""
    by_num = {ln["number_id"]: ln for ln in lines if ln["explanation"] == did}
    out, seen = [], set()
    js = judgments(reading) if reading else []
    for j in js:
        nid = j.get("id")
        if nid is None or nid in seen:
            continue
        seen.add(nid)
        h, r = number_handling(j, by_num.get(nid))
        out.append({"number_id": nid, "handling": h, "reason": r, "what": j.get("kind")})
    for nid, ln in by_num.items():
        if nid not in seen:
            h, r = number_handling(None, ln)
            out.append({"number_id": nid, "handling": h, "reason": r, "what": None})
    for row in out:
        due = bool(stated_due_id) and row["number_id"] == stated_due_id and (known_ids is None or stated_due_id in known_ids)
        row["what"], row["stated_amount_due"] = stated_due_display(row["what"], row["handling"], due)
    return out


# ---------------------------------------------------------------------------------------------- the ledger
def _entry(eid: int, claim: str, action: str, amount: Decimal, ln: dict, **kw) -> dict:
    return {"entry_id": f"L{eid}", "claim": claim, "action": action, "amount": str(amount),
            "line_id": ln["line_id"], "number_id": ln["number_id"], "charge": list(ln.get("codes") or []),
            "voids_entry": kw.get("voids_entry"), "trigger": kw.get("trigger"), "flag": kw.get("flag"),
            "event": kw.get("event"), "by_code": bool(ln.get("added_by_code")), "by_reviewer": kw.get("by_reviewer", False),
            "running_change": None, "balance": None, "state": PROPOSED}


def build(ship: dict, adjust: dict | None = None) -> dict:
    """The ledger of one roll-up result. `adjust` (reviewer corrections the roll-up cannot express; all optional):
    `void_remove` line ids whose VOID is dropped (the line stays processed), `void_add` list of (claim, line id) VOIDs
    the reviewer adds (trigger `reviewer`), `force_in` {line id: line dict} amounts the reviewer processes although the
    roll-up did not, `force_out` line ids the reviewer keeps as context although the roll-up processed them.
    Returns {"ledger": rows, "ledger_complete", "ledger_problems", "change", "new_total", "process_entry" (line id ->
    entry id of its PROCESS), "void_entry" (line id -> entry id of the VOID of it)}."""
    adj = adjust or {}
    v_remove, v_add = set(adj.get("void_remove") or ()), list(adj.get("void_add") or ())
    f_in, f_out = dict(adj.get("force_in") or {}), set(adj.get("force_out") or ())
    lines = list(ship.get("lines") or [])
    by_id = {ln["line_id"]: ln for ln in lines}
    order = [e["expl_id"] for e in ship.get("explanations") or []]
    pos = {d: k for k, d in enumerate(order)}
    flag_of_event = {a["event"]: a["flag"] for a in ship.get("other_readings") or []}
    original = _d(ship["original_amount"]) if ship.get("original_amount") not in (None, "", "None") else None
    problems: list[str] = []
    for ln in lines:                               # what two actions cannot express
        rb = claim_of(ln.get("replaced_by"))
        if ln["status"] == NOT_COUNTED and rb != ln["explanation"]:
            problems.append(f"rule 6a: {ln['line_id']} is covered by a line of another claim ({ln.get('replaced_by')})")
        if ln["status"] == SUPERSEDED:
            if rb not in pos or ln["explanation"] not in pos or pos[rb] <= pos[ln["explanation"]]:
                problems.append(f"replacement: {ln['line_id']} is replaced by {ln.get('replaced_by')}, not a line of a later claim")
            elif not ln.get("is_tax") and flag_of_event.get(ln.get("event")) not in TRIGGER_OF_FLAG:
                problems.append(f"replacement: {ln['line_id']} has no replacement event the ledger knows "
                                f"({flag_of_event.get(ln.get('event'))})")
    no_reading = [e["expl_id"] for e in ship.get("explanations") or [] if not e.get("usable", True)]
    rows: list[dict] = [{"entry_id": "L0", "claim": None, "action": None, "row": "OPENING", "amount": None,
                         "line_id": None, "number_id": None, "charge": [], "voids_entry": None, "trigger": None,
                         "flag": None, "event": None, "by_code": False, "by_reviewer": False,
                         "running_change": "0", "balance": str(original) if original is not None else None,
                         "state": None, "complete": not no_reading, "claims_without_reading": no_reading}]
    process_entry: dict[str, str] = {}
    void_entry: dict[str, str] = {}
    n = 0
    for did in order:
        # VOIDs of this claim: roll-up replacements whose replacing line is in this claim, then the reviewer's
        voids = [(ln, None) for ln in lines if ln["status"] == SUPERSEDED and claim_of(ln.get("replaced_by")) == did
                 and ln["explanation"] != did and ln["line_id"] not in v_remove and ln["line_id"] not in f_out
                 and ln.get("replaced_by") not in f_out]     # a replacing amount kept as context voids nothing
        voids += [(by_id[lid], "reviewer") for c, lid in v_add if c == did and lid in by_id]
        for ln, trig in voids:
            pe = process_entry.get(ln["line_id"])
            if pe is None or ln["line_id"] in void_entry:
                problems.append(f"void: {ln['line_id']} has no earlier active entry to void (claim {did})")
                continue
            if trig is None:
                trig = "tax_follows" if ln.get("is_tax") else TRIGGER_OF_FLAG.get(flag_of_event.get(ln.get("event")))
            n += 1
            e = _entry(n, did, VOID, -_d(ln["amount"]), ln, voids_entry=pe, trigger=trig,
                       flag=flag_of_event.get(ln.get("event")) if trig != "reviewer" else None,
                       event=ln.get("event") if trig != "reviewer" else None, by_reviewer=trig == "reviewer")
            rows.append(e)
            void_entry[ln["line_id"]] = e["entry_id"]
        mine = [ln for ln in lines if ln["explanation"] == did and ln["status"] in (COUNTED, SUPERSEDED)
                and ln["line_id"] not in f_out]
        mine += [ln for lid, ln in f_in.items() if claim_of(lid) == did
                 and not (lid in by_id and by_id[lid]["status"] in (COUNTED, SUPERSEDED) and lid not in f_out)]
        for ln in mine:
            n += 1
            e = _entry(n, did, PROCESS, _d(ln["amount"]), ln, by_reviewer=ln["line_id"] in f_in)
            rows.append(e)
            process_entry[ln["line_id"]] = e["entry_id"]
    run = Decimal("0")
    for e in rows[1:]:
        run += _d(e["amount"])
        e["running_change"] = str(run)
        e["balance"] = str(original + run) if original is not None else None
    return {"ledger": rows, "ledger_complete": not problems, "ledger_problems": problems, "change": run,
            "new_total": (original + run) if original is not None else None, "process_entry": process_entry,
            "void_entry": void_entry}


# ---------------------------------------------------------------------------------------------- flags
def _ln_id(ev) -> str | None:
    return ev.get("line_id") if isinstance(ev, dict) else None


def _finding_links(code: str, ev: dict, ship: dict, built: dict) -> tuple[list[str], list[str]]:
    """(later claims, entry ids) of one finding of a shipment flag."""
    lines = {ln["line_id"]: ln for ln in ship.get("lines") or []}
    order = [e["expl_id"] for e in ship.get("explanations") or []]
    pe, ve = built["process_entry"], built["void_entry"]
    rows = built["ledger"]

    def voids_of_event(evid):
        return [r["entry_id"] for r in rows if r["action"] == VOID and r["event"] == evid and evid]

    def proc(lid):
        return [pe[lid]] if lid in pe else []

    def num(e, key):
        return f"{e['explanation']}:{e[key]}" if e.get("explanation") and e.get(key) else None
    claims: list[str] = []
    entries: list[str] = []
    one = ev.get("case") == "balance_due_in_one_explanation"
    if code in ("SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE", "SHIP.ROLLUP.RATIO_SUPERSEDED") and not one:
        claims, entries = [claim_of(_ln_id(ev.get("by")))], voids_of_event(ev.get("event"))
    elif one:                                     # 6a / switches inside one claim: the BALANCE DUE amount
        claims = [ev.get("explanation")]
        for key in ("balance_due_number", "earlier_number"):
            entries += proc(num(ev, key))
    elif code in ("SHIP.ROLLUP.RATIO_FOR_REVIEW", "SHIP.ROLLUP.RATIO_ADDED", "SHIP.ROLLUP.SAME_CHARGE_ADDED"):
        claims, entries = [claim_of(_ln_id(ev.get("later")))], proc(_ln_id(ev.get("later")))
    elif code == "SHIP.ROLLUP.SUSPECTED_DUPLICATE":   # task 40: on the later claim, about its own entries
        claims = [ev.get("explanation")]
        for x in ev.get("lines") or []:
            entries += proc(_ln_id(x))
    elif code == "SHIP.ROLLUP.ORDER_TIED":
        ex = [x for x in ev.get("explanations") or [] if x in order]
        claims = [max(ex, key=order.index)] if ex else []
        entries = voids_of_event(ev.get("event"))
    elif code == "SHIP.ROLLUP.TAX_PARTLY_ORPHANED":
        reps = [lines[_ln_id(x)] for x in ev.get("replaced") or [] if _ln_id(x) in lines]
        claims = [claim_of(ln.get("replaced_by")) for ln in reps]
        entries = [ve[ln["line_id"]] for ln in reps if ln["line_id"] in ve]
    elif code in RELATION_CODES:                  # SAME_AMOUNT_EARLIER, RELATION_UNDECIDED, ECHO_OF_HISTORY_AMOUNT
        claims, entries = [claim_of(_ln_id(ev.get("line")))], proc(_ln_id(ev.get("line")))
    else:                                         # not about two claims: the entries of the lines it points at
        if _ln_id(ev.get("line")):
            entries = proc(_ln_id(ev.get("line")))
        for key in ("balance_due_number",):
            entries += proc(num(ev, key))
        model, code_side = set(ev.get("model_counted") or []), set(ev.get("code_counted") or ev.get("code_expects") or [])
        for nid in sorted(model ^ code_side):
            entries += proc(num({**ev, "n": nid}, "n"))
    return [c for c in claims if c], entries


def flag_links(ship: dict, built: dict) -> list[dict]:
    """Per shipment flag (in the flag order): {"review_claim": [claim ids, roll-up order] for flags about two claims,
    else [], "ledger_entry": [entry ids]}. Also fills `flag` and `event` of the PROCESS entries a flag is about (the
    first flag in flag order wins; a VOID keeps its own replacement flag)."""
    order = [e["expl_id"] for e in ship.get("explanations") or []]
    rows = {r["entry_id"]: r for r in built["ledger"]}
    out = []
    for f in ship.get("flags") or []:
        claims, entries = [], []
        for ev in f.get("evidence") or []:
            if not isinstance(ev, dict):
                continue
            c, e = _finding_links(f["code"], ev, ship, built)
            claims += c
            entries += e
            for eid in e:
                r = rows[eid]
                if r["action"] == PROCESS and r["flag"] is None:
                    r["flag"], r["event"] = f["code"], ev.get("event")
        rc = sorted(set(claims), key=lambda x: order.index(x) if x in order else len(order)) \
            if f["code"] in RELATION_CODES else []
        out.append({"review_claim": rc, "ledger_entry": list(dict.fromkeys(entries))})
    return out


def flag_claims(ship: dict, flag: dict) -> list[str]:
    """The claims a shipment flag is shown on: its `review_claim` when it has one (task 30: a flag about two claims
    belongs to the later one), else every claim its targets point at."""
    if flag.get("review_claim"):
        return list(flag["review_claim"])
    out = []
    for t in flag.get("targets") or []:
        d = t.get("explanation") or claim_of(t.get("line_id"))
        if d and d not in out:
            out.append(d)
    return out


# ---------------------------------------------------------------------------------------------- suggestions
def suggestion_key(sug: dict) -> str:
    """Identity of a suggestion that stays the same when the shipment is recomputed: its flag code and the lines it
    would take out (event and suggestion ids are renumbered by a recomputation)."""
    return sug["flag"] + "|" + ",".join(sorted(sug["removes"]))


def annotate_suggestions(ship: dict, built: dict) -> None:
    """Task 40: fill each roll-up suggestion (rollup.py `suggestions`: a relation whose other reading leaves counted
    lines out), in place, with what a reviewer reads: `key` (suggestion_key), `review_type` (the type of its flag, so
    the row has that type's colour), `strength_label`, `reason` (review_terms.yaml `suggestions.reasons`, filled with
    claim numbers and the amount), `ledger_entry` (the PROCESS entries it would take out) and `claim_no`. A
    suggestion never changes a total: `counted` is false until a reviewer confirms it on the review page."""
    cfg = TERMS["suggestions"]
    order = [e["expl_id"] for e in ship.get("explanations") or []]
    no = {d: k + 1 for k, d in enumerate(order)}
    flags = {f["code"]: f for f in ship.get("flags") or []}
    for sug in ship.get("suggestions") or []:
        f = flags.get(sug["flag"]) or {}
        ev = next((e for e in f.get("evidence") or [] if isinstance(e, dict) and e.get("event") == sug["event"]), {})
        others = [ev["duplicate_of"]] if ev.get("duplicate_of") else \
            [claim_of(_ln_id(x)) for x in (ev.get("earlier") if isinstance(ev.get("earlier"), list) else [ev.get("earlier")])
             if _ln_id(x)]
        others = sorted({no[c] for c in others if c in no and c != sug["claim"]})
        case = ev.get("case")
        tmpl = cfg["reasons"].get(f"{sug['flag']}:{case}") or cfg["reasons"].get(sug["flag"]) or cfg["reasons"]["default"]
        amount = f"{abs(_d(sug['amount'])):,.2f}"
        sug["key"] = suggestion_key(sug)
        sug["review_type"] = f.get("review_type")
        sug["strength_label"] = cfg["strength"][sug["strength"]]["label"]
        sug["claim_no"] = no.get(sug["claim"])
        sug["reason"] = tmpl.format(claim=no.get(sug["claim"], "?"), other=" and ".join(map(str, others)) or "?",
                                    amount=amount, minutes=ev.get("minutes_apart", "?"))
        sug["ledger_entry"] = [built["process_entry"][x] for x in sug["removes"] if x in built["process_entry"]]


# ---------------------------------------------------------------------------------------------- outputs
def annotate_shipment(ship: dict, results_by_id: dict[str, dict] | None = None) -> dict:
    """Add the ledger fields to one roll-up result, in place (only additions; no existing field changes except
    `schema_version`): `ledger`, `ledger_complete`, `ledger_problems`; per line `handling`, `reason`, `what`; per
    flag `review_claim`, `ledger_entry`. `results_by_id` (explanation id -> pipeline result) gives each line's kind."""
    built = build(ship)
    links = flag_links(ship, built)
    for f, ln in zip(ship.get("flags") or [], links):
        f["review_claim"], f["ledger_entry"] = ln["review_claim"], ln["ledger_entry"]
    kinds: dict[str, str] = {}
    for did, r in (results_by_id or {}).items():
        reading = (r.get("facts") or {}).get("reading")
        for j in judgments(reading) if reading else []:
            kinds[f"{did}:{j.get('id')}"] = j.get("kind")
    for ln in ship.get("lines") or []:
        ln["handling"], ln["reason"] = number_handling(None, ln)
        ln["what"] = kinds.get(ln["line_id"])
    annotate_suggestions(ship, built)
    ship["schema_version"] = SHIPMENT_SCHEMA_VERSION
    ship["ledger"], ship["ledger_complete"], ship["ledger_problems"] = \
        built["ledger"], built["ledger_complete"], built["ledger_problems"]
    return ship


def parse_state(result: dict, ship_flags: list[dict] | None = None) -> str:
    """PARSED, PARSED_FLAGGED or NO_READING of one claim, as the review page's parse status: no usable reading (or a
    No-reading flag) -> NO_READING; any typed flag of its own, or a shipment flag shown on it -> PARSED_FLAGGED."""
    f = result.get("facts") or {}
    own = [x for x in (result.get("judgment") or {}).get("flags") or [] if x.get("review_type")]
    shown = [x for x in ship_flags or [] if x.get("review_type")]
    if f.get("parse_status") != "PASSED_CHECKS" or not f.get("reading") or \
            any(x["review_type"] == "NO_READING" for x in own + shown):
        return "NO_READING"
    return "PARSED_FLAGGED" if own or shown else "PARSED"


def annotate_results(results: list[dict], ships: list[dict]) -> list[dict]:
    """Add to every claim's result, in place: `facts.number_handling` (handling, reason, what of every number) and
    `judgment.parse_state`. The reading itself is not touched. `ships` must already be annotated."""
    ship_of: dict[str, dict] = {}
    for sh in ships:
        for e in sh.get("explanations") or []:
            ship_of[e["expl_id"]] = sh
    for r in results:
        did = r["record_id"]
        f = r["facts"]
        sh = ship_of.get(did)
        lines = (sh or {}).get("lines") or []
        sad = f.get("stated_amount_due") or {}
        known = {n["id"] for n in (f.get("number_table") or {}).get("numbers") or []} | \
                {u["id"] for u in (f.get("number_table") or {}).get("unrecognized") or []}
        usable = f.get("parse_status") == "PASSED_CHECKS" and bool(f.get("reading"))
        f["number_handling"] = number_rows(did, f.get("reading") if usable else None, lines,
                                           sad.get("number_id"), known)
        shown = [x for x in (sh or {}).get("flags") or [] if did in flag_claims(sh, x)]
        r["judgment"]["parse_state"] = parse_state(r, shown)
    return results


def check(ship: dict, built: dict | None = None) -> list[str]:
    """The four required properties (task 30 section 4), for a roll-up result without reviewer corrections.
    Returns the violations (empty when all hold); property 4 (same input, same bytes) is checked by the caller."""
    b = built or build(ship)
    rows = b["ledger"]
    bad = []
    last = rows[-1]
    if ship.get("new_total") is not None:
        if last["balance"] is None or _d(last["balance"]) != _d(ship["new_total"]):
            bad.append(f"1: last balance {last['balance']} != new total {ship['new_total']}")
    if _d(last["running_change"]) != _d(ship["default_change"]):
        bad.append(f"1: change {last['running_change']} != default change {ship['default_change']}")
    seen: dict[str, dict] = {}
    voided: set[str] = set()
    for r in rows[1:]:
        if r["action"] == PROCESS:
            seen[r["entry_id"]] = r
        elif r["action"] == VOID:
            p = seen.get(r["voids_entry"])
            if p is None or r["voids_entry"] in voided or _d(p["amount"]) != -_d(r["amount"]) or p["line_id"] != r["line_id"]:
                bad.append(f"2: {r['entry_id']} does not void one earlier active PROCESS of the same line")
            voided.add(r["voids_entry"])
        else:
            bad.append(f"action {r['action']!r} of {r['entry_id']}")
    active = {r["line_id"] for eid, r in seen.items() if eid not in voided}
    counted = {ln["line_id"] for ln in ship.get("lines") or [] if ln["status"] == COUNTED}
    if active != counted:
        bad.append(f"3: active PROCESS lines differ from COUNTED lines ({sorted(active ^ counted)})")
    return bad
