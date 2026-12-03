"""Task 29: the JSON every page of the review UI shows, built on the server (the page computes no total).

Tables: every list (Shipments, a shipment's claims, Claims, Carriers, a carrier's shipments or claims, Orders, the
review queue, the log) is built here, filtered and sorted here (`table`), and exported here (`export_xlsx`) from the
same rows, so an export always holds exactly the rows of the page in the page's order. A filter keeps the rows whose
shown text contains the typed text (case-insensitive). Sorting uses each column's own value (numbers as numbers).

Claim page (`claim_view`): the redacted text with every number the parser read marked, the facts, the other claims of
the shipment, the reading rows with their flags, the three totals, the shipment ledger and the review state. With a
draft correction (`draft`) the same view is computed with it, without saving anything.

Task 40: the shipment ledger the claim page shows and edits (`ledger_rows`): the Original row, then claim by claim its
lines (posted, or taken out by a reviewer and kept in place), any void entries and its suggestion rows, then the New
total. The same rows are the `ledger` table of the Excel export. Suggestions (`suggestion_list`) are never in a total
until a reviewer confirms them. A reviewer's override of the original amount is read in `Context.view`, the one place
every list, page and export takes its totals from.

The shipment workbook (`export_ledger_xlsx`) additionally includes all parsed numbers, saved audit events and scope
notes. Tax kinds remain explicitly labelled when no specific tax code was recorded; display does not infer a code.
"""

from __future__ import annotations

import io
import json
import re
from datetime import datetime
from decimal import Decimal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from freight_lineitems.review_data import (CHARGE_CODES, FLAG_TYPES, KINDS, LEDGER_KINDS, MONEY_KINDS, REASONS,
                                           TERMS, VOID, RunData, money)
from freight_lineitems import ledger as LG
from freight_lineitems.review_store import COUNTING_STATUSES, ReviewStore
from freight_lineitems.terms import ACTIONS, TRIGGERS, charge_hover, charge_name, reason_text

RS = TERMS["review_status"]
PS = TERMS["parse_status"]
QR = TERMS["queue_reason"]
LA = TERMS["log_action"]
PARSE_RANK = {"flag": 0, "none": 1, "ok": 2}
TABS = {
    "shipments": [("all", "All"), ("flag", "With flagged claims"), ("ok", "No flagged claims")],
    "claims": [("all", "All"), ("flag", "Flagged"), ("none", "No reading"), ("ok", "Parsed")],
    "review": [("all", "All"), ("todo", "To review"), ("done", "Reviewed")],
}
TABLES = ("shipments", "shipment_claims", "claims", "carriers", "carrier_shipments", "carrier_claims", "orders",
          "review", "log", "ledger")
DECIDED = ("ACCEPTED", "CORRECTED", "ON_HOLD")
# task 31 section 3: a claim whose proposal a reviewer has decided (On hold is not a decision on the proposal)
PROPOSAL_DECIDED = ("ACCEPTED", "CORRECTED")
PR = TERMS["proposal"]
SUFFIX = PR["total_suffix"]
SG = TERMS["suggestions"]                  # task 40: the words of the suggestion rows


# task 40e: the log is append-only, so a review file written before task 40e keeps the sentences of that time. Every
# sentence the review page could write then (commits bec14f3 and 4a0787b: review_store.accept / undo / reopen /
# ledger_change) and its wording now. Applied wherever a log detail is shown or exported; nothing stored changes.
REWORDS = [(re.compile(a), b) for a, b in (
    (r"Parser reading accepted\.", "No changes needed."),
    (r"The saved correction was dropped\.", "The saved changes of this claim were undone."),
    (r"The saved correction counts as before\.", "The saved changes count as before."),
    (r"Was: accepted\.", "Was: no changes needed."),
    (r"Was: corrected\.", "Was: changed."),
    (r"Restored to: accepted\.", "Restored to: no changes needed."),
    (r"Restored to: corrected\.", "Restored to: changed."),
    (r"(Claim \d+): accepted replaced by corrected\.", r"\1: no changes needed replaced by changed."),
    (r"(Claim \d+) is now corrected\.", r"\1 is now changed."),
    (r"(Claim \d+ stays on hold;) its correction counts\.", r"\1 its changes count."),
    (r"(Claim \d+ stays on hold;) nothing of its correction is left\.", r"\1 no change of it is left."),
    (r"(Claim \d+ is back to no decision:) nothing of its correction is left\.", r"\1 no change of it is left."),
)]


def reword(text: str | None) -> str:
    """A stored log sentence in the words the page uses now (task 40e). Text without an old sentence is returned
    unchanged."""
    text = text or ""
    for pat, new in REWORDS:
        text = pat.sub(new, text)
    return text


def _entry_key(e: dict) -> tuple:
    return (e["claim"], e["action"], e["line_id"], str(e["amount"]), tuple(e.get("charge") or ()))


def nice_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(str(iso).replace(" ", "T")).strftime("%-d %b %Y")
    except ValueError:
        return str(iso)


def handling_text(reason: str) -> str:
    """'<handling label>: <reason label>' text of a reason (used in the log and the ledger)."""
    return reason_text(reason)


def plain(x) -> str:
    if isinstance(x, Decimal):
        return format(x.normalize(), "f") if x == x.to_integral() else format(x, "f")
    return str(x)


class Context:
    """One request's view of the run plus the review file: saved corrections, states, the queue."""

    def __init__(self, data: RunData, store: ReviewStore):
        self.data, self.store = data, store
        self.states = store.states()
        self.opened = store.opened()
        # task 38 (audit U-03): a correction kept through Hold for later still counts, on every page
        self.corr = {d: s["correction"] for d, s in self.states.items()
                     if s["status"] in COUNTING_STATUSES and s["correction"]}
        # task 40: shipment-level state (override of the original amount, suggestion states, lines taken out)
        self.ship = store.shipment_states()
        self.queue = store.queue()
        self.qpos = {q["dispute_id"]: q for q in self.queue}
        self._views: dict[str, dict] = {}
        self._parser: dict[str, set[tuple]] = {}

    def view(self, gid: str, extra: dict | None = None) -> dict:
        """The shipment under the saved corrections (and `extra`, a draft) and, task 40, under the reviewer's
        override of the original amount: every page, list and export reads its totals here."""
        orig = (self.ship.get(gid) or {}).get("original")
        if extra is not None:
            return self.data.shipment_view(gid, self.corr | extra, orig)
        if gid not in self._views:
            self._views[gid] = self.data.shipment_view(gid, self.corr, orig)
        return self._views[gid]

    def rstatus(self, did: str) -> str:
        return self.store.review_status(did, self.states, self.opened)

    def proposal_state(self, did: str) -> str | None:
        """ACCEPTED or CORRECTED when a reviewer has decided the claim's proposal, else None. Task 38 (audit U-03): a
        claim on hold with a saved correction is shown as Corrected (its correction counts while on hold)."""
        rs = self.rstatus(did)
        if rs in PROPOSAL_DECIDED:
            return rs
        return "CORRECTED" if rs == "ON_HOLD" and did in self.corr else None

    def decided(self, did: str) -> bool:
        """The claim's proposal has a reviewer decision (Accepted or Corrected, or a correction kept on hold)."""
        return self.proposal_state(did) is not None

    def reviewed(self, gid: str) -> dict:
        """Task 38 (audit U-05): the one count of a shipment's reviewed claims, used by every page (Shipments list,
        shipment page, claim page). A claim counts as reviewed when it is Accepted, Corrected or On hold (task 29:
        the queue counts On hold as reviewed). Returns {"n": reviewed, "on_hold": of them on hold, "m": claims}."""
        ids = self.data.shipments[gid].claim_ids
        rs = [self.rstatus(d) for d in ids]
        return {"n": sum(1 for x in rs if x in DECIDED), "on_hold": rs.count("ON_HOLD"), "m": len(ids)}

    def parser_keys(self, gid: str) -> set[tuple]:
        """Keys of the ledger entries the parser and the rules proposed for a shipment (no correction applied)."""
        if gid not in self._parser:
            led = self.data.shipment_view(gid, {})["ledger"]["ledger"]
            self._parser[gid] = {_entry_key(e) for e in led[1:]}
        return self._parser[gid]

    def entry_state(self, gid: str, e: dict) -> str:
        """PROPOSED while the entry's claim has no decision; then CHANGED when a reviewer's correction made or changed
        the entry (not among the parser's proposed entries, or added by the reviewer), else ACCEPTED."""
        if not self.decided(e["claim"]):
            return "PROPOSED"
        return "CHANGED" if e.get("by_reviewer") or _entry_key(e) not in self.parser_keys(gid) else "ACCEPTED"

    # ----------------------------------------------------------- rows of the tables
    def claim_row(self, did: str) -> dict:
        c = self.data.claims[did]
        sh = self.data.shipments[c.gid]
        v = self.view(c.gid)
        rs = self.rstatus(did)
        q = self.qpos.get(did)
        types = ", ".join(FLAG_TYPES[t]["label"] for t in c.types) or "None"
        return {"did": did, "gid": c.gid, "status": c.status, "status_label": PS[c.status], "types": types,
                "type_keys": c.types, "name": f"{c.gid} · claim {c.position}", "short": f"Claim {c.position}",
                "position": c.position, "date": nice_date(c.event_time), "iso": c.event_time or "",
                "carrier": sh.carrier or "", "text": c.text, "counted": v["claim_total"].get(did, Decimal("0")),
                "n_flags": len(c.flags), "review": rs, "review_label": RS[rs], "decided": rs in DECIDED,
                "qn": q["position"] if q else None, "why": QR[q["reason"]] if q else ""}

    def ship_row(self, gid: str) -> dict:
        sh = self.data.shipments[gid]
        v = self.view(gid)
        cs = [self.data.claims[d] for d in sh.claim_ids]
        n_f = sum(1 for c in cs if c.status != "ok")
        # task 34: a shipment's own flags make it flagged too (each is also shown on a claim today; this does not
        # depend on that)
        own = any(f.get("review_type") for f in sh.stored.get("flags") or [])
        n_d = self.reviewed(gid)["n"]
        return {"gid": gid, "carrier": sh.carrier or "", "cinv": ", ".join(sh.invoices),
                "pk": ", ".join(o[0] for o in sh.orders if o[0]) or "none", "bill": ", ".join(o[1] for o in sh.orders if o[1]) or "none",
                "bol": sh.sap_bol or "", "n": len(cs), "n_flagged": n_f, "n_reviewed": n_d,
                "status": "flag" if n_f or own else "ok", "original": v["original"], "change": v["change"],
                "total": v["new_total"]}


