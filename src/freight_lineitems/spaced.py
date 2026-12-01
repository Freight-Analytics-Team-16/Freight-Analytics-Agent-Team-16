"""Digits separated by spaces (task 43): code finds them, a model call says which kind each one is, code applies it.

Before task 43 the parser joined digit groups across spaces ('8 400.00' -> 8400.00) and every counted amount
written that way got a fixed 'two readings' flag, however clear the text was. Now:

1. `candidates` (code): every place in the text where digit groups are separated only by spaces. That is a number
   token the parser joined across spaces ('$ 8 400.00', '20 000'), or neighbouring number tokens with only spaces
   between them ('400 00', '$8 $400.00'). Dates, times and codes that mix letters and digits are claimed by the
   parser by their own shape (slashes, colons, letters) and are not candidates.
2. `classify` (one model call per claim that has candidates, after screening, before the reading): the model sees
   the redacted text with each candidate marked and answers through `submit_spaced_numbers` only, one category per
   candidate with a verbatim evidence phrase and a one-sentence reason. Code checks every answer against the text
   (the evidence must be in the text; a split must cut the written digits at their spaces, digit for digit; the
   category must fit the writing) and returns errors once for a resubmission.
3. `forced_spans` (code): how each category changes the number table, which is then built again
   (numbers.parse(forced=...)) before the reading:
   - ONE_NUMBER (the space is a thousands separator or a stray space): one number, digits joined;
   - DECIMAL_POINT_AS_SPACE ('400 00' is 400.00): one number with two decimals;
   - TWO_AMOUNTS ('$8 $400.00'), QUANTITY_AND_AMOUNT ('8 400.00' = 8 pieces, 400.00), NUMBER_AND_AMOUNT (a
     reference, date or measure written next to an amount): one number per part, each read normally;
   - NOT_MONEY (references, dates or times, measures such as '40 000 LBS'): the parser's table is kept; context only;
   - UNDECIDED: the parser's table is kept and the claim goes to a person (NUM.SPACE.UNDECIDED, 'two readings').
4. The reading model gets the decisions in its input (`LLMInput.spaced_numbers`, only when the claim has
   candidates, so the input of every other claim is unchanged) and reads the table as usual. After the reading,
   `disagreements` flags a part the reading treats differently from the decision (NUM.SPACE.READING_DISAGREES).

A claim whose candidates could not be classified (no answer, an answer still wrong after the resubmission, a run
without model calls) keeps the parser's table and gets NUM.SPACE.NOT_CLASSIFIED for each candidate. Nothing here
decides whether a charge should be paid.
"""

from __future__ import annotations

import json
import re
import time
from decimal import Decimal

import anthropic

from freight_lineitems.budget import UsageBook
from freight_lineitems.config import ROOT, RULES
from freight_lineitems.numbers import _next_word
from freight_lineitems.schemas import Diagnostic, ParseResult

SKILL_PATH = ROOT / "skill" / "reading-spaced-numbers" / "SKILL.md"
CFG = RULES["spaced_numbers"]

ONE_NUMBER, DECIMAL, TWO_AMOUNTS, REPEAT, QTY_AMOUNT, NUM_AMOUNT, NOT_MONEY, UNDECIDED = (
    "ONE_NUMBER", "DECIMAL_POINT_AS_SPACE", "TWO_AMOUNTS", "SAME_AMOUNT_TWICE", "QUANTITY_AND_AMOUNT",
    "NUMBER_AND_AMOUNT", "NOT_MONEY", "UNDECIDED")
