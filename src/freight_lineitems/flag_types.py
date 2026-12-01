"""Review types, reasons and targets of flags (task 28). Display only: nothing here changes a severity, a
recommendation, a reading or a total.

Every flag a person must look at (severity attention or return) carries three fields for the review page:
- `review_type`: one of the six types of config/flag_types.yaml (`UNCONFIGURED` when the code has no entry there,
  so a forgotten entry is visible instead of silently dropped; null for info flags);
- `reason`: the code's sentence from flag_types.yaml with its placeholders filled from the evidence (null for info);
- `targets`: where it points, one object per place, each with the same keys:
  `scope` (`number`, `line_item`, `order`, `claim`), `explanation` (record id of the claim the place belongs to;
  null on an explanation's own flags, which belong to that explanation), `number_id` (`#n`), `line_item` (index into
  the reading's `line_items`), `line_id` (a shipment line, `<explanation>:<number id>`), `record_id` (an order row),
  `point` (the decision point: `value`, `what`, `charge`, `counted`, `claim`, `order`) and `reason` (the sentence
  for this place alone; it differs from the flag's only when several findings are grouped under one code).
Targets are derived from each finding's `path` and `evidence` (`targets_of`); info flags get targets too, with
`point` null when their code has no entry.
"""

from __future__ import annotations

import re

from freight_lineitems.config import FLAG_TYPES
from freight_lineitems.schemas import Diagnostic

TYPES: dict = FLAG_TYPES["types"]
POINTS: dict = FLAG_TYPES["points"]
CODES: dict = FLAG_TYPES["codes"]
UNCONFIGURED = "UNCONFIGURED"
SEND = ("attention", "return")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _t(scope: str, point: str | None, *, explanation: str | None = None, number_id: str | None = None,
       line_item: int | None = None, line_id: str | None = None, record_id: str | None = None) -> dict:
    return {"scope": scope, "explanation": explanation, "number_id": number_id, "line_item": line_item,
            "line_id": line_id, "record_id": record_id, "point": point}


def _line(ev: dict | None, point: str | None) -> list[dict]:
    """A shipment line as written by rollup._ev: {line_id, number_id, ...}."""
    if not isinstance(ev, dict) or not ev.get("line_id"):
        return []
    expl = ev["line_id"].rsplit(":", 1)[0]
    return [_t("line_item", point, explanation=expl, number_id=ev.get("number_id"), line_id=ev["line_id"])]


def _lines(evs, point) -> list[dict]:
    return [t for ev in (evs or []) for t in _line(ev, point)]


def _expl_num(e: dict, key: str, point) -> list[dict]:
    if e.get(key) is None:
        return []
    return [_t("number", point, explanation=e.get("explanation"), number_id=e[key],
               line_id=f"{e['explanation']}:{e[key]}" if e.get("explanation") else None)]


def _claims(ids, point) -> list[dict]:
    return [_t("claim", point, explanation=x) for x in (ids or []) if isinstance(x, str)]


def _point(code: str, d: Diagnostic, default: str | None) -> str | None:
    cfg = CODES.get(code) or {}
    by_reason = cfg.get("point_by_reason_type")
    if by_reason:
        return by_reason.get(d.evidence.get("reason_type"), default)
    return default


def _from_evidence(code: str, d: Diagnostic, point: str | None) -> list[dict]:
    """Code-specific places named in the evidence. Empty when the evidence names none (the path decides)."""
    e = d.evidence
    by_field = (CODES.get(code) or {}).get("point_by_field") or {}
    if code == "ITEM.AMOUNT.LEADING_DOT_COUNTED":
        return [_t("number", point, number_id=i) for i in e.get("ids") or []]
    if code == "CLAIM.ATTEMPT.STATUS_CHANGED":
        return [_t("number", by_field.get(c.get("field"), point), number_id=c.get("id"))
                for c in e.get("changes") or [] if isinstance(c, dict) and c.get("id")]
    if code == "ITEM.ARITH.RELATION_FAILS":
        ids = ([e["result_id"]] if e.get("result_id") else []) + list(e.get("operand_ids") or [])
        return [_t("number", point, number_id=i) for i in dict.fromkeys(ids)]
    if code == "SHIP.COPY.SAME_OR_NO_PK":
        rows = list(e.get("rows_without_pk") or []) + list(e.get("rows_repeating_a_pk") or [])
        return [_t("order", point, record_id=r) for r in dict.fromkeys(rows)]
    if code == "SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED":
        return _expl_num(e, "balance_due_number", point)
    if code in ("SHIP.ROLLUP.RATIO_SUPERSEDED", "SHIP.ROLLUP.RATIO_FOR_REVIEW", "SHIP.ROLLUP.RATIO_ADDED"):
        if e.get("case") == "adjacent_explanations":
            return _line(e.get("replaced") or e.get("earlier"), point)
        return (_expl_num(e, "replaced_number", point) or _expl_num(e, "earlier_number", point)
                or _expl_num(e, "balance_due_number", point))
    if code == "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS":
        model = set(e.get("model_counted") or [])
        code_side = set(e.get("code_counted") or e.get("code_expects") or [])
        return [t for n in sorted(model ^ code_side) for t in _expl_num({**e, "n": n}, "n", point)]
    if code == "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE":
        return _lines(e.get("replaced"), point)
    if code == "SHIP.ROLLUP.SAME_CHARGE_ADDED":
        return _line(e.get("later"), point)
    if code == "SHIP.ROLLUP.TAX_PARTLY_ORPHANED":
        return _lines(e.get("taxes_kept"), point)
    if code == "SHIP.ROLLUP.ORDER_TIED":
        return _claims(e.get("explanations"), point)
    if code == "SHIP.ROLLUP.INCOMPLETE":
        return _claims(e.get("explanations_without_reading"), point)
    if isinstance(e.get("line"), dict):          # RELATION_UNDECIDED, SAME_AMOUNT_EARLIER, ECHO_OF_HISTORY_AMOUNT,
        return _line(e["line"], point)           # SHIP.HISTORY.REPLACES_EARLIER_EXPORT / SAME_CHARGE_EARLIER_EXPORT
    return []