def _col(key, label, text, val=None, num=False, link=None, badge=None, mono=False, kind=None, bold=False, define=None,
         page=True):
    """A table column. `kind` tells the page how to lay it out (task 34): id (one line), num (one line, right),
    date (one line), badge (one line), multi (several values, broken only between them), text (wraps at spaces).
    `bold` as in the v15 sample. `page=False` (task 37): the column is in the Excel export only, not on the list page.
    Display only."""
    kind = kind or ("num" if num else "badge" if badge else "text" if mono else "id")
    return {"key": key, "label": label, "text": text, "val": val or text, "num": num, "link": link, "badge": badge,
            "mono": mono, "kind": kind, "bold": bold, "define": define, "page": page}


def _money_col(key, label, bold=False, define=None):
    return _col(key, label, lambda r: money(r[key]), lambda r: r[key] if r[key] is not None else Decimal("-1e30"),
                num=True, bold=bold, define=define)


ES = TERMS["export_scope"]                 # task 36: what one export covers; the definition of New total


SHIP_COLS = [
    _col("carrier", "Carrier", lambda r: r["carrier"], link=lambda r: {"to": "carrier", "id": r["carrier"]}),
    _col("shipment", "Shipment", lambda r: r["gid"], link=lambda r: {"to": "shipment", "id": r["gid"]}),
    _col("cinv", "Carrier invoice", lambda r: r["cinv"], kind="multi"),
    _col("pk", "Order (PK)", lambda r: r["pk"], kind="multi"),
    _col("bill", "Bill ID", lambda r: r["bill"], kind="multi", page=False),   # task 37: export only
    _col("n", "Claims", lambda r: str(r["n"]), lambda r: r["n"], num=True),
    _col("flagged", "Flagged claims", lambda r: f"{r['n_flagged']} of {r['n']}" if r["n_flagged"] else "none",
         lambda r: r["n_flagged"], num=True),
    _money_col("original", "Original"),
    _money_col("change", "Change" + SUFFIX),
    _money_col("total", "New total" + SUFFIX, bold=True, define=ES["new_total"]["definition"]),
    _col("reviewed", "Claims reviewed", lambda r: f"{r['n_reviewed']} of {r['n']}", lambda r: r["n_reviewed"] / r["n"],
         num=True),
]
C_STATUS = _col("status", "Parse status", lambda r: r["status_label"], lambda r: PARSE_RANK[r["status"]],
                badge=lambda r: "ps-" + r["status"])
# task 40: on the page each type of this column is a badge in the type's colour (cell `types`); the text is unchanged
C_TYPES = _col("types", "Flag types", lambda r: r["types"], kind="text")
C_REVIEW = _col("review", "Review", lambda r: r["review_label"], badge=lambda r: "rs-" + r["review"])
C_TEXT = _col("text", "Carrier text", lambda r: r["text"], mono=True)
CLAIM_COLS = [
    C_STATUS, C_TYPES,
    _col("claim", "Claim", lambda r: r["name"], link=lambda r: {"to": "claim", "id": r["did"]}),
    _col("date", "Date", lambda r: r["date"], lambda r: r["iso"], kind="date"),
    _col("carrier", "Carrier", lambda r: r["carrier"], link=lambda r: {"to": "carrier", "id": r["carrier"]}),
    _col("shipment", "Shipment", lambda r: r["gid"], link=lambda r: {"to": "shipment", "id": r["gid"]}),
    C_TEXT,
    _money_col("counted", "Added to total" + SUFFIX),
    C_REVIEW,
]
SHIP_CLAIM_COLS = [
    _col("claim", "Claim", lambda r: r["short"], lambda r: r["position"], link=lambda r: {"to": "claim", "id": r["did"]}),
    _col("date", "Date", lambda r: r["date"], lambda r: r["iso"], kind="date"),
    C_TEXT,
    _money_col("counted", "Added to the shipment total" + SUFFIX),
    _col("flags", "Flags", lambda r: str(r["n_flags"]) if r["n_flags"] else "none", lambda r: r["n_flags"], num=True),
    C_REVIEW,
]
CARRIER_COLS = [
    _col("carrier", "Carrier", lambda r: r["carrier"], link=lambda r: {"to": "carrier", "id": r["carrier"]}),
    _col("n", "Shipments", lambda r: str(r["n"]), lambda r: r["n"], num=True),
    _col("claims", "Claims", lambda r: str(r["claims"]), lambda r: r["claims"], num=True),
    _col("per", "Claims / shipment", lambda r: f"{r['claims'] / r['n']:.1f}", lambda r: r["claims"] / r["n"], num=True),
    _col("share", "Flagged claims", lambda r: f"{round(100 * r['flagged'] / r['claims'])}% ({r['flagged']} of {r['claims']})",
         lambda r: r["flagged"] / r["claims"], num=True),
    _money_col("original", "Original total"),
    _money_col("change", "Change claimed" + SUFFIX, bold=True),
]
ORDER_COLS = [
    _col("pk", "Order (PK)", lambda r: r["pk"], bold=True),
    _col("bill", "Bill ID", lambda r: r["bill"], page=False),                # task 37: export only
    _col("shipment", "Shipment", lambda r: r["gid"], link=lambda r: {"to": "shipment", "id": r["gid"]}),
    _col("carrier", "Carrier", lambda r: r["carrier"], link=lambda r: {"to": "carrier", "id": r["carrier"]}),
    _col("cinv", "Carrier invoice", lambda r: r["cinv"], kind="multi"),
    _col("n", "Claims", lambda r: str(r["n"]), lambda r: r["n"], num=True),
    _money_col("total", "Shipment new total" + SUFFIX, define=ES["new_total"]["definition"]),
]
REVIEW_COLS = [
    _col("qn", "#", lambda r: str(r["qn"]), lambda r: r["qn"], num=True),
    C_REVIEW,
    _col("why", "In the queue as", lambda r: r["why"], kind="text"),
    C_STATUS, C_TYPES,
    _col("claim", "Claim", lambda r: r["name"], link=lambda r: {"to": "claim", "id": r["did"], "batch": True}),
    _col("carrier", "Carrier", lambda r: r["carrier"], link=lambda r: {"to": "carrier", "id": r["carrier"]}),   # task 34 follow-up
    C_TEXT,
    _money_col("counted", "Added to total" + SUFFIX),
]
LOG_COLS = [
    _col("seq", "#", lambda r: str(r["seq"]), lambda r: r["seq"], num=True),
    _col("at", "Time (UTC)", lambda r: str(r["at"]).replace("T", " ")[:19], lambda r: r["at"], kind="date"),
    _col("reviewer", "Reviewer", lambda r: r["reviewer_id"]),
    _col("action", "Action", lambda r: LA.get(r["action"], r["action"])),
    _col("claim", "Claim", lambda r: r["claim"], link=lambda r: {"to": "claim", "id": r["dispute_id"]} if r["dispute_id"] else None),
    _col("detail", "Details", lambda r: reword(r["detail"]), kind="text"),
    _col("mode", "Mode", lambda r: r["mode"]),
]
def _num_val(text: str):
    n = _as_number(text) if text else None
    return n if n is not None else -1e30


LEDGER_KIND = {"ORIGINAL": "Original amount", "CLAIM": "Claim", "LINE": "Line", "VOID": "Void",
               "SUGGESTION": SG["label"], "TOTAL": ES["new_total"]["label"]}
IN_TOTAL = {True: "Yes", False: "No", None: ""}
# task 40: the shipment ledger as a table (scope = shipment id): the rows of the claim page's ledger, in its order
LEDGER_COLS = [
    _col("n", "#", lambda r: str(r["n"]), lambda r: r["n"], num=True),
    _col("where", "Claim", lambda r: r["where"]),
    _col("kind", "Row", lambda r: LEDGER_KIND[r["row"]]),
    _col("line", "Line", lambda r: r["line"], kind="text"),
    _col("flags", "Flag types", lambda r: ", ".join(f["label"] for f in r["flags"]), kind="text"),
    _col("amount", "Amount", lambda r: r["amount"], lambda r: _num_val(r["amount"]), num=True),
    _col("parser", "Parser amount", lambda r: r["parser_amount"], lambda r: _num_val(r["parser_amount"]), num=True),
    _col("balance", "Balance", lambda r: r["balance"], lambda r: _num_val(r["balance"]), num=True),
    _col("in_total", "In the total", lambda r: IN_TOTAL[r["in_total"]]),
    _col("status", "Status", lambda r: r["state_label"], kind="text"),
    _col("reading_kind", "Amount type", lambda r: r.get("kind_label", "")),
    _col("charge_code", "Charge code", lambda r: r.get("charge_code", "")),
]
DEFAULT_SORT = {"shipments": ("change", -1), "shipment_claims": ("claim", 1), "claims": ("date", -1),
                "carriers": ("change", -1), "carrier_shipments": ("change", -1), "carrier_claims": ("date", -1),
                "orders": ("pk", 1), "review": ("qn", 1), "log": ("seq", -1),
                "ledger": ("n", 1)}
TITLES = {"shipments": "Shipments", "shipment_claims": "Claims on {scope}", "claims": "Claims",
          "carriers": "Carriers", "carrier_shipments": "Shipments of {scope}", "carrier_claims": "Claims of {scope}",
          "orders": "Orders", "review": "Review queue", "log": "Review log",
          "ledger": "Ledger of {scope}"}