# SAME_AMOUNT_TWICE (task 43, found in the public mock: '69.00 $ 69.00' is one 69.00 charge): one amount written
# twice or more side by side; one number for the whole place, with the value every part has
CATEGORIES = [ONE_NUMBER, DECIMAL, TWO_AMOUNTS, REPEAT, QTY_AMOUNT, NUM_AMOUNT, NOT_MONEY, UNDECIDED]
SPLITS = (TWO_AMOUNTS, QTY_AMOUNT, NUM_AMOUNT)          # one number per part
JOINS = (ONE_NUMBER, DECIMAL, REPEAT)                   # one number for the whole candidate
NEEDS_PARTS = (*SPLITS, REPEAT)
NOT_MONEY_KINDS = ["REFERENCE", "DATE_OR_TIME", "MEASURE"]
ROLES = ["AMOUNT", "QUANTITY", *NOT_MONEY_KINDS]
CONTEXT_ROLES = {"QUANTITY", *NOT_MONEY_KINDS}           # never counted in a total
UNIT_CONFLICT = set(RULES["number_features"]["money_unit_conflicts"])   # as checks.UNIT_CONFLICT
# the number (the part) as the default parser would write it: optional '$', digits, thousands groups, decimals
_PART_RE = re.compile(r"(?:\$ ?)?(?:\d[\d,]*(?: \d{3})*(?:\.\d+)?|\.\d+)")
_GAP_RE = re.compile(r" +")


# --------------------------------------------------------------------------------------------- 1. candidates

def candidates(p: ParseResult, text: str) -> list[dict]:
    """Every stretch of digit groups separated only by spaces, in text order, as
    {id 'S1'.., raw, span, number_ids (ids in `p`), groups (the space-separated pieces of raw)}.
    A candidate is one token joined across spaces, or a run of neighbouring tokens with only spaces between them."""
    toks = sorted(p.numbers, key=lambda n: n.span)
    runs: list[list] = []
    for n in toks:
        if runs and _GAP_RE.fullmatch(text[runs[-1][-1].span[1]:n.span[0]] or "x"):
            runs[-1].append(n)
        else:
            runs.append([n])
    out = []
    for run in runs:
        if len(run) == 1 and not run[0].space_merged:
            continue
        a, b = run[0].span[0], run[-1].span[1]
        raw = text[a:b]
        out.append({"id": f"S{len(out) + 1}", "raw": raw, "span": [a, b], "number_ids": [n.id for n in run],
                    "groups": _groups(raw)})
    return out


def _groups(raw: str) -> list[str]:
    """'$ 8 400.00' -> ['$ 8', '400.00']: pieces between spaces, a lone '$' kept with the digits after it."""
    out: list[str] = []
    for w in raw.split(" "):
        if out and out[-1] in ("$",):
            out[-1] += " " + w
        else:
            out.append(w)
    return out


_MARK_RE = re.compile(r"\[S\d+ ([^\]]*)\]")


def unmark(phrase: str | None) -> str | None:
    """A phrase copied from the marked text with its marks ('[S1 9 642] LBS' -> '9 642 LBS'); checked against the
    text without them."""
    return _MARK_RE.sub(r"\1", phrase) if phrase else phrase


def marked_text(text: str, cands: list[dict]) -> str:
    """The text with each candidate written as '[S1 8 400.00]'."""
    out, pos = [], 0
    for c in cands:
        a, b = c["span"]
        out += [text[pos:a], f"[{c['id']} {c['raw']}]"]
        pos = b
    return "".join(out + [text[pos:]])


# --------------------------------------------------------------------------------------------- 2. the model call