def targets_of(code: str, d: Diagnostic, point: str | None) -> list[dict]:
    """The places one finding points at. Order: what the code's evidence names; else the path (`numbers/#n`,
    `unrecognized/<id>`, `line_items/<k>`, `explanations/<id>`); else the whole claim (named by `explanation` in the
    evidence on shipment flags, else the claim the flag sits on)."""
    point = _point(code, d, point)
    out = _from_evidence(code, d, point)
    if out:
        return out
    parts = d.path.split("/")
    if parts[0] in ("numbers", "unrecognized") and len(parts) > 1 and parts[1]:
        return [_t("number", point, number_id=parts[1])]
    if parts[0] == "line_items" and len(parts) > 1 and parts[1].isdigit():
        return [_t("line_item", point, line_item=int(parts[1]), number_id=d.evidence.get("amount_ref"))]
    if parts[0] == "explanations" and len(parts) > 1:
        return [_t("claim", point, explanation="/".join(parts[1:]))]
    expl = d.evidence.get("explanation") if isinstance(d.evidence.get("explanation"), str) else None
    return [_t("claim", point, explanation=expl)]


def _fill(template: str, evs: list[dict]) -> str:
    """Placeholders from the evidence; several findings with different values are joined with ' / '."""
    def one(m: re.Match) -> str:
        vals = [str(ev[m.group(1)]) for ev in evs if ev.get(m.group(1)) not in (None, "")]
        return " / ".join(dict.fromkeys(vals))
    return _PLACEHOLDER.sub(one, template)


def _template(cfg: dict, evidence: dict) -> str:
    """The reason template for one finding: `reason_by_case[<evidence case>]` when the code has one for that case
    (task 31: the same code fires between two claims and inside one), else `reason`."""
    return (cfg.get("reason_by_case") or {}).get(evidence.get("case")) or cfg["reason"]


def _reason(cfg: dict, evs: list[dict]) -> str:
    """The flag's reason: one template filled from every finding; findings of different cases give their sentences
    in order, each once."""
    temps = list(dict.fromkeys(_template(cfg, ev) for ev in evs)) or [cfg["reason"]]
    return " ".join(_fill(t, [ev for ev in evs if _template(cfg, ev) == t] or evs) for t in temps)


def unconfigured_reason(code: str) -> str:
    return f"No review type is configured for this flag ({code})."


def review_fields(code: str, severity: str, diags: list[Diagnostic]) -> dict:
    """`review_type`, `reason`, `targets` of one flag (all findings of one code on one record or shipment)."""
    cfg = CODES.get(code)
    point = cfg["point"] if cfg else None
    targets: list[dict] = []
    seen: set = set()
    for d in diags:
        sentence = _reason(cfg, [d.evidence]) if cfg else unconfigured_reason(code)
        for t in targets_of(code, d, point):
            key = tuple(sorted(t.items()))
            if key not in seen:
                seen.add(key)
                targets.append(t | {"reason": sentence})
    if severity not in SEND:
        return {"review_type": None, "reason": None, "targets": targets}
    if cfg is None:
        return {"review_type": UNCONFIGURED, "reason": unconfigured_reason(code), "targets": targets}
    return {"review_type": cfg["type"], "reason": _reason(cfg, [d.evidence for d in diags]), "targets": targets}


def lowered(flag: dict) -> None:
    """A switch lowered this flag to info after it was built: it no longer carries a type or a reason."""
    flag["review_type"], flag["reason"] = None, None