def _items(ctx: Context, name: str, scope: str | None, q: str) -> tuple[list, list[dict]]:
    data = ctx.data
    if name in ("shipments", "carrier_shipments"):
        gids = [g for g, s in data.shipments.items() if name == "shipments" or s.carrier == scope]
        rows = [ctx.ship_row(g) for g in gids]
        if q:
            ql = q.lower()
            rows = [r for r in rows if any(ql in (x or "").lower() for x in (r["gid"], r["cinv"], r["bol"], r["pk"], r["bill"]))]
        cols = SHIP_COLS if name == "shipments" else [c for c in SHIP_COLS if c["key"] != "carrier"]
        return cols, rows
    if name == "shipment_claims":
        if scope not in data.shipments:
            raise ValueError("unknown shipment")
        return SHIP_CLAIM_COLS, [ctx.claim_row(d) for d in data.shipments[scope].claim_ids]
    if name in ("claims", "carrier_claims"):
        rows = [ctx.claim_row(d) for d, c in data.claims.items()
                if name == "claims" or data.shipments[c.gid].carrier == scope]
        cols = CLAIM_COLS if name == "claims" else [c for c in CLAIM_COLS if c["key"] != "carrier"]
        return cols, rows
    if name == "carriers":
        by: dict[str, dict] = {}
        for g, s in data.shipments.items():
            r = ctx.ship_row(g)
            b = by.setdefault(s.carrier or "", {"carrier": s.carrier or "", "n": 0, "claims": 0, "flagged": 0,
                                                "original": Decimal("0"), "change": Decimal("0")})
            b["n"] += 1
            b["claims"] += r["n"]
            b["flagged"] += r["n_flagged"]
            b["original"] += r["original"] or 0
            b["change"] += r["change"] or 0
        return CARRIER_COLS, list(by.values())
    if name == "orders":
        rows = []
        for g, s in data.shipments.items():
            r = ctx.ship_row(g)
            rows += [{"pk": pk, "bill": bill, "gid": g, "carrier": r["carrier"], "cinv": r["cinv"], "n": r["n"],
                      "total": r["total"]} for pk, bill in s.orders]
        return ORDER_COLS, rows
    if name == "review":
        return REVIEW_COLS, [ctx.claim_row(q["dispute_id"]) for q in ctx.queue]
    if name == "log":
        rows = []
        for e in ctx.store.log():
            c = data.claims.get(e["dispute_id"]) if e["dispute_id"] else None
            rows.append(e | {"claim": f"{c.gid} · claim {c.position}" if c else ""})
        return LOG_COLS, rows
    if name == "ledger":
        if scope not in data.shipments:
            raise ValueError("unknown shipment")
        return LEDGER_COLS, ledger_rows(ctx, scope, ctx.view(scope))
    raise ValueError(f"unknown table {name!r}")


def _in_tab(name: str, r: dict, tab: str) -> bool:
    if tab == "all":
        return True
    if name == "review":
        return r["decided"] if tab == "done" else not r["decided"]
    return r["status"] == tab if name in ("claims", "carrier_claims", "shipments", "carrier_shipments") else True


def table(ctx: Context, name: str, scope: str | None = None, q: str = "", tab: str = "all",
          filters: dict[str, str] | None = None, sort: str | None = None, direction: int | None = None,
          ftype: str | None = None, offset: int = 0, limit: int | None = None) -> dict:
    """One table as shown: columns, the rows that pass the tab, the type chip and every column filter, sorted.

    Returns {"name", "title", "cols", "rows" (each with "cells"), "shown", "total", "tabs", "chips", "sort", "dir",
    "offset", "limit"}. `filters` maps a column key to the typed text; unknown keys raise ValueError. Task 34: `offset`
    and `limit` give one page of the sorted rows ("shown" stays the number of rows that pass, `_raw` keeps them all, so
    the Excel export has every row)."""
    if name not in TABLES:
        raise ValueError(f"unknown table {name!r}")
    cols, items = _items(ctx, name, scope, q)
    keys = {c["key"] for c in cols}
    filters = {k: v for k, v in (filters or {}).items() if v and v.strip()}
    bad = set(filters) - keys
    if bad:
        raise ValueError(f"unknown column(s) {sorted(bad)} for table {name}")
    tkind = TABS.get("claims" if name == "carrier_claims" else "shipments" if name == "carrier_shipments" else name)
    tab = tab if tkind and tab in dict(tkind) else "all"
    pool = [r for r in items if ftype is None or ftype in r.get("type_keys", [])]
    rows = [r for r in pool if _in_tab(name, r, tab)
            and all(v.strip().lower() in c["text"](r).lower() for c in cols for k, v in filters.items() if c["key"] == k)]
    sk, sd = DEFAULT_SORT[name]
    if sort in keys:
        sk, sd = sort, (direction if direction in (1, -1) else 1)
    col = next(c for c in cols if c["key"] == sk)
    rows.sort(key=lambda r: col["val"](r), reverse=sd == -1)
    offset = max(0, int(offset or 0))
    page = rows[offset:offset + limit] if limit else rows[offset:]
    shown_cols = [c for c in cols if c["page"]]  # task 37: export-only columns stay in _raw, not on the page
    out_rows = []
    for r in page:
        cells = []
        for c in shown_cols:
            cell = {"t": c["text"](r)}
            if c["link"] and c["link"](r):
                cell["link"] = c["link"](r)
            if c["badge"]:
                cell["badge"] = c["badge"](r)
            if c["kind"] == "multi" and cell["t"] not in ("", "none"):
                cell["vals"] = cell["t"].split(", ")
            if c["key"] == "types" and r.get("type_keys"):
                cell["types"] = [{"key": t, "label": FLAG_TYPES[t]["label"]} for t in r["type_keys"]]
            cells.append(cell)
        out_rows.append({"cells": cells, "id": r.get("did") or r.get("gid") or r.get("carrier") or r.get("pk")
                         or r.get("n")})
    chips = []
    if name in ("claims", "carrier_claims"):
        chips = [{"key": t, "label": FLAG_TYPES[t]["label"], "count": sum(1 for r in items if t in r["type_keys"]),
                  "on": ftype == t} for t in FLAG_TYPES]
    return {"name": name, "title": TITLES[name].format(scope=scope), "scope": scope,
            "cols": [{"key": c["key"], "label": c["label"], "num": c["num"], "mono": c["mono"], "kind": c["kind"],
                      "bold": c["bold"], "define": c["define"]} for c in shown_cols],
            "rows": out_rows, "shown": len(rows), "total": len(items), "sort": sk, "dir": sd,
            "offset": offset, "limit": limit,
            "tabs": [{"key": k, "label": lbl, "count": sum(1 for r in pool if _in_tab(name, r, k)), "on": k == tab}
                     for k, lbl in (tkind or [])],
            "chips": chips, "_raw": (cols, rows)}


def _safe(text: str) -> str:
    """Keep a cell from being read as a formula by a spreadsheet (OWASP 'CSV injection')."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _as_number(text: str):
    """The number a numeric column shows ('1,234.50' -> 1234.5, '3' -> 3), or None when it shows words ('1 of 2')."""
    try:
        d = Decimal(text.replace(",", ""))
    except (ArithmeticError, ValueError):
        return None
    return int(d) if "." not in text else float(d)


def export_xlsx(t: dict, run_id: str | None = None, now: str | None = None) -> bytes:
    """The rows of `table(...)` as one Excel sheet, in the same order, with the same columns. Money columns are
    numbers with two decimals; counts are numbers; everything else is text. Task 36: a second sheet, Notes, says what
    the export covers (only claims in this export are compared), defines New total, and gives the export time (UTC)
    and the run id; the data sheet stays the first sheet and is unchanged."""
    cols, rows = t["_raw"]
    wb = Workbook()
    ws = wb.active
    ws.title = t["name"][:31]
    ws.append([c["label"] for c in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    fmts = []
    for r in rows:
        line, fl = [], []
        for c in cols:
            text = c["text"](r)
            num = _as_number(text) if c["num"] else None
            line.append(num if num is not None else _safe(text))
            # task 34: the cell shows as many decimals as the page (1.7 stays 1.7; amounts keep two)
            dec = len(text.split(".")[1]) if num is not None and "." in text else 0
            fl.append(("#,##0." + "0" * dec) if dec else None)
        ws.append(line)
        fmts.append(fl)
    for i, fl in enumerate(fmts, start=2):
        for j, f in enumerate(fl, start=1):
            if f:
                ws.cell(row=i, column=j).number_format = f
    _fit_columns(ws, cols, rows)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    if now is None:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    notes = wb.create_sheet(NOTES_SHEET)
    for row in export_notes(run_id, now):
        notes.append(row)
    for cell in notes["A"]:
        cell.font = Font(bold=True)
    notes.column_dimensions["A"].width = 14
    notes.column_dimensions["B"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# task 38 (audit A13): data-sheet column widths in Excel character units. Ids, dates and badges fit their longest
# value up to WIDTH_CAP_ID; numbers fit their longest shown value; free text gets WIDTH_TEXT and wraps. The head row
# wraps at spaces, so a column is never narrower than the longest word of its head.
WIDTH_MIN, WIDTH_CAP_ID, WIDTH_TEXT, WIDTH_PAD = 8, 45, 60, 2


def _fit_columns(ws, cols: list[dict], rows: list[dict]) -> None:
    head_wrap = Alignment(wrap_text=True, vertical="top")
    for j, c in enumerate(cols, start=1):
        longest_word = max((len(w) for w in c["label"].split()), default=0)
        content = max((len(c["text"](r)) for r in rows), default=0)
        if c["kind"] == "text":
            width = max(longest_word, min(content, WIDTH_TEXT))
        else:
            width = max(longest_word, min(content, WIDTH_CAP_ID))
        ws.column_dimensions[get_column_letter(j)].width = max(WIDTH_MIN, width + WIDTH_PAD)
        ws.cell(row=1, column=j).alignment = head_wrap
        if c["kind"] == "text" and content > WIDTH_TEXT:
            wrap = Alignment(wrap_text=True, vertical="top")
            for i in range(2, len(rows) + 2):
                ws.cell(row=i, column=j).alignment = wrap


NOTES_SHEET = "Notes"


def export_notes(run_id: str | None, now: str) -> list[list[str]]:
    """The rows of the Notes sheet of every Excel export (task 36), in the page's words."""
    return [["Scope", ES["note"]], [ES["new_total"]["label"], ES["new_total"]["definition"]],
            ["Exported", f"{now} UTC from run {run_id or 'unknown'}"]]


def amount_charge_name(kind: str, codes: str) -> str:
    """Display a known tax kind even without a specific tax code; never infer a tax subtype or change totals."""
    name = charge_name(codes)
    if kind == "TAX_AMOUNT":
        return f"Tax · {name}" if name else "Tax (type not specified)"
    return name