_NULL_STR = {"anyOf": [{"type": "string"}, {"type": "null"}]}
SUBMIT_SPACED = {
    "name": "submit_spaced_numbers",
    "strict": True,
    "description": (
        "Submit how each marked place of digits separated by spaces is read. This is the ONLY way to answer: nothing "
        "you write as plain text is recorded.\n\n"
        "What it does: records one category per marked place ([S1 ...], [S2 ...]). Code then builds the number table "
        "of the explanation from your categories, and the explanation is read and reviewed as usual. UNDECIDED sends "
        "the place to a person.\n"
        "When to use: once, after reading the whole text, with exactly one entry per marked place.\n"
        "Arguments: readings, one per place: id (the place id, 'S1'); category (ONE_NUMBER, DECIMAL_POINT_AS_SPACE, "
        "TWO_AMOUNTS, SAME_AMOUNT_TWICE, QUANTITY_AND_AMOUNT, NUMBER_AND_AMOUNT, NOT_MONEY, UNDECIDED); not_money_kind (REFERENCE, "
        "DATE_OR_TIME or MEASURE when the category is NOT_MONEY, else null; ignored otherwise); parts (for TWO_AMOUNTS, "
        "SAME_AMOUNT_TWICE, QUANTITY_AND_AMOUNT and NUMBER_AND_AMOUNT: the place cut at its spaces into numbers, each {text, role} with "
        "text copied exactly as written and role AMOUNT, QUANTITY, REFERENCE, DATE_OR_TIME or MEASURE; else null, and "
        "ignored); "
        "evidence_phrase (the shortest words copied exactly from the text that decide the category); reason (one "
        "plain sentence a reviewer can follow; for UNDECIDED, what the two readings are).\n"
        "Returns: {recorded: true}; or {recorded: false, errors} naming each place whose answer does not fit the "
        "text (evidence not found, parts that do not cut the written digits at their spaces, a category that cannot "
        "apply to how the digits are written, a missing or extra place).\n"
        "Failure modes: one resubmission is allowed after errors; a place still wrong after it is treated as not "
        "classified and goes to a person."),
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["readings"],
        "properties": {"readings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "category", "not_money_kind", "parts", "evidence_phrase", "reason"],
            "properties": {
                "id": {"type": "string"},
                "category": {"type": "string", "enum": CATEGORIES},
                "not_money_kind": {"anyOf": [{"type": "string", "enum": NOT_MONEY_KINDS}, {"type": "null"}]},
                "parts": {"anyOf": [{"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["text", "role"],
                    "properties": {"text": {"type": "string"}, "role": {"type": "string", "enum": ROLES}}}},
                    {"type": "null"}]},
                "evidence_phrase": {"type": "string"},
                "reason": {"type": "string"}}}}}},
}
SPACED_TOOLS = [SUBMIT_SPACED]


def system_prompt() -> str:
    return SKILL_PATH.read_text()


def _digits_ok_for_join(raw: str) -> bool:
    """ONE_NUMBER: no '$' after the first group and at most one decimal point, in the last group."""
    body = raw[1:].lstrip(" ") if raw.startswith("$") else raw
    if "$" in body:
        return False
    return re.fullmatch(r"\d[\d,]*(?: \d[\d,]*)*(?: ?\.\d+)?", body) is not None   # '400 .00': a stray space


def _decimal_ok(raw: str) -> bool:
    """DECIMAL_POINT_AS_SPACE: no '$' after the first group, no decimal point, the last group exactly two digits."""
    body = raw[1:].lstrip(" ") if raw.startswith("$") else raw
    return "$" not in body and re.fullmatch(r"\d[\d,]*(?: \d[\d,]*)* \d{2}", body) is not None


def check_reading(r: dict, cand: dict, text: str) -> list[str]:
    """Why one entry of submit_spaced_numbers does not fit its candidate (empty: it does)."""
    from freight_lineitems.checks import phrase_found
    errs = []
    cat, raw = r.get("category"), cand["raw"]
    if cat not in CATEGORIES:
        return [f"category must be one of {CATEGORIES}"]
    if not (r.get("reason") or "").strip():
        errs.append("reason is empty: say in one sentence why")
    if not phrase_found(unmark(r.get("evidence_phrase")), text):
        errs.append("evidence_phrase is not found in the text; copy the words exactly as written")
    # fields that do not apply to the category (a kind on a money category, parts on a join, NOT_MONEY or UNDECIDED)
    # change nothing code does and are ignored, not refused
    if cat == NOT_MONEY and r.get("not_money_kind") not in NOT_MONEY_KINDS:
        errs.append(f"not_money_kind is required for NOT_MONEY: one of {NOT_MONEY_KINDS}")
    parts = r.get("parts")
    after = _next_word(text, cand["span"][1])
    last_role = "AMOUNT" if cat in JOINS else ((parts or [{}])[-1] or {}).get("role") if cat in SPLITS else None
    if cat == REPEAT:
        last_role = "AMOUNT"
    if after in UNIT_CONFLICT and last_role == "AMOUNT":
        # the same rule as the reading's NUM.JUDGMENT.UNIT_CONFLICT: a number followed by a unit word is not money
        errs.append(f"'{raw}' is followed by {after}: the number before a unit is not an amount (NOT_MONEY with "
                    "MEASURE, a QUANTITY or MEASURE part, or UNDECIDED)")
    if cat not in NEEDS_PARTS:
        if cat == ONE_NUMBER and not _digits_ok_for_join(raw):
            errs.append(f"'{raw}' cannot be one number: it has a '$' inside or more than one decimal point")
        if cat == DECIMAL and not _decimal_ok(raw):
            errs.append(f"'{raw}' cannot have a decimal point written as a space: that needs no '.' and a last "
                        "group of exactly two digits")
        return errs
    if not parts or len(parts) < 2:
        return errs + [f"{cat} needs parts: the place cut at its spaces into two or more numbers"]
    texts = [str(x.get("text") or "") for x in parts]
    if " ".join(texts) != raw or any(t != t.strip() or not t for t in texts):
        errs.append(f"parts {texts} must be '{raw}' cut at its spaces, every character in order")
    elif any(_PART_RE.fullmatch(t) is None for t in texts):
        errs.append(f"each part must be one number as written ({texts})")
    roles = [x.get("role") for x in parts]
    if any(x not in ROLES for x in roles):
        errs.append(f"role must be one of {ROLES}")
    elif cat in (TWO_AMOUNTS, REPEAT) and set(roles) != {"AMOUNT"}:
        errs.append(f"{cat}: every part has role AMOUNT")
    elif cat == REPEAT and not errs and len({_part_value(t) for t in texts}) != 1:
        errs.append(f"SAME_AMOUNT_TWICE: the parts {texts} are not the same amount")
    elif cat == QTY_AMOUNT and not ("AMOUNT" in roles and "QUANTITY" in roles and set(roles) <= {"AMOUNT", "QUANTITY"}):
        errs.append("QUANTITY_AND_AMOUNT: at least one QUANTITY part and one AMOUNT part, no other role")
    elif cat == NUM_AMOUNT and not ("AMOUNT" in roles and set(roles) & set(NOT_MONEY_KINDS) and "QUANTITY" not in roles):
        errs.append("NUMBER_AND_AMOUNT: at least one AMOUNT part and one REFERENCE, DATE_OR_TIME or MEASURE part")
    return errs


def validate(args: dict, cands: list[dict], text: str) -> dict[str, list[str]]:
    """Errors per candidate id ('_' for the answer as a whole); empty dict: every entry fits."""
    by_id = {c["id"]: c for c in cands}
    out: dict[str, list[str]] = {}
    seen: dict[str, int] = {}
    entries = args.get("readings") if isinstance(args, dict) else None
    if not isinstance(entries, list):
        entries = []
        out["_"] = ["readings must be a list with one object per marked place"]
    for r in entries:
        if not isinstance(r, dict):
            out.setdefault("_", []).append(f"each entry of readings must be an object, not {type(r).__name__}")
            continue
        i = r.get("id")
        seen[i] = seen.get(i, 0) + 1
        if i not in by_id:
            out.setdefault("_", []).append(f"unknown place id {i!r}; the marked places are {list(by_id)}")
            continue
        e = check_reading(r, by_id[i], text)
        if e:
            out[i] = e
    for i in by_id:
        if seen.get(i, 0) == 0:
            out.setdefault(i, []).append("no entry for this place; give exactly one")
        elif seen[i] > 1:
            out.setdefault(i, []).append("more than one entry for this place; give exactly one")
    return out