def export_ledger_xlsx(ctx: Context, gid: str, run_id: str | None = None) -> bytes:
    """Export one shipment's saved ledger, all parsed numbers and saved audit trail, with scope/column guidance.

    Uses the same saved corrections as the review page. Unsaved previews are excluded; no inference is performed.
    Context numbers are retained in Parse details even when they contribute nothing to the ledger.
    """
    wb = load_workbook(io.BytesIO(export_xlsx(table(ctx, "ledger", scope=gid), run_id=run_id)))
    details = wb.create_sheet("Parse details")
    details.append(["Shipment", "Claim", "Claim ID", "Number ID", "As written", "Parser amount",
                    "Current value", "Amount type", "Charge", "Charge code", "Handling", "Reason",
                    "Added to total", "Review status"])
    view = ctx.view(gid)
    for did in ctx.data.shipments[gid].claim_ids:
        c = ctx.data.claims[did]
        for r in view["rows"][did]:
            p = r["parser"]
            details.append([_safe(gid), f"Claim {c.position}", _safe(did), _safe(r["id"]),
                            _safe(r["as_written"] or "(added by reviewer)"),
                            float(p["value"]) if p else None, float(r["value"]), KINDS[r["what"]]["label"],
                            _safe(amount_charge_name(r["kind"], r["charge"])), _safe(r["charge"]),
                            TERMS["handling"][r["handling"]]["label"], REASONS[r["reason"]]["label"],
                            float(r["into_total"]), RS[ctx.rstatus(did)]])
    audit = wb.create_sheet("Audit trail")
    audit.append(["Time (UTC)", "Reviewer", "Claim", "Action", "Before", "After", "Details"])
    for r in shipment_log(ctx, gid):
        audit.append([_safe(str(r[k])) for k in ("at", "reviewer", "claim", "action_label", "before", "after", "detail")])
    for ws in (details, audit):
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for column in ws.columns:
            letter = column[0].column_letter
            ws.column_dimensions[letter].width = min(60, max(14, max(len(str(c.value or "")) for c in column) + 2))
            for cell in column:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        if ws is details:
            for row in ws.iter_rows(min_row=2):
                for index in (5, 6, 12):
                    row[index].number_format = "#,##0.00########"
    notes = wb[NOTES_SHEET]
    for row in [
        ["Shipment", gid],
        ["Saved snapshot", "Saved decisions and changes only. Save changes before exporting; unsaved previews are excluded."],
        ["ledger", "One shipment in this batch, across all its claims. Includes original amount, adjustments, reversals, suggestions and proposed new total; not a payment approval."],
        ["Parse details", "All parsed numbers, including tax, quantities and context excluded from the total. A tax without a specific code is labelled Tax (type not specified); no tax amount is invented."],
        ["Audit trail", "Saved review and ledger events for this shipment; not the model conversation or the full original input workbook."],
        ["Amount", "Signed adjustment: credits are negative. Only rows marked Yes in In the total contribute. Suggestions do not contribute separately, including confirmed suggestions."],
        ["Balance", "Running balance after an included row. The last Balance is the proposed new total. Do not sum Balance or every Amount row."],
        ["Parser amount", "On ledger: shown only when the amount was changed. Parse details retains the original parser value alongside the current value."],
        ["Amount type / Charge code", "Amount type identifies tax even without a subtype code. Charge code is the recorded classification, not a new inferred code."],
    ]:
        notes.append([_safe(str(x)) for x in row])
    for row in notes:
        row[0].font = Font(bold=True)
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------- claim page
def _flag_note(f: dict) -> dict:
    t = FLAG_TYPES[f["type"]]
    text = f["reason"] or ""
    if f.get("other"):
        text += f" Other reading: shipment total {money(f['other']['new_total'])} (change {money(f['other']['change'])})."
    # task 40c: `reason` is the sentence alone; the page shows it once per flag type (the other reading's total is
    # not repeated next to it: the ledger's suggestion row carries the amount)
    return {"type": f["type"], "label": t["label"], "red": t["red"], "cls": "ft-" + f["type"], "text": text,
            "reason": f["reason"] or "", "level": f["level"]}


def describe_changes(view_rows: list[dict]) -> list[str]:
    """Readable list of what a correction changed, for the log: which number, which cell, from what to what."""
    out = []
    for r in view_rows:
        if r["added"]:
            out.append(f"added line: {plain(r['value'])}, {KINDS[r['kind']]['label']}"
                       + (f", {r['charge']}" if r["charge"] else "") + f", {handling_text(r['reason'])}")
            continue
        p, ch = r["parser"], r["changed"]
        parts = []
        if ch["value"]:
            parts.append(f"value {plain(p['value'])} to {plain(r['value'])}")
        if ch["kind"]:
            parts.append(f'what it is "{KINDS[p["kind"]]["label"]}" to "{KINDS[r["kind"]]["label"]}"')
        if ch["charge"]:
            parts.append(f'charge "{p["charge"] or "none"}" to "{r["charge"] or "none"}"')
        if ch["reason"]:
            parts.append(f'handling "{handling_text(p["reason"])}" to "{handling_text(r["reason"])}"')
        if parts:
            out.append(f"{r['as_written']}: " + ", ".join(parts))
    return out


def _segments(text: str, rows: list[dict]) -> list[dict]:
    marks = sorted((r["span"][0], r["span"][1], r) for r in rows if r["span"])
    out, pos = [], 0
    for s, e, r in marks:
        if s < pos:
            continue
        if s > pos:
            out.append({"t": text[pos:s]})
        cls = "p" if r["handling"] == "PROCESSED" else ("x" if r["reason"] in ("covered", "restated", "removed") else "i")
        out.append({"t": text[s:e], "id": r["id"], "cls": cls})
        pos = e
    if pos < len(text) or not out:
        out.append({"t": text[pos:]})
    return out


def _as_written(data, line_id: str) -> str:
    did, nid = line_id.rsplit(":", 1)
    c = data.claims.get(did)
    t = (c.tokens.get(nid) if c else None) or {}
    return t.get("raw") or ("(added by a reviewer)" if nid.startswith("R") else nid)


def _balance_before(ledger: list[dict], did: str, order: list[str]) -> str:
    """Balance after the last entry of a claim before `did` (the opening balance when there is none)."""
    pos = order.index(did)
    bal = ledger[0]["bal"]
    for e in ledger[1:]:
        if e.get("claim") in order[:pos]:
            bal = e["bal"]
    return bal


def _processing(ctx: Context, did: str, v: dict, draft: dict | None) -> tuple[dict, list[dict], dict]:
    """The processing block of claim `did`, the shipment ledger rows and, while editing, the void choices."""
    data = ctx.data
    c = data.claims[did]
    sh = data.shipments[c.gid]
    pos = {d: data.claims[d].position for d in sh.claim_ids}
    built = v["ledger"]
    rows = built["ledger"]
    by_id = {e["entry_id"]: e for e in rows}
    voided_by = {e["voids_entry"]: e for e in rows[1:] if e["action"] == VOID}
    entries, later = [], []
    mine_decided = ctx.decided(did)
    for e in rows[1:]:
        target = by_id.get(e["voids_entry"]) if e["action"] == VOID else None
        state = ctx.entry_state(c.gid, e)
        item = {"id": e["entry_id"], "action": e["action"],
                "action_label": ACTIONS[e["action"]]["label"] if mine_decided else PR["actions"][e["action"]],
                "state": state, "state_label": PR["entry_states"][state]["label"],
                "changed_mark": PR["changed_mark"] if state == "CHANGED" else "",
                "line_id": e["line_id"], "amount": ("+" if Decimal(e["amount"]) > 0 else "") + money(Decimal(e["amount"])),
                "charge": charge_name(e["charge"]) or "(no charge named)", "charge_hover": charge_hover(e["charge"]),
                "as_written": _as_written(data, e["line_id"]), "by_code": e["by_code"], "by_reviewer": e["by_reviewer"],
                "trigger": e["trigger"], "trigger_label": TRIGGERS[e["trigger"]]["label"] if e["trigger"] else "",
                "trigger_definition": TRIGGERS[e["trigger"]]["definition"] if e["trigger"] else "",
                "target": ({"did": target["claim"], "label": f"Claim {pos[target['claim']]} · {_as_written(data, target['line_id'])}"}
                           if target else None), "notes": [], "flag_red": False}
        if e["claim"] == did:
            entries.append(item)
            w = voided_by.get(e["entry_id"])
            if e["action"] == "PROCESS" and w is not None and w["claim"] != did:
                said = PR["voided_by"] if ctx.decided(w["claim"]) else PR["void_proposed_by"]
                later.append({"text": said.format(n=pos[w["claim"]]), "did": w["claim"],
                              "line": item["as_written"], "amount": item["amount"]})
    mine = (draft if draft is not None else ctx.corr.get(did)) or {}
    removed = [{"line_id": lid, "label": f"Claim {pos.get(LG_claim(lid), '?')} · {_as_written(data, lid)}"}
               for lid in (mine.get("voids") or {}).get("remove") or []]
    choices = {}
    if draft is not None:
        opt = data.void_options(c.gid, did, ctx.corr | {did: draft})
        choices = {"addable": [{"line_id": lid, "label": f"Claim {pos[LG_claim(lid)]} · {_as_written(data, lid)}"}
                               for lid in opt["addable"] if lid not in ((draft.get("voids") or {}).get("add") or [])],
                   "removable": opt["removable"]}
    ledger = [{"claim": None, "t": TERMS["ledger"]["opening"]["label"], "action": "", "line": "", "amount": "",
               "bal": money(_dec_or_none(rows[0]["balance"])) if rows[0]["balance"] is not None else "", "head": True,
               "void": False, "mine": False, "state": None, "state_label": ""}]
    for e in rows[1:]:
        state = ctx.entry_state(c.gid, e)
        ledger.append({"claim": e["claim"], "t": f"Claim {pos[e['claim']]}",
                       "action": ACTIONS[e["action"]]["label"] if ctx.decided(e["claim"]) else PR["actions"][e["action"]],
                       "state": state, "state_label": PR["entry_states"][state]["label"],
                       "line": f"{charge_name(e['charge']) or '(no charge named)'} · {_as_written(data, e['line_id'])}"
                               + (f" (claim {pos[LG_claim(e['line_id'])]})" if e["action"] == VOID else ""),
                       "amount": ("+" if Decimal(e["amount"]) > 0 else "") + money(Decimal(e["amount"])),
                       "bal": money(_dec_or_none(e["balance"])) if e["balance"] is not None else money(Decimal(e["running_change"])),
                       "void": e["action"] == VOID, "mine": e["claim"] == did, "head": False})
    block = {"title": TERMS["ledger"]["block_title"] if mine_decided else PR["block_title"],
             "note": TERMS["ledger"]["block_note"] if mine_decided else PR["block_note"], "entries": entries, "voided_later": later, "removed": removed,
             "incomplete": not rows[0].get("complete", True), "complete": built["ledger_complete"],
             "problems": built["ledger_problems"]}
    return block, ledger, choices


def LG_claim(line_id: str) -> str:
    return line_id.rsplit(":", 1)[0]


def _dec_or_none(x):
    return None if x is None else Decimal(str(x))


def describe_voids(data, did: str, clean: dict, view: dict) -> list[str]:
    """Readable list of the voids a correction removed or added, for the log."""
    sh = data.shipments[data.claims[did].gid]
    pos = {d: data.claims[d].position for d in sh.claim_ids}
    out = []
    for key, verb in (("remove", "removed the void of"), ("add", "added a void of")):
        for lid in (clean.get("voids") or {}).get(key) or []:
            out.append(f"{verb} claim {pos.get(LG_claim(lid), '?')} {_as_written(data, lid)}")
    return out