def classify(text: str, cands: list[dict], client: anthropic.Anthropic, req_kw: dict, book: UsageBook) -> dict:
    """One model call (with at most `max_retries` resubmissions) for the candidates of one claim. Returns
    {readings: {id: entry that fits} , errors: {id: [..]} for entries that never fit, calls, error}."""
    user = ("Here is one carrier explanation. Each marked place [S1 ...] has digits separated by spaces. Say how each "
            "place is read and submit it with submit_spaced_numbers.\n\n<explanation>\n" + marked_text(text, cands) +
            "\n</explanation>\n\n<places>\n" +
            json.dumps([{"id": c["id"], "raw": c["raw"], "groups": c["groups"]} for c in cands], ensure_ascii=False) +
            "\n</places>")
    messages: list[dict] = [{"role": "user", "content": [{"type": "text", "text": user}]}]
    system = [{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}]
    kw = dict(req_kw) | {"max_tokens": CFG["max_tokens"]}
    calls: list[dict] = []
    readings: dict[str, dict] = {}
    errors: dict[str, list[str]] = {}
    error, retries, nudged, answered = None, 0, False, False
    for turn in range(CFG["max_turns"]):
        t0 = time.time()
        try:
            resp = client.messages.create(system=system, tools=SPACED_TOOLS, messages=messages, **kw)
        except anthropic.APIError as e:
            error = f"{type(e).__name__}: {str(e)[:200]}"
            break
        book.add(resp.model, resp.usage)
        calls.append({"turn": turn, "model": resp.model, "stop_reason": resp.stop_reason,
                      "seconds": round(time.time() - t0, 2), "usage": resp.usage.model_dump(mode="json"),
                      "content": [b.model_dump(mode="json", exclude_none=True) for b in resp.content]})
        if resp.stop_reason == "refusal":
            error = "refusal"
            break
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            if nudged:
                error = "no submit_spaced_numbers call"
                break
            nudged = True
            messages.append({"role": "user", "content": [{"type": "text", "text": "Answer with submit_spaced_numbers."}]})
            continue
        out, done = [], False
        for b in uses:
            if b.name != "submit_spaced_numbers":
                out.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps({"error": f"unknown tool {b.name}"})})
                continue
            answered = True
            args = dict(b.input) if isinstance(b.input, dict) else {}
            errs = validate(args, cands, text)
            entries = args.get("readings") if isinstance(args.get("readings"), list) else []
            for r in entries:                         # keep every entry that fits, from the latest answer
                if isinstance(r, dict) and r.get("id") in {c["id"] for c in cands} and r.get("id") not in errs:
                    readings[r["id"]] = dict(r)
            errors = {i: e for i, e in errs.items() if i not in readings or i == "_"}
            if not errs or retries >= CFG["max_retries"]:
                out.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps({"recorded": True})})
                done = True
            else:
                retries += 1
                out.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": json.dumps({"recorded": False, "errors": errs})})
        calls[-1]["tool_results"] = [x["content"] for x in out]
        messages.append({"role": "user", "content": out})
        if done:
            break
    if not answered and error is None:
        error = "no answer within max_turns"
    return {"readings": readings, "errors": errors, "calls": calls, "error": error}


# --------------------------------------------------------------------------------------------- 3. applying it

def _part_value(t: str) -> Decimal:
    return Decimal(t.lstrip("$").strip().replace(",", "").replace(" ", ""))


def _join_value(raw: str, cat: str) -> Decimal:
    body = (raw[1:].lstrip(" ") if raw.startswith("$") else raw).replace(",", "")
    if cat == DECIMAL:
        head, tail = body.rsplit(" ", 1)
        return Decimal(head.replace(" ", "") + "." + tail)
    return Decimal(body.replace(" ", ""))


def decisions(cands: list[dict], res: dict | None) -> list[dict]:
    """One decision per candidate: its category (None when not classified), the parts with their roles and the
    spans to force, the evidence and reason, and `decided_by` (model | None)."""
    readings = (res or {}).get("readings") or {}
    out = []
    for c in cands:
        r = readings.get(c["id"])
        d = {"id": c["id"], "raw": c["raw"], "span": list(c["span"]), "parser_number_ids": list(c["number_ids"]),
             "category": None, "not_money_kind": None, "parts": None, "evidence_phrase": None, "reason": None,
             "decided_by": None, "number_ids": None}
        if r is not None:
            d |= {"category": r["category"], "not_money_kind": r.get("not_money_kind") if r["category"] == NOT_MONEY else None,
                  "evidence_phrase": r.get("evidence_phrase"), "reason": r.get("reason"), "decided_by": "model"}
            a = c["span"][0]
            if r["category"] in SPLITS:
                parts, pos = [], a
                for x in r["parts"]:
                    parts.append({"text": x["text"], "role": x["role"], "span": [pos, pos + len(x["text"])]})
                    pos += len(x["text"]) + 1
                d["parts"] = parts
            elif r["category"] == REPEAT:
                texts = [x["text"] for x in r["parts"]]
                d["parts"] = [{"text": c["raw"], "role": "AMOUNT", "span": list(c["span"]),
                               "value": str(_part_value(texts[0])), "repeated_parts": texts}]
            elif r["category"] in JOINS:
                d["parts"] = [{"text": c["raw"], "role": "AMOUNT", "span": list(c["span"]),
                               "value": str(_join_value(c["raw"], r["category"]))}]
        else:
            d["not_classified_because"] = ((res or {}).get("errors") or {}).get(c["id"]) or \
                ([(res or {}).get("error")] if (res or {}).get("error") else ["no model call for this claim"])
        out.append(d)
    return out


def forced_spans(decs: list[dict]) -> list[tuple[int, int, Decimal | None]]:
    """The spans numbers.parse must read as one number each: every part of a split, the whole of a join."""
    out = []
    for d in decs:
        if d["category"] in JOINS:
            p = d["parts"][0]
            out.append((p["span"][0], p["span"][1], Decimal(p["value"]) if d["category"] in (DECIMAL, REPEAT) else None))
        elif d["category"] in SPLITS:
            out += [(p["span"][0], p["span"][1], None) for p in d["parts"]]
    return out


def attach_ids(decs: list[dict], p: ParseResult) -> list[dict]:
    """Write the number ids of the rebuilt table into each decision (and into each part)."""
    by_span = {tuple(n.span): n.id for n in p.numbers}
    for d in decs:
        if d["parts"]:
            for x in d["parts"]:
                x["number_id"] = by_span.get(tuple(x["span"]))
            d["number_ids"] = [x["number_id"] for x in d["parts"]]
        else:
            a, b = d["span"]
            d["number_ids"] = [n.id for n in p.numbers if a <= n.span[0] and n.span[1] <= b]
    return decs


CAT_WORDS = {ONE_NUMBER: "one number", DECIMAL: "one amount with its decimal point typed as a space",
             TWO_AMOUNTS: "separate amounts", REPEAT: "one amount written twice", QTY_AMOUNT: "a quantity next to an amount",
             NUM_AMOUNT: "a reference, date or measure next to an amount", NOT_MONEY: "not money"}
ROLE_WORDS = {"AMOUNT": "an amount", "QUANTITY": "a quantity", "REFERENCE": "a reference", "DATE_OR_TIME": "a date or time",
              "MEASURE": "a measure"}

NOTE = {
    ONE_NUMBER: "One number: the space is a thousands separator or a stray space.",
    DECIMAL: "One number: the space stands for the decimal point.",
    TWO_AMOUNTS: "Separate amounts written next to each other; each is read on its own.",
    REPEAT: "One amount written twice side by side; it is one number here, with that amount as its value.",
    QTY_AMOUNT: "A quantity written next to an amount; the quantity is context, the amount is read as usual.",
    NUM_AMOUNT: "A reference, date or measure written next to an amount; only the amount can be money.",
    NOT_MONEY: "Not money (a reference, a date or time, or a measure); context only.",
    UNDECIDED: "Could not be told; the parser's table is kept and a person checks this place.",
}