# ------------------------------------------------------------------- task 40: the shipment ledger
def suggestion_list(ctx: Context, gid: str, v: dict) -> list[dict]:
    """The suggestions of one shipment as the ledger shows them, each with its state. From the view's roll-up result
    (so they follow corrections), plus every suggestion a reviewer confirmed or dismissed (kept as it was shown then:
    once its amounts are out of the total the roll-up no longer makes it). `state`: CONFIRMED while the reviewer's
    confirmation stands and none of its amounts is in the total, DISMISSED, else OPEN. Never part of a total."""
    saved = (ctx.ship.get(gid) or {}).get("suggestions") or {}
    built = v["ledger"]
    posted = set(built["process_entry"]) - set(built["void_entry"])
    out: dict[str, dict] = {}
    for s in v["result"].get("suggestions") or []:
        out[s.get("key") or LG.suggestion_key(s)] = dict(s)
    for key, x in saved.items():
        out.setdefault(key, dict(x.get("snap") or {}))
    res = []
    for key, s in out.items():
        stored = (saved.get(key) or {}).get("state")
        state = "DISMISSED" if stored == "DISMISSED" else \
            "CONFIRMED" if stored == "CONFIRMED" and not any(x in posted for x in s.get("removes") or []) else "OPEN"
        res.append(s | {"key": key, "state": state, "took_out": (saved.get(key) or {}).get("took_out") or []})
    return res


def _flag_marks(types) -> list[dict]:
    return [{"type": t, "label": FLAG_TYPES[t]["label"], "cls": "ft-" + t} for t in FLAG_TYPES if t in types]


def ledger_rows(ctx: Context, gid: str, v: dict, open_did: str | None = None) -> list[dict]:
    """The whole-shipment ledger as the claim page shows it (and as the `ledger` export writes it), in order: the
    Original row; per claim a header row, its void entries, its lines in text order (posted, or taken out by a
    reviewer: kept in place, `excluded`, contributing nothing), its suggestion rows; the New total row. Every amount
    and balance is formatted here; `raw` is the amount as the edit box shows it. `mine` marks the rows of the claim
    being reviewed (`open_did`). Balances run in this order from the view's original amount; the New total is the
    view's own."""
    data = ctx.data
    sh = data.shipments[gid]
    built = v["ledger"]
    entries = built["ledger"]
    reading_rows = {f"{did}:{r['id']}": r for did, rr in v["rows"].items() for r in rr}
    pos = {d: data.claims[d].position for d in sh.claim_ids}
    proc = {e["line_id"]: e for e in entries[1:] if e["action"] == "PROCESS"}
    sugs = suggestion_list(ctx, gid, v)
    ftypes: dict[str, set] = {}
    for d in sh.claim_ids:
        for f in data.claims[d].flags:
            for t in f["targets"]:
                if t["number_id"]:
                    ftypes.setdefault(f"{d}:{t['number_id']}", set()).add(f["type"])
            for act, lid in f.get("entries") or []:
                if act == "PROCESS":
                    ftypes.setdefault(lid, set()).add(f["type"])
    took_out = (ctx.ship.get(gid) or {}).get("removed") or {}
    orig, porig = v["original"], v["parser_original"]
    over = orig != porig
    run = Decimal("0")

    def bal() -> str:
        return money(orig + run) if orig is not None else money(run)

    def base(row: str, where: str, **kw) -> dict:
        return {"row": row, "where": where, "line": "", "flags": [], "amount": "", "parser_amount": "", "balance": "",
                "in_total": None, "state": None, "state_label": "", "mine": False} | kw

    rows = [base("ORIGINAL", "", line=TERMS["ledger"]["opening"]["label"], amount=money(orig), in_total=True,
                 raw=format(orig, "f") if orig is not None else "", parser_amount=money(porig) if over else "",
                 overridden=over, balance=money(orig), state="CHANGED" if over else None,
                 state_label=PR["entry_states"]["CHANGED"]["label"] if over else "")]
    for did in sh.claim_ids:
        c = data.claims[did]
        where = f"Claim {pos[did]}"
        rs = ctx.rstatus(did)
        mine = did == open_did
        rows.append(base("CLAIM", where, did=did, claim_no=pos[did], date=nice_date(c.event_time), review=rs,
                         review_label=RS[rs], line=nice_date(c.event_time), state_label=RS[rs], mine=mine))
        for e in entries[1:]:
            if e["claim"] != did or e["action"] != VOID:
                continue
            run += Decimal(e["amount"])
            st = ctx.entry_state(gid, e)
            source = reading_rows.get(e["line_id"], {})
            kind = source.get("kind", "")
            rows.append(base("VOID", where, did=did, claim_no=pos[did], entry_id=e["entry_id"], line_id=e["line_id"],
                             kind_label=KINDS.get(kind, {}).get("label", ""), charge_code=e["charge"] or "",
                             line=f"{amount_charge_name(kind, e['charge']) or '(no charge named)'} · {_as_written(data, e['line_id'])}"
                                  f" (claim {pos.get(LG_claim(e['line_id']), '?')})",
                             amount=money(Decimal(e["amount"])), balance=bal(), in_total=True, state=st,
                             state_label=PR["entry_states"][st]["label"], by_reviewer=e["by_reviewer"], mine=mine))
        seen = set()
        for r in v["rows"][did]:
            lid = f"{did}:{r['id']}"
            e = proc.get(lid)
            excluded = e is None and r["reason"] == "removed" and r["kind"] in MONEY_KINDS
            if e is None and not excluded:
                continue
            seen.add(lid)
            p = r["parser"]
            was = took_out.get(lid)                # the reason edit it had before it was taken out in the ledger
            credit = Decimal(e["amount"]) < 0 if e is not None else \
                (was == "credit" if was else bool(p and p["reason"] == "credit"))
            signed = Decimal(e["amount"]) if e is not None else (-r["value"] if credit else r["value"])
            if e is not None:
                run += signed
                st = ctx.entry_state(gid, e)
            name = amount_charge_name(r["kind"], r["charge"]) or "(no charge named)"
            written = r["as_written"] or "(added by a reviewer)"
            changed = bool(p is not None and r["changed"]["value"])
            rows.append(base(
                "LINE", where, did=did, claim_no=pos[did], line_id=lid, nid=r["id"],
                entry_id=e["entry_id"] if e is not None else None, charge=name, charge_hover=charge_hover(r["charge"]),
                kind_label=KINDS[r["kind"]]["label"], charge_code=r["charge"],
                as_written=written, line=f"{name} · {written}", flags=_flag_marks(ftypes.get(lid, ())),
                amount=money(signed), raw=format(r["value"], "f"), changed=changed,
                parser_amount=money(-p["value"] if credit else p["value"]) if changed else "",
                balance=bal() if e is not None else "", in_total=e is not None, excluded=excluded,
                state=st if e is not None else "REMOVED",
                state_label=PR["entry_states"][st]["label"] if e is not None else SG["not_counted"],
                added=r["added"], mine=mine))
        for lid, e in proc.items():               # an entry with no reading row (not expected): still listed
            if e["claim"] == did and lid not in seen:
                run += Decimal(e["amount"])
                st = ctx.entry_state(gid, e)
                rows.append(base("LINE", where, did=did, claim_no=pos[did], line_id=lid, nid=e["number_id"],
                                 entry_id=e["entry_id"], charge=charge_name(e["charge"]) or "(no charge named)",
                                 charge_hover=charge_hover(e["charge"]), as_written=_as_written(data, lid),
                                 line=f"{charge_name(e['charge']) or '(no charge named)'} · {_as_written(data, lid)}",
                                 flags=_flag_marks(ftypes.get(lid, ())), amount=money(Decimal(e["amount"])),
                                 raw=format(abs(Decimal(e["amount"])), "f"), changed=False, balance=bal(),
                                 in_total=True, excluded=False, state=st, state_label=PR["entry_states"][st]["label"],
                                 added=False, mine=mine))
        for s in sugs:
            if s.get("claim") != did:
                continue
            t = s.get("review_type")
            rows.append(base(
                "SUGGESTION", where, did=did, claim_no=pos[did], key=s["key"], strength=s.get("strength"),
                strength_label=s.get("strength_label") or "", review_type=t,
                flags=_flag_marks({t}) if t in FLAG_TYPES else [], cls="ft-" + t if t in FLAG_TYPES else "",
                line=s.get("reason") or "", amount=money(Decimal(str(s["amount"]))), in_total=False,
                state=s["state"], state_label=SG["states"][s["state"]]["label"],
                state_definition=SG["states"][s["state"]]["definition"], not_counted=SG["not_counted"],
                removes=list(s.get("removes") or []), mine=mine))
    rows.append(base("TOTAL", "", line=ES["new_total"]["label"] + SUFFIX, balance=money(v["new_total"]),
                     in_total=None, definition=ES["new_total"]["definition"]))
    for k, r in enumerate(rows):
        r["n"] = k + 1
    return rows


def shipment_log(ctx: Context, gid: str) -> list[dict]:
    """The change log of one shipment, newest first: every log entry of its claims and its shipment-level entries
    (payload `gid`). `before` and `after` are the values the action wrote to its payload ('' when it has none)."""
    ids = set(ctx.data.shipments[gid].claim_ids)
    out = []
    for e in reversed(ctx.store.log()):
        p = json.loads(e["payload"]) if e["payload"] else {}
        p = p if isinstance(p, dict) else {}
        if e["dispute_id"] not in ids and p.get("gid") != gid:
            continue
        c = ctx.data.claims.get(e["dispute_id"]) if e["dispute_id"] else None
        out.append({"seq": e["seq"], "at": str(e["at"]).replace("T", " ")[:19], "reviewer": e["reviewer_id"],
                    "action": e["action"], "action_label": LA.get(e["action"], e["action"]),
                    "claim": f"Claim {c.position}" if c else "Shipment", "detail": reword(e["detail"]),
                    "field": p.get("field") or "", "before": "" if p.get("before") is None else str(p["before"]),
                    "after": "" if p.get("after") is None else str(p["after"])})
    return out


def change_sentences(ctx: Context, did: str) -> list[str]:
    """Task 40e: the saved correction of a claim as readable sentences (the same as the log writes when it is
    saved); empty when the claim has none in force."""
    corr = ctx.corr.get(did)
    if not corr:
        return []
    view = ctx.view(ctx.data.claims[did].gid)
    return describe_changes(view["rows"][did]) + describe_voids(ctx.data, did, corr, view)