def llm_view(decs: list[dict]) -> list[dict]:
    """What the reading model is told about each place (code-written notes; the classifier's words are not passed)."""
    out = []
    for d in decs:
        cat = d["category"] or UNDECIDED
        roles = [{"number_id": x.get("number_id"), "role": x["role"]} for x in d["parts"] or []]
        if cat == NOT_MONEY:
            roles = [{"number_id": i, "role": d["not_money_kind"]} for i in d["number_ids"] or []]
        out.append({"id": d["id"], "raw": d["raw"], "category": cat, "number_roles": roles, "note": NOTE[cat]})
    return out


# --------------------------------------------------------------------------------------------- 4. flags

def diagnostics(decs: list[dict]) -> list[Diagnostic]:
    """NUM.SPACE.UNDECIDED (the model could not tell) and NUM.SPACE.NOT_CLASSIFIED (no usable answer)."""
    from freight_lineitems.checks import diag
    out = []
    for d in decs:
        first = (d.get("number_ids") or d["parser_number_ids"] or [None])[0]
        ev = {"id": d["id"], "raw": d["raw"], "number_ids": d.get("number_ids") or d["parser_number_ids"]}
        if d["category"] == UNDECIDED:
            out.append(diag("NUM.SPACE.UNDECIDED", f"numbers/{first}",
                            ev | {"reason": d["reason"], "note": f"'{d['raw']}'. {(d['reason'] or '').strip()}"}, "2",
                            origin="MODEL_REPORTED"))
        elif d["category"] is None:
            out.append(diag("NUM.SPACE.NOT_CLASSIFIED", f"numbers/{first}",
                            ev | {"because": d.get("not_classified_because"), "note": f"'{d['raw']}'"}, "2"))
    return out


def disagreements(decs: list[dict], judged: dict) -> list[Diagnostic]:
    """A place the reading treats against the decision: an AMOUNT part read as a quantity or a reference, or a
    context part (quantity, reference, date or time, measure; every number of a NOT_MONEY place) counted in the
    total. `judged` maps number id -> NumberJudgment of the reading."""
    from freight_lineitems.checks import diag
    from freight_lineitems.claim import _v, is_counted
    out = []
    for d in decs or []:
        if d["category"] in (None, UNDECIDED):
            continue
        roles = [(x.get("number_id"), x["role"]) for x in d["parts"] or []]
        if d["category"] == NOT_MONEY:
            roles = [(i, d["not_money_kind"]) for i in d["number_ids"] or []]
        for nid, role in roles:
            j = judged.get(nid)
            if j is None:
                continue
            kind, status = _v(j.kind), _v(j.status)
            bad = (role == "AMOUNT" and kind in ("QUANTITY", "REFERENCE")) or (role in CONTEXT_ROLES and is_counted(kind, status))
            if bad:
                out.append(diag("NUM.SPACE.READING_DISAGREES", f"numbers/{nid}", {
                    "id": d["id"], "raw": d["raw"], "number_id": nid, "category": d["category"], "role": role,
                    "reading_kind": kind, "reading_status": status,
                    "note": f"'{d['raw']}' was classified as {CAT_WORDS[d['category']]} ({ROLE_WORDS[role]} here), "
                            f"but the reading treats {nid} as {kind.lower().replace('_', ' ')}, status {status.lower()}"},
                    "4"))
    return out


def summary(res: dict | None) -> dict | None:
    """What the output record keeps about the call (no transcript text beyond the answer)."""
    if res is None:
        return None
    last = None
    for c in res.get("calls", []):
        for b in c.get("content", []):
            if b.get("type") == "tool_use":
                last = b.get("input")
    answers = [[b.get("input") for b in c.get("content", []) if b.get("type") == "tool_use"] for c in res.get("calls", [])]
    return {"answer": last, "errors": res.get("errors"), "error": res.get("error"), "n_calls": len(res.get("calls", [])),
            "answers_per_call": answers, "tool_results_per_call": [c.get("tool_results") for c in res.get("calls", [])],
            "usage": [c["usage"] for c in res.get("calls", [])], "model": next((c["model"] for c in res.get("calls", [])), None)}