def suggestion_decisions(ctx: Context, did: str) -> list[dict]:
    """Task 40e: the suggestions of claim `did` a reviewer confirmed or dismissed (as the ledger shows them now)."""
    gid = ctx.data.claims[did].gid
    return [s for s in suggestion_list(ctx, gid, ctx.view(gid)) if s.get("claim") == did and s["state"] != "OPEN"]


def claim_changes(ctx: Context, did: str) -> list[str]:
    """Task 40e: everything No changes needed would undo on a claim: the sentences of its saved correction and one
    sentence per suggestion of this claim that is confirmed or dismissed."""
    return change_sentences(ctx, did) + [
        f"Suggestion {'confirmed' if s['state'] == 'CONFIRMED' else 'dismissed'}: {s.get('reason') or ''}".rstrip()
        for s in suggestion_decisions(ctx, did)]


DECISION_ACTIONS = ("ACCEPTED", "PUT_ON_HOLD", "DECISION_UNDONE", "MAKE_CHANGES", "REOPENED")
NO_DECISION = "No decision"


def _status_label(code) -> str:
    return RS.get(code, str(code)) if code else NO_DECISION


def _before_after(action: str, p: dict) -> tuple[str, str]:
    """`before` and `after` of one log record, as words (task 40e); '' when the record does not say."""
    if action == "CORRECTED":
        return "; ".join(p.get("changes_before") or []), "; ".join(p.get("changes_after") or [])
    if action in DECISION_ACTIONS:
        before = _status_label(p["was"]) if "was" in p else ("" if action != "REOPENED" else RS["CORRECTED"])
        if "now" in p:
            after = _status_label(p["now"])
        elif action == "DECISION_UNDONE":            # written before task 40e: `restored` (hold) or back to none
            after = _status_label(p.get("restored"))
        else:
            after = {"ACCEPTED": RS["ACCEPTED"], "PUT_ON_HOLD": RS["ON_HOLD"]}.get(action, before)
        return before, after
    said = lambda x: "" if x is None else str(x)  # noqa: E731
    return said(p.get("before")), said(p.get("after"))


def claim_audit(ctx: Context, did: str) -> list[dict]:
    """Task 40e: the audit trail of one claim, newest first: every log record about it, one item per record. A
    record is about the claim when it is the record's claim, when a ledger record's status changes name it or its
    line belongs to it, or when it is about a suggestion of this claim (by key, from the suggestions the shipment
    has now and those kept in the shipment state)."""
    gid = ctx.data.claims[did].gid
    keys = {s["key"] for s in suggestion_list(ctx, gid, ctx.view(gid)) if s.get("claim") == did}
    out = []
    for e in reversed(ctx.store.log()):
        p = json.loads(e["payload"]) if e["payload"] else {}
        p = p if isinstance(p, dict) else {}
        about = e["dispute_id"] == did
        if not about and p.get("gid") == gid:
            status = p.get("status") if isinstance(p.get("status"), dict) else {}
            lines = [p.get("line_id")] + list(p.get("lines") or [])
            about = (did in status or any(isinstance(x, str) and LG_claim(x) == did for x in lines)
                     or p.get("key") in keys)
        if not about:
            continue
        before, after = _before_after(e["action"], p)
        out.append({"seq": e["seq"], "at": str(e["at"]).replace("T", " ")[:19], "who": e["reviewer_id"],
                    "action": e["action"], "action_label": LA.get(e["action"], e["action"]),
                    "what": reword(e["detail"]), "before": before, "after": after})
    return out


def shipment_ledger(ctx: Context, gid: str, v: dict, open_did: str | None = None) -> dict:
    """What the ledger card of the claim page shows: the rows, the change log and the sentence on how a ledger
    edit changes a claim's review status."""
    return {"gid": gid, "rows": ledger_rows(ctx, gid, v, open_did), "log": shipment_log(ctx, gid),
            "status_rule": TERMS["ledger"]["status_rule"], "new_total": money(v["new_total"]),
            "complete": v["ledger"]["ledger_complete"]}


# task 40f: which column of the parse table a flag's decision point marks. A point with no column of its own (claim,
# order) marks the whole row when the flag names a number, else nothing in the table (the issue is about the claim).
FIELD_OF_POINT = {"value": "as_written", "what": "what", "charge": "charge", "counted": "counted"}
FIELD_LABEL = {"as_written": "As written", "what": "What it is", "charge": "Charge", "counted": "Counted in total",
               "row": "the whole number"}


def claim_issues(ctx: Context, did: str, lrows: list[dict]) -> list[dict]:
    """Task 40f: the issues of one claim, numbered from 1: one per flag shown on the claim (in the order of the flag
    types, then as stored). Each says where it is (`where`: the numbers and the field of each, empty = the whole
    claim), what it is (`reason`, the flag's sentence), and what is suggested (`advice`; `suggestions`: the ledger's
    suggestion rows of this claim that come from the same flag code, with their state). A suggestion whose flag is not
    shown on the claim becomes an issue of its own. The numbers are the small notes of the ledger."""
    c = ctx.data.claims[did]
    order = list(FLAG_TYPES)
    flags = sorted(enumerate(c.flags), key=lambda kf: (order.index(kf[1]["type"]) if kf[1]["type"] in order else 99, kf[0]))
    sugs = [r for r in lrows if r["row"] == "SUGGESTION" and r.get("did") == did]
    adv = TERMS["issues"]["advice"]
    used: set[str] = set()
    out: list[dict] = []

    def sug_item(r: dict) -> dict:
        return {"key": r["key"], "state": r["state"], "state_label": r["state_label"], "amount": r["amount"],
                "line": r["line"], "strength_label": r.get("strength_label") or "", "removes": list(r.get("removes") or [])}
    for _, f in flags:
        where = []
        for t in f.get("targets") or []:
            tok = c.tokens.get(t.get("number_id")) if t.get("number_id") else None
            if tok is not None:
                fields = [FIELD_OF_POINT.get(t.get("point"), "row")]
                # the model's own doubt about what a number is ("kind or status ambiguous", decision point `counted`
                # in flag_types.yaml): what is in doubt is what the number is, so What it is and Charge are marked
                if f["code"] == "RUN.AGENT.UNCERTAINTY_REPORTED" and t.get("point") == "counted":
                    fields = ["what", "charge"]
                for field in fields:
                    item = {"id": tok["id"], "as_written": tok["raw"], "point": t.get("point"), "field": field,
                            "field_label": FIELD_LABEL[field]}
                    if item not in where:
                        where.append(item)
        mine = [r for r in sugs if r["key"].split("|")[0] == f["code"] and r["key"] not in used]
        used |= {r["key"] for r in mine}
        t = FLAG_TYPES[f["type"]]
        out.append({"type": f["type"], "label": t["label"], "cls": "ft-" + f["type"], "code": f["code"],
                    "reason": f.get("reason") or "", "where": where, "advice": adv.get(f["type"], ""),
                    "suggestions": [sug_item(r) for r in mine]})
    for r in sugs:
        if r["key"] not in used:
            t = r.get("review_type") if r.get("review_type") in FLAG_TYPES else "TWO_READINGS"
            out.append({"type": t, "label": FLAG_TYPES[t]["label"], "cls": "ft-" + t, "code": r["key"].split("|")[0],
                        "reason": "", "where": [], "advice": "", "suggestions": [sug_item(r)]})
    for k, x in enumerate(out):
        x["n"] = k + 1
    return out


RELATION_FLAGS = ("SHIP.ROLLUP.RATIO_FOR_REVIEW", "SHIP.ROLLUP.SAME_CHARGE_ADDED", "SHIP.ROLLUP.SAME_AMOUNT_EARLIER",
                  "SHIP.ROLLUP.RELATION_UNDECIDED", "SHIP.ROLLUP.SUSPECTED_DUPLICATE", "SHIP.ROLLUP.ECHO_OF_HISTORY_AMOUNT")


def claim_sections(ctx: Context, did: str, issues: list[dict]) -> list[dict]:
    """Task 40g: the issues of a claim by place: one section per number an issue is about (titled with the value
    read), plus one for the claim as a whole. Inside a section each thing is said once, in words for a reviewer
    (review_terms.yaml `issues.plain`, by flag code; the flag's own sentence when there is none):
     - a number joined from digit groups: one sentence; the model's own doubt about that same reading is not repeated;
     - a relation to an earlier claim that has a suggestion: one item with the suggestion's Confirm and Dismiss; the
       other relation flags of that place, which say the same thing, are not repeated;
     - a suggestion that takes out one line of this claim sits at that line's number.
    Returns [{"key" (number id or "claim"), "title", "n" (1..), "items": [{"type", "cls", "label", "text",
    "suggestion" (or None)}]}]. Counts, lists and the review queue are not touched: they use the flags."""
    c = ctx.data.claims[did]
    plain = TERMS["issues"]["plain"]
    val = {}
    for tid, tok in c.tokens.items():
        try:
            val[tid] = money(RunData.token_value(tok)) if "." in str(tok["raw"]) or "$" in str(tok["raw"]) else plain_number(RunData.token_value(tok))
        except Exception:  # noqa: BLE001
            val[tid] = str(tok["raw"])
    by: dict[str, list[dict]] = {}
    for x in issues:
        locs = list(dict.fromkeys(w["id"] for w in x["where"]))
        if not locs:
            mine = {r.rsplit(":", 1)[1] for g in x["suggestions"] for r in g["removes"] if r.rsplit(":", 1)[0] == did}
            if len(mine) != 1 and x["suggestions"] and x["code"] in RELATION_FLAGS:
                # a relation to an earlier claim is about this claim's amount: the number another relation flag
                # names, else the claim's only amount in the ledger
                mine = {w["id"] for y in issues if y["code"] in RELATION_FLAGS for w in y["where"]}
                if len(mine) != 1:
                    mine = {ln["number_id"] for ln in ctx.data.shipments[c.gid].stored.get("lines") or [] if ln["explanation"] == did}
            locs = sorted(mine) if len(mine) == 1 else ["claim"]
        for loc in locs:
            by.setdefault(loc, []).append(x)
    order = [t for t in c.tokens if t in by] + (["claim"] if "claim" in by else [])
    out = []
    for loc in order:
        xs = by[loc]
        codes = {x["code"] for x in xs}
        with_sug = any(x["suggestions"] for x in xs if x["code"] in RELATION_FLAGS)
        items, seen = [], set()
        for x in xs:
            fields = {w["field"] for w in x["where"] if w["id"] == loc}
            if x["code"] == "RUN.AGENT.UNCERTAINTY_REPORTED" and "NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM" in codes and fields <= {"as_written"}:
                continue                          # the same doubt as the joined digit groups: said once
            if x["code"] in RELATION_FLAGS and with_sug and not x["suggestions"]:
                continue                          # the same relation as the suggestion of this place: said once
            raw = str(c.tokens[loc]["raw"]) if loc in c.tokens else ""
            parts = " and ".join(p.strip("$,") .rstrip("0").rstrip(".") if "." in p else p.strip("$,") for p in raw.split() if p.strip("$,"))
            labels = list(dict.fromkeys(w["field_label"] for w in x["where"] if w["id"] == loc))
            note = x["reason"].split(": ", 1)[1].strip() if x["code"] == "RUN.AGENT.UNCERTAINTY_REPORTED" and ": " in (x["reason"] or "") else ""
            fill = {"value": val.get(loc, ""), "parts": parts, "fields": " and ".join(labels)}
            if x["suggestions"]:
                for g in x["suggestions"]:
                    amt = g["amount"].lstrip("-")
                    head = g["line"].split(" If ")[0].split(" Suggested")[0].strip()
                    kind = "duplicate" if x["code"] == "SHIP.ROLLUP.SUSPECTED_DUPLICATE" else "update"
                    text = head + " " + plain["suggestion_" + kind].format(amount=amt)
                    items.append({"type": x["type"], "cls": x["cls"], "label": x["label"], "text": text, "suggestion": g})
                continue
            key = x["code"]
            if x["code"] == "RUN.AGENT.UNCERTAINTY_REPORTED":
                key += ":" + ("what" if fields & {"what", "charge"} else "as_written" if "as_written" in fields else "counted" if "counted" in fields else "claim")
            text = (plain.get(key) or plain.get(x["code"]) or x["reason"] or x["label"]).format(**fill)
            if note:
                text += " " + plain["model_note"].format(note=note)
            if text not in seen:
                seen.add(text)
                items.append({"type": x["type"], "cls": x["cls"], "label": x["label"], "text": text, "suggestion": None})
        if items:
            out.append({"key": loc, "title": val.get(loc) if loc != "claim" else TERMS["issues"]["this_claim"], "items": items})
    for k, sec in enumerate(out):
        sec["n"] = k + 1
    return out


def plain_number(x) -> str:
    return plain(x)


def _issue_marks(ctx: Context, gid: str, lrows: list[dict]) -> dict[str, list[dict]]:
    """Per claim of the shipment its issues; also writes the small notes onto the ledger rows: every CLAIM row gets
    `issues` [{n, type, label}], every SUGGESTION row `issue_n` (the number of its issue on its claim)."""
    by = {d: claim_issues(ctx, d, lrows) for d in ctx.data.shipments[gid].claim_ids}
    # task 40g: one small mark per place with an issue: on the amount row of that number, or on the claim's heading
    # row for what is about the claim as a whole or about a number that is not a line of the ledger
    secs = {d: claim_sections(ctx, d, by[d]) for d in by}
    lines = {r["line_id"] for r in lrows if r["row"] == "LINE"}
    for r in lrows:
        ss = secs.get(r.get("did"), [])
        if r["row"] == "CLAIM":
            r["issues"] = [{"n": x["n"], "type": x["type"], "label": x["label"]} for x in by.get(r["did"], [])]
            r["mark"] = next((x["n"] for x in ss if x["key"] == "claim" or f"{r['did']}:{x['key']}" not in lines), None)
        elif r["row"] == "LINE":
            r["mark"] = next((x["n"] for x in ss if x["key"] == r.get("nid") or f"{r['did']}:{x['key']}" == r["line_id"]), None)
        elif r["row"] == "SUGGESTION":
            r["issue_n"] = next((x["n"] for x in by.get(r["did"], []) if any(g["key"] == r["key"] for g in x["suggestions"])), None)
    _issue_marks.sections = secs
    return by


def claim_view(ctx: Context, did: str, batch: bool = False, draft: dict | None = None) -> dict:
    """Everything the claim page shows (task 29 section 3; task 30: the processing block, the three totals from the
    ledger, the shipment ledger). `draft`: a validated correction to show instead of the saved one (Preview);
    nothing is saved."""
    data = ctx.data
    c = data.claims[did]
    sh = data.shipments[c.gid]
    v = ctx.view(c.gid, {did: draft} if draft is not None else None)
    rows = v["rows"][did]
    by_num: dict[str, list[tuple[dict, str]]] = {}
    top = []
    ids = {r["id"] for r in rows}
    block, ledger, choices = _processing(ctx, did, v, draft)
    for f in c.flags:                         # a flag marks the rows it targets, else the entries it is about, else top
        placed = False
        for t in f["targets"]:
            if t["number_id"] in ids:
                by_num.setdefault(t["number_id"], []).append((f, t["point"]))
                placed = True
        keys = {tuple(k) for k in f.get("entries") or []}
        for e in block["entries"]:
            if (e["action"], e["line_id"]) in keys and not placed:
                e["notes"].append(_flag_note(f))
                e["flag_red"] = e["flag_red"] or FLAG_TYPES[f["type"]]["red"]
                e["flagged"] = True
        if not placed and not any(e.get("flagged") and (e["action"], e["line_id"]) in keys for e in block["entries"]):
            top.append(_flag_note(f))
    out_rows = []
    for r in rows:
        fl = by_num.get(r["id"], [])
        seen, notes = set(), []
        for f, _ in fl:
            if id(f) not in seen:
                seen.add(id(f))
                notes.append(_flag_note(f))
        p = r["parser"]
        out_rows.append({
            "id": r["id"], "as_written": r["as_written"] or "(added by you)", "added": r["added"],
            "value": plain(r["value"]), "value_text": money(r["value"]) if r["kind"] in LEDGER_KINDS else plain(r["value"]),
            # task 40g: the value the parser read (a reviewer's changed amount is shown in the ledger only)
            "read_text": (money(p["value"]) if p["kind"] in LEDGER_KINDS else plain(p["value"])) if p and not r["added"] else "(added by you)",
                        "kind": r["kind"], "kind_label": KINDS[r["what"]]["label"], "what": r["what"],
            "what_mark": TERMS["stated_amount_due_mark"] if r["stated_due_mark"] else "",
            "charge": r["charge"], "charge_name": amount_charge_name(r["kind"], r["charge"]), "charge_hover": charge_hover(r["charge"]),
            "handling": r["handling"], "handling_label": TERMS["handling"][r["handling"]]["label"],
            "reason": r["reason"], "reason_label": REASONS[r["reason"]]["label"],
            "into_total": money(r["into_total"]), "forced": r["forced"], "changed": r["changed"],
            "flag_points": sorted({pt for _, pt in fl}), "flag_red": any(FLAG_TYPES[f["type"]]["red"] for f, _ in fl),
            "notes": notes,
            "was": None if r["added"] or not any(r["changed"].values()) else
                   f"Parser read: {money(p['value']) if p['kind'] in LEDGER_KINDS else plain(p['value'])} · "
                   f"{KINDS[p['kind']]['label']}" + (f" · {charge_name(p['charge'])}" if p["charge"] else "")
                   + f" · {handling_text(p['reason'])}"})
    money_rows = [r for r in rows if r["kind"] in MONEY_KINDS]
    n_proc = sum(1 for r in money_rows if r["handling"] == "PROCESSED")
    n_claims = len(sh.claim_ids)
    mine_rows = [e for e in ledger if e.get("claim") == did]
    after = mine_rows[-1]["bal"] if mine_rows else _balance_before(ledger, did, sh.claim_ids)
    proc, vd = v["processed"][did], v["voided"][did]
    sign = lambda x: ("+" if x > 0 else "") + money(x)  # noqa: E731
    LT = TERMS["ledger"]["totals"]
    st = ctx.states.get(did) or {}
    q = ctx.qpos.get(did)
    in_batch = bool(batch and q)
    nav = None
    if in_batch:
        qids = [x["dispute_id"] for x in ctx.queue]
        i = qids.index(did)
        done = sum(1 for d in qids if ctx.rstatus(d) in DECIDED)
        nav = {"mode": "batch", "pos": i + 1, "n": len(qids), "done": done, "reason": QR[q["reason"]],
               "prev": qids[i - 1] if i > 0 else None, "next": qids[i + 1] if i + 1 < len(qids) else None}
    else:
        order = sh.claim_ids
        i = order.index(did)
        nav = {"mode": "single", "pos": i + 1, "n": len(order),
               "prev": order[i - 1] if i > 0 else None, "next": order[i + 1] if i + 1 < len(order) else None}
    rs = ctx.rstatus(did)
    n_dec = sum(1 for d in sh.claim_ids if ctx.decided(d))
    rv = ctx.reviewed(c.gid)                 # task 38 (U-05): the same count as the Shipments list and shipment page
    reviewed_text = PR["reviewed"].format(n=rv["n"], m=rv["m"]) + (
        f" ({rv['on_hold']} {RS['ON_HOLD'].lower()})" if rv["on_hold"] else "")
    reading_state = ctx.proposal_state(did) or "PROPOSED"
    changes = claim_changes(ctx, did)        # task 40e: of the saved state (a draft is not a saved change)
    _sl = shipment_ledger(ctx, c.gid, v, did)
    # task 40f: the issues of this claim (numbered; the ledger's small notes carry the same numbers) and, per number
    # of the parse table, which cells an issue points at
    issues_by = _issue_marks(ctx, c.gid, _sl["rows"])
    issues = issues_by.get(did, [])
    sections = _issue_marks.sections.get(did, [])
    sec_of = {x["key"]: x["n"] for x in sections}
    for r in out_rows:
        r["section"] = sec_of.get(r["id"])
        cells: dict[str, dict] = {}
        for x in issues:
            for w in x["where"]:
                if w["id"] != r["id"]:
                    continue
                cell = cells.setdefault(w["field"], {"cls": x["cls"], "issues": [], "unsure": False})
                cell["issues"].append(x["n"])
                cell["unsure"] = cell["unsure"] or x["type"] == "MODEL_UNSURE"
        r["cells"] = cells
        r["counted"] = r["handling"] == "PROCESSED"
        r["counted_label"] = TERMS["issues"]["counted"]["is_counted" if r["counted"] else "not_counted"]
    return {
        "did": did, "gid": c.gid, "carrier": sh.carrier, "position": c.position, "n_claims": n_claims,
        "title": f"Claim {c.position} of {n_claims} · shipment {c.gid}",
        "status": c.status, "status_label": PS[c.status], "no_reading": c.no_reading, "review": rs,
        "review_label": RS[rs], "note": st.get("note") or "", "has_saved_correction": bool(st.get("correction")),
        "saved_correction": st.get("correction"), "nav": nav,
        "n_changes": len(changes), "changes": changes, "audit": claim_audit(ctx, did),
        "segments": _segments(c.text, rows) if c.text.strip() else [{"t": "(the carrier left this field empty)"}],
        "facts": [["Claim date", nice_date(c.event_time)], ["Carrier", sh.carrier or ""], ["Shipment", c.gid],
                  ["Carrier invoice", c.carrier_invoice_no or ""], ["SAP BOL", sh.sap_bol or ""],
                  ["Orders (PK)", ", ".join(o[0] for o in sh.orders if o[0]) or "none"],
                  ["Bill IDs", ", ".join(o[1] for o in sh.orders if o[1]) or "none"],
                  ["Status at the client", TERMS["status_at_ppg_placeholder"]]],
        "others": [{"did": d, "title": f"Claim {data.claims[d].position} · {nice_date(data.claims[d].event_time)}",
                    "text": data.claims[d].text, "review": ctx.rstatus(d), "review_label": RS[ctx.rstatus(d)],
                    "status_at_ppg": "Status at the client: not provided"} for d in sh.claim_ids if d != did],
        "top_notes": top, "rows": out_rows, "n_flags": len(c.flags), "block": block, "void_choices": choices,
        "totals": [
            {"k": "1 · " + LT["read"], "v": money(sum((r["value"] for r in money_rows), Decimal("0"))),
             "sub": f"{len(money_rows)} amount{'s' if len(money_rows) != 1 else ''} in the text"},
            {"k": "2 · " + LT["processed"], "v": sign(proc),
             "sub": (f"{LT['voided']} {money(vd)} · {LT['net']} {sign(proc + vd)}" if vd else
                     f"{n_proc} of {len(money_rows)} amount{'s' if len(money_rows) != 1 else ''} processed")},
            {"k": "3 · " + (LT["shipment"] if n_dec == n_claims else PR["shipment_total"]), "v": money(v["new_total"]),
             "sub": f"{LT['balance_after']}: {after}"
                    + ("" if n_dec == n_claims else " · " + reviewed_text)}],
        "reviewed_text": reviewed_text,      # task 40c: shown in the ledger head (it was in the third calculation tile)
        "reading_state": reading_state, "reading_state_label": PR["reading_states"][reading_state]["label"],
        "reading_state_definition": PR["reading_states"][reading_state]["definition"],
        "handling_head": TERMS["columns"][4]["label"] if ctx.decided(did) else PR["handling_head"],
        "decided": ctx.decided(did),
        "ledger": ledger, "ledger_complete": v["ledger"]["ledger_complete"], "recomputed": v["recomputed"],
        # task 40: the whole-shipment ledger the page shows and edits (same view object as the reading above)
        "shipment_ledger": _sl, "issues": issues, "sections": sections,
    }


def options() -> dict:
    """Choices of the editable cells: kinds, charge codes (config/taxonomy.yaml), reasons per handling."""
    from freight_lineitems.terms import READING_KINDS, charge_info
    return {"kinds": [{"key": k, "label": KINDS[k]["label"], "money": KINDS[k]["money"], "definition": KINDS[k]["definition"]}
                      for k in READING_KINDS],
            "charges": [{"key": k, "name": charge_info(k)["name"], "hover": charge_hover(k),
                         "definition": charge_info(k)["definition"]} for k in CHARGE_CODES],
            "reasons": [{"key": k, "label": v["label"], "handling": v["handling"], "definition": v["definition"]}
                        for k, v in REASONS.items()]}


def review_summary(ctx: Context, rate: int | None = None) -> dict:
    """Review page tiles and the batch bar (task 29 section 4). `rate`: the rate whose plan to show before the
    start (default: review_terms.yaml); after the start the batch's own rate is used."""
    b = ctx.store.batch()
    q = ctx.queue
    rate = b["rate_pct"] if b else (rate if rate is not None else TERMS["default_spot_check_rate"])
    plan = ctx.store.plan(rate)
    cnt = {s: sum(1 for x in q if ctx.rstatus(x["dispute_id"]) == s) for s in DECIDED}
    held = [x["dispute_id"] for x in q if ctx.rstatus(x["dispute_id"]) == "ON_HOLD"]
    spot = [x for x in q if x["reason"] == "SPOT_CHECK"]
    done = sum(cnt.values())
    return {"started": bool(b), "rate_pct": rate, "rates": list(TERMS["spot_check_rates"]), "plan": plan,
            "n_queue": len(q), "n_done": done, "n_todo": len(q) - done, "counts": cnt,
            "n_mandatory": len(q) - len(spot), "n_spot": len(spot),
            "n_spot_corrected": sum(1 for x in spot if ctx.rstatus(x["dispute_id"]) == "CORRECTED"),
            "n_parsed": plan["n_parsed"], "n_not_in_queue": len(ctx.data.claims) - len(q),
            "started_at": b["started_at"] if b else None, "n_log": len(ctx.store.log()),
            "next": next((x["dispute_id"] for x in q if ctx.rstatus(x["dispute_id"]) not in DECIDED), None),
            # task 38 (audit U-04): claims of the queue on hold; the page is not complete while there are any
            "n_on_hold": len(held), "on_hold_next": held[0] if held else None}


def overview(ctx: Context) -> dict:
    """Tiles of the Shipments page; every number from the server."""
    rows = [ctx.ship_row(g) for g in ctx.data.shipments]
    n_c = len(ctx.data.claims)
    orders = [(g, pk) for g, s in ctx.data.shipments.items() for pk, _ in s.orders if pk]
    return {"n_shipments": len(rows), "n_claims": n_c,
            "per": f"{n_c / len(rows):.1f}" if rows else "0",
            # task 34: the Orders page note (v15: "N orders on M shipments"; shipments with no order number)
            "n_orders": len(orders), "n_order_shipments": len({g for g, _ in orders}),
            "n_no_order": sum(1 for s in ctx.data.shipments.values() if not any(pk for pk, _ in s.orders)),
            "n_carriers": len({s.carrier or "" for s in ctx.data.shipments.values()}),
            "n_reviewed": sum(1 for d in ctx.data.claims if ctx.rstatus(d) in DECIDED),
            "change": money(sum((r["change"] or 0 for r in rows), Decimal("0"))),
            "original": money(sum((r["original"] or 0 for r in rows), Decimal("0")))}


def shipment_page(ctx: Context, gid: str) -> dict:
    r = ctx.ship_row(gid)
    sh = ctx.data.shipments[gid]
    return r | {"original": money(r["original"]), "change": money(r["change"]), "total": money(r["total"]),
                "orders": [list(o) for o in sh.orders], "route": sh.route}


def carrier_page(ctx: Context, carrier: str) -> dict:
    rows = [ctx.ship_row(g) for g, s in ctx.data.shipments.items() if (s.carrier or "") == carrier]
    if not rows:
        raise ValueError("unknown carrier")
    n_c = sum(r["n"] for r in rows)
    n_f = sum(r["n_flagged"] for r in rows)
    return {"carrier": carrier, "n": len(rows), "claims": n_c, "per": f"{n_c / len(rows):.1f}", "flagged": n_f,
            "share": f"{round(100 * n_f / n_c)}%" if n_c else "0%",
            "original": money(sum((r["original"] or 0 for r in rows), Decimal("0"))),
            "change": money(sum((r["change"] or 0 for r in rows), Decimal("0")))}


# ------------------------------------------------------------------- dictionary (task 30 section 7, read only)
def dictionary(feedback: dict | None = None) -> dict:
    """Every word of the review page with its definition, from review_terms.yaml, taxonomy.yaml and charge_map.yaml,
    and the client's confirmation state per item (scratch/client/import_feedback.py; `feedback` is its `items`).
    The state is shown apart from the definition: a requested change is the client's words, not a changed
    definition. Read only: nothing on the page changes a definition."""
    from freight_lineitems import terms as TT
    fb = TT.client_feedback() if feedback is None else feedback
    cs = TERMS["dictionary"]["client_status"]

    def state(item_id: str) -> dict:
        x = fb.get(item_id)
        if not x:
            return {"key": "NONE", "label": cs["NONE"], "comment": "", "date": ""}
        st = x.get("status")
        key = st if st in cs else "NONE"          # a comment without a choice confirms nothing
        label = cs[key]
        return {"key": key, "label": label, "comment": x.get("comment") or "", "date": x.get("date") or ""}

    def items(section: str, pairs) -> list[dict]:
        return [{"id": f"{section}:{k}", **v, "client": state(f"{section}:{k}")} for k, v in pairs]
    charges = [{"id": f"charge:{c['code']}", "label": c["name"], "definition": c["definition"],
                "ppg_names": "; ".join(c["ppg_names"]) or "(not on the client's list)",
                "relation": f"{c['relation_label']}. {c['relation_text']}", "code": c["code"],
                "client": state(f"charge:{c['code']}")} for c in TT.all_charges()]
    rsd = TERMS["review_status_definitions"]
    return {
        "locked": TERMS["dictionary"]["locked"], "locked_note": TERMS["dictionary"]["locked_note"],
        "feedback_loaded": bool(fb), "version": TERMS["version"],
        "sections": [
            {"key": "charge", "title": "Charge", "items": charges},
            {"key": "kind", "title": "What it is", "items": items("kind", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in KINDS.items()))},
            {"key": "handling", "title": "Handling", "items": items("handling", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in TERMS["handling"].items()))},
            {"key": "reason", "title": "Reason", "items": items("reason", ((k, {"label": v["label"], "definition": f"{TERMS['handling'][v['handling']]['label']}. {v['definition']}"}) for k, v in REASONS.items()))},
            {"key": "action", "title": "Processing actions", "items": items("action", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in TT.ACTIONS.items()))},
            {"key": "entry_state", "title": "Proposed or decided (ledger entries)", "items": items("entry_state", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in PR["entry_states"].items()))},
            {"key": "reading_state", "title": "Proposed or decided (readings)", "items": items("reading_state", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in PR["reading_states"].items()))},
            {"key": "proposed_totals", "title": "Totals", "items": items("proposed_totals", [("PROPOSED", {"label": PR["totals"]["label"], "definition": PR["totals"]["definition"]})])},
            {"key": "trigger", "title": "Why a void was made", "items": items("trigger", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in TT.TRIGGERS.items()))},
            {"key": "flag_type", "title": "Flag types", "items": items("flag_type", ((k, {"label": v["label"], "definition": v["definition"]}) for k, v in FLAG_TYPES.items()))},
            {"key": "review_status", "title": "Review status", "items": items("review_status", ((k, {"label": v, "definition": rsd.get(k, "")}) for k, v in RS.items()))},
        ]}
