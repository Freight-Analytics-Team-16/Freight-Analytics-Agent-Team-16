"""Task 29: what the review page shows about one stored run, and the shipment totals under a reviewer's corrections.

What it does: reads one run database read-only (the tables the pipeline wrote; nothing in it is ever changed) and
builds, per claim (a dispute; `explanation` in the pipeline), the rows of its reading (one per number the parser
judged), the flags that point at it (claim flags and shipment flags whose targets point at it), and per shipment the
total. Without corrections every total is the stored shipment result (`shipment_result.result`). With corrections the
shipment is recomputed by the existing roll-up (`pipeline.shipments_of`, the function every evaluation uses) on the
stored readings with the corrections applied, so the same-charge, ratio and BALANCE DUE rules work on the corrected
reading. The parser's reading is never changed: corrections are applied to a copy.

The inputs of the roll-up are rebuilt from the database (number table from `number_token`, reading from the final
attempt's `raw_submission`, source facts from `dispute` and `shipment`). Rebuilding all 813 dev shipments this way
gives the stored results exactly (task 29 check, scratch/ui/t29_check.py); `rollup_inputs_match` repeats that check.

Two things the roll-up cannot express are applied after it, and are marked on the row (`forced`):
 - a reviewer sets Handling = Processed on a line the roll-up replaced: the line counts with its amount;
 - a reviewer sets Handling = Context with a reason other than `history` (for example `restated`): the reading
   marks the number as not asked for (status NONE), so the roll-up leaves it out, and the row shows the reason.

Only `dispute.description_redacted` is read; the raw text and the raw row columns are never read.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from freight_lineitems.checks import region_value
from freight_lineitems.claim import is_history, judgments, status_counted
from freight_lineitems import ledger as LG
from freight_lineitems.ledger import number_handling
from freight_lineitems.terms import (CHARGE_CODES, FLAG_TYPES, KINDS, MONEY_KINDS, PROCESS, PROCESSED, READING_KINDS,
                                     REASONS, TERMS, VOID, handling_of)

LEDGER_KINDS = MONEY_KINDS | {"TOTAL"}            # kinds the shipment ledger lists (money written in the text)
COUNTED, SUPERSEDED, NOT_COUNTED = "COUNTED", "SUPERSEDED", "NOT_COUNTED"
CORRECTION_FIELDS = ("value", "kind", "charge", "reason")
MAX_ADDED_LINES = 20
MAX_VOIDS = 50


def money(x) -> str:
    """A Decimal (or None) as the page shows money: thousands separator, two decimals."""
    if x is None:
        return ""
    return f"{Decimal(x):,.2f}"


def _dec(x) -> Decimal | None:
    if x in (None, "", "None"):
        return None
    return Decimal(str(x))


def open_run_db(path: Path) -> sqlite3.Connection:
    """Open a run database read-only (SQLite `mode=ro`): the page can never change a pipeline table."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"run database not found: {path}")
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


@dataclass
class Claim:
    did: str
    gid: str
    row_number: int
    event_time: str | None
    text: str                                    # redacted text
    carrier_invoice_no: str | None
    pk: str | None
    tokens: dict[str, dict]                      # number id -> raw, span, value, type
    reading: dict | None                         # final attempt's raw_submission, as stored
    rollup_input: dict                           # the pipeline result shape the roll-up reads
    flags: list[dict] = field(default_factory=list)
    no_reading: str | None = None                # None, 'empty' (text empty) or 'system' (no usable reading)
    position: int = 0                            # 1-based place in its shipment (roll-up order)

    @property
    def status(self) -> str:
        """Parse status key: 'none' (No reading), 'flag' (Parsed, flagged) or 'ok' (Parsed)."""
        if self.no_reading:
            return "none"
        return "flag" if self.flags else "ok"

    @property
    def types(self) -> list[str]:
        """Review types of its flags, in the order of review_terms.yaml, each once."""
        have = {f["type"] for f in self.flags}
        return [t for t in FLAG_TYPES if t in have]


@dataclass
class Shipment:
    gid: str
    carrier: str | None
    sap_bol: str | None
    original: Decimal | None
    stored: dict                                 # shipment_result.result
    claim_ids: list[str] = field(default_factory=list)
    orders: list[tuple[str, str]] = field(default_factory=list)   # (PK, Invoice/Bill ID)
    invoices: list[str] = field(default_factory=list)            # carrier invoice numbers
    route: str = ""                              # task 34: "CITY, ST → CITY, ST" from the run's shipment table


class RunData:
    """Everything the page reads from one run, loaded once (the run's tables never change while the page runs)."""

    def __init__(self, con: sqlite3.Connection, run_id: str | None = None):
        ids = [r[0] for r in con.execute("SELECT run_id FROM pipeline_run ORDER BY started_at, run_id")]
        if run_id is None and len(ids) == 1:
            run_id = ids[0]
        if run_id not in ids:
            raise ValueError(f"run {run_id!r} is not in this database (found: {ids})")
        self.run_id = run_id
        self.shipments: dict[str, Shipment] = {}
        self.claims: dict[str, Claim] = {}
        self._load(con)
        self._cache: dict[tuple, dict] = {}

    # ---------------------------------------------------------------- loading
    def _load(self, con: sqlite3.Connection) -> None:
        for r in con.execute("""SELECT sr.shipment_gid, sr.result, s.carrier_id, s.sap_bol, s.origin_city, s.origin_state,
                                       s.destination_city, s.destination_state FROM shipment_result sr
                                LEFT JOIN shipment s ON s.shipment_gid = sr.shipment_gid WHERE sr.run_id = ?
                                ORDER BY sr.rowid""", (self.run_id,)):
            res = json.loads(r["result"])
            place = lambda c, s: ", ".join(x for x in (c, s) if x)  # noqa: E731
            o, d = place(r["origin_city"], r["origin_state"]), place(r["destination_city"], r["destination_state"])
            self.shipments[r["shipment_gid"]] = Shipment(
                gid=r["shipment_gid"], carrier=r["carrier_id"], sap_bol=res.get("sap_bol") or r["sap_bol"],
                original=_dec(res.get("original_amount")), stored=res,
                claim_ids=[e["expl_id"] for e in res.get("explanations") or []],
                route=f"{o or '?'} → {d or '?'}" if (o or d) else "")
        for sh in self.shipments.values():         # task 30: the ledger of the stored result (memory only; a run
            if "ledger" not in sh.stored:          # written before task 30 has none)
                LG.annotate_shipment(sh.stored)
        # task 31 section 6: every recomputation of a stored shipment (rebuild, correction) uses the history and the
        # relation suggestions it was computed with, restored from its stored result
        from freight_lineitems.history_sources import StoredHistory, stored_relation_suggestions
        stored = [sh.stored for sh in self.shipments.values()]
        self.history = StoredHistory(stored)
        self.relation_suggestions = stored_relation_suggestions(stored)
        for r in con.execute("SELECT pk, invoice_bill_id, shipment_gid FROM bill_record ORDER BY pk"):
            if r["shipment_gid"] in self.shipments:
                self.shipments[r["shipment_gid"]].orders.append((r["pk"] or "", r["invoice_bill_id"] or ""))
        tokens: dict[str, dict[str, dict]] = {}
        for t in con.execute("SELECT dispute_id, token_id, token_type, raw, span_start, span_end, value, features "
                             "FROM number_token ORDER BY dispute_id, span_start"):
            tokens.setdefault(t["dispute_id"], {})[t["token_id"]] = {
                "id": t["token_id"], "type": t["token_type"], "raw": t["raw"], "span": (t["span_start"], t["span_end"]),
                "value": t["value"], "has_dollar": bool(json.loads(t["features"] or "{}").get("has_dollar", False))}
        rows_of: dict[str, list[dict]] = {}
        for r in con.execute("""SELECT ds.dispute_id, sr.row_number FROM dispute_source_row ds
                                JOIN source_row sr ON sr.source_row_id = ds.source_row_id ORDER BY sr.row_number"""):
            rows_of.setdefault(r["dispute_id"], []).append({"record_id": r["dispute_id"], "row_number": r["row_number"],
                                                            "pk": None})
        q = """SELECT d.dispute_id, d.shipment_gid, d.row_number, d.event_time, d.description_redacted, d.n_rows,
                      d.n_orders, d.pk, ci.carrier_invoice_no, pr.status, pa.raw_submission, a.recommendation,
                      s.shipment_amount, s.sap_bol
               FROM parse_run pr JOIN dispute d ON d.dispute_id = pr.dispute_id
               LEFT JOIN parse_attempt pa ON pa.attempt_id = pr.final_attempt_id
               LEFT JOIN dispute_assessment a ON a.dispute_id = d.dispute_id AND a.run_id = pr.run_id
               LEFT JOIN carrier_invoice ci ON ci.carrier_invoice_id = d.carrier_invoice_id
               LEFT JOIN shipment s ON s.shipment_gid = d.shipment_gid
               WHERE pr.run_id = ? ORDER BY d.row_number, d.dispute_id"""
        for r in con.execute(q, (self.run_id,)):
            did = r["dispute_id"]
            toks = tokens.get(did, {})
            reading = json.loads(r["raw_submission"]) if r["raw_submission"] else None
            self.claims[did] = Claim(
                did=did, gid=r["shipment_gid"], row_number=r["row_number"], event_time=r["event_time"],
                text=r["description_redacted"] or "", carrier_invoice_no=r["carrier_invoice_no"], pk=r["pk"],
                tokens=toks, reading=reading, rollup_input=_rollup_input(r, toks, reading, rows_of.get(did)))
            sh = self.shipments.get(r["shipment_gid"])
            if sh is not None and r["carrier_invoice_no"] and r["carrier_invoice_no"] not in sh.invoices:
                sh.invoices.append(r["carrier_invoice_no"])
        for sh in self.shipments.values():
            for k, did in enumerate(sh.claim_ids):
                if did in self.claims:
                    self.claims[did].position = k + 1
        self._load_flags(con)

    def _load_flags(self, con: sqlite3.Connection) -> None:
        """Typed flags (task 28 review_type) per claim: its own, and every shipment flag shown on it (task 30:
        `ledger.flag_claims`, a flag about two claims on the later claim; else the claims its targets name)."""
        have = {r[1] for r in con.execute('PRAGMA table_info("flag")')}
        if not {"review_type", "reason", "targets"} <= have:     # a run written before task 28: no typed flags
            q = "SELECT dispute_id, code, NULL AS review_type, NULL AS reason, NULL AS targets FROM flag WHERE 0"
        else:
            q = """SELECT dispute_id, code, review_type, reason, targets FROM flag
                   WHERE run_id = ? AND review_type IS NOT NULL ORDER BY rowid"""
        for f in con.execute(q, () if "WHERE 0" in q else (self.run_id,)):
            c = self.claims.get(f["dispute_id"])
            if c is None:
                continue
            c.flags.append({"type": f["review_type"], "code": f["code"], "reason": f["reason"], "level": "claim",
                            "targets": self._resolve(c, json.loads(f["targets"] or "[]")), "entries": [], "other": None})
        for sh in self.shipments.values():
            others = sh.stored.get("other_readings") or []
            entry_key = {e["entry_id"]: (e["action"], e["line_id"]) for e in sh.stored["ledger"][1:]}
            for f in sh.stored.get("flags") or []:
                if not f.get("review_type"):
                    continue
                events = {e.get("event") for e in f.get("evidence") or [] if isinstance(e, dict)}
                alt = next((o for o in others if o.get("flag") == f["code"] and o.get("event") in events), None)
                # task 30: a flag about two claims is shown on the later claim (review_claim), the others on the
                # claims their targets name; on each claim only the targets of that claim mark its rows
                for did in LG.flag_claims(sh.stored, f):
                    if did not in self.claims:
                        continue
                    c = self.claims[did]
                    ts = [t for t in f.get("targets") or [] if (t.get("explanation") or LG.claim_of(t.get("line_id"))) == did]
                    c.flags.append({"type": f["review_type"], "code": f["code"], "reason": f.get("reason"),
                                    "level": "shipment", "targets": self._resolve(c, ts),
                                    "entries": [entry_key[x] for x in f.get("ledger_entry") or [] if x in entry_key],
                                    "other": ({"new_total": alt.get("new_total"), "change": alt.get("change")}
                                              if alt else None)})
        for c in self.claims.values():
            empty = not c.text.strip()
            usable = c.rollup_input["facts"]["parse_status"] == "PASSED_CHECKS" and bool(c.reading)
            if any(f["type"] == "NO_READING" for f in c.flags) or not usable:
                c.no_reading = "empty" if empty else "system"

    @staticmethod
    def _resolve(c: Claim, targets: list[dict]) -> list[dict]:
        """Targets reduced to (number id or None for the whole claim, decision point)."""
        items = (c.reading or {}).get("line_items") or []
        out = []
        for t in targets:
            nid = t.get("number_id")
            if not nid and t.get("line_item") is not None and 0 <= t["line_item"] < len(items):
                nid = items[t["line_item"]].get("amount_ref")
            if not nid and t.get("line_id"):
                nid = t["line_id"].rsplit(":", 1)[-1]
            out.append({"number_id": nid or None, "point": t.get("point") or "claim", "scope": t.get("scope")})
        return out

    # ---------------------------------------------------------------- reading rows
    def judged(self, c: Claim) -> list[dict]:
        """The parser's judgments of one claim, in text order, with the token each points to."""
        if not c.reading:
            return []
        out = []
        for j in judgments(c.reading):
            t = c.tokens.get(j["id"])
            if t is None:
                continue
            out.append({"j": j, "t": t})
        out.sort(key=lambda x: (x["t"]["span"][0], x["t"]["id"]))
        return out

    @staticmethod
    def token_value(t: dict) -> Decimal:
        if t["type"] == "UNRECOGNIZED":
            return region_value(t["raw"])
        return Decimal(str(t["value"]))

    # ---------------------------------------------------------------- totals
    def shipment_view(self, gid: str, corrections: dict[str, dict] | None = None,
                      original: Decimal | None = None) -> dict:
        """Totals, ledger and every claim's rows of one shipment, under the saved corrections of its claims.

        `corrections` maps claim id -> correction (see `validate_correction`); claims without one use the parser's
        reading. Reading corrections (rows, added lines) re-run the roll-up on corrected copies of the inputs
        (`pipeline.shipments_of`); what the roll-up cannot express (a void removed or added, an amount the reviewer
        processes or keeps as context against the roll-up) is passed to `ledger.build` as its adjustment. Returns
        {"result", "ledger" (ledger.build output), "original", "change", "new_total", "rows": {claim id: rows},
        "claim_total": {claim id: net effect of its entries}, "processed": {claim id: sum of its PROCESS entries},
        "voided": {claim id: sum of its VOID entries}, "recomputed": bool}. Without any correction the stored
        result's ledger is used, so every total equals the stored one.

        Task 40: `original` is a reviewer's override of the shipment's original amount (None: the stored one). It
        replaces the opening balance, so every balance and the new total follow it; `parser_original` keeps the
        stored amount. The roll-up itself still runs on the stored amount (the override is applied after it)."""
        sh = self.shipments[gid]
        corr = {d: c for d, c in (corrections or {}).items() if d in sh.claim_ids and c}
        key = (gid, json.dumps(corr, sort_keys=True), None if original is None else str(original))
        if key in self._cache:
            return self._cache[key]
        reading_corr = {d: c for d, c in corr.items() if c.get("rows") or c.get("added")}
        if reading_corr:
            from freight_lineitems import pipeline
            inputs = [apply_correction(self.claims[d].rollup_input, reading_corr.get(d)) for d in sh.claim_ids]
            result = pipeline.shipments_of(inputs, prior_history=self.history,
                                           relation_suggestions=self.relation_suggestions)[0]
        else:
            result = sh.stored
        if original is not None:                   # task 40: a copy; the stored result is never changed
            result = {**result, "original_amount": str(original)}
        lines = {ln["line_id"]: ln for ln in result.get("lines") or []}
        stored_lines = {ln["line_id"]: ln for ln in sh.stored.get("lines") or []}
        rows: dict[str, list[dict]] = {}
        force_in: dict[str, dict] = {}
        force_out: set[str] = set()
        for did in sh.claim_ids:
            rows[did] = self._rows(self.claims[did], lines, stored_lines, corr.get(did))
            for r in rows[did]:
                lid = f"{did}:{r['id']}"
                if r["forced"] == "in":
                    amt = r["value"] if r["reason"] == "added" else -r["value"]
                    force_in[lid] = {"line_id": lid, "explanation": did, "number_id": r["id"], "amount": str(amt),
                                     "codes": [r["charge"]] if r["charge"] else [], "added_by_code": False}
                elif r["forced"] == "out":
                    force_out.add(lid)
        adjust = {"void_remove": [x for c in corr.values() for x in (c.get("voids") or {}).get("remove") or []],
                  "void_add": [(d, x) for d, c in corr.items() for x in (c.get("voids") or {}).get("add") or []],
                  "force_in": force_in, "force_out": force_out}
        built = LG.build(result, adjust) if corr else LG.build(result)
        entries = built["ledger"][1:]
        claim_total, processed, voided = {}, {}, {}
        for did in sh.claim_ids:
            mine = [e for e in entries if e["claim"] == did]
            processed[did] = sum((Decimal(e["amount"]) for e in mine if e["action"] == PROCESS), Decimal("0"))
            voided[did] = sum((Decimal(e["amount"]) for e in mine if e["action"] == VOID), Decimal("0"))
            claim_total[did] = processed[did] + voided[did]
            posted = {e["line_id"]: Decimal(e["amount"]) for e in mine if e["action"] == PROCESS}
            for r in rows[did]:
                r["into_total"] = posted.get(f"{did}:{r['id']}", Decimal("0"))
        if corr:
            change, new_total = built["change"], built["new_total"]
        else:
            change, new_total = _dec(result.get("default_change")), _dec(result.get("new_total"))
            if original is not None:
                new_total = original + (change or Decimal("0"))
        view = {"result": result, "ledger": built, "original": sh.original if original is None else original,
                "parser_original": sh.original, "change": change, "new_total": new_total,
                "rows": rows, "claim_total": claim_total, "processed": processed, "voided": voided,
                "recomputed": bool(corr)}
        self._cache[key] = view
        return view

    def _rows(self, c: Claim, lines: dict, stored_lines: dict, corr: dict | None) -> list[dict]:
        corr = corr or {}
        edits = corr.get("rows") or {}
        out = []
        sid = (c.reading or {}).get("stated_amount_due_id")
        sid = sid if sid in c.tokens else None
        for x in self.judged(c):
            j, t = x["j"], x["t"]
            nid = j["id"]
            parser = _row_fields(j, self.token_value(t), stored_lines.get(f"{c.did}:{nid}"))
            ed = edits.get(nid) or {}
            cur = dict(parser)
            for k in CORRECTION_FIELDS:
                if k in ed:
                    cur[k] = Decimal(str(ed[k])) if k == "value" else ed[k]
            line = lines.get(f"{c.did}:{nid}")
            computed = _row_fields(_corrected_judgment(j, ed), cur["value"], line)
            out.append(self._finish_row(nid, t["raw"], t["span"], parser, cur, computed, ed, False, nid == sid))
        for k, a in enumerate(corr.get("added") or []):
            nid = f"R{k + 1}"
            line = lines.get(f"{c.did}:{nid}")
            cur = {"value": Decimal(str(a["value"])), "kind": a["kind"], "charge": a.get("charge") or "",
                   "reason": a["reason"]}
            j = _corrected_judgment({"id": nid, "kind": a["kind"], "status": "NONE", "is_credit": False,
                                     "charge_codes": []}, a)
            computed = _row_fields(j, cur["value"], line)
            out.append(self._finish_row(nid, "", None, None, cur, computed, a, True, False))
        return out

    @staticmethod
    def _finish_row(nid, raw, span, parser, cur, computed, ed, added, stated_due) -> dict:
        """One row. `forced`: "in" when the reviewer processes an amount the roll-up did not, "out" when the reviewer
        keeps as context an amount the roll-up processed (applied by ledger.build), else None."""
        reason = ed.get("reason") or computed["reason"]
        forced = None
        if "reason" in ed:
            mine, roll = handling_of(reason) == PROCESSED, handling_of(computed["reason"]) == PROCESSED
            forced = "in" if mine and not roll else "out" if roll and not mine else None
        cur["reason"] = reason
        changed = {k: (added or (parser is not None and cur[k] != parser[k])) for k in CORRECTION_FIELDS}
        what, mark = LG.stated_due_display(cur["kind"], handling_of(reason), stated_due)
        return {"id": nid, "as_written": raw, "span": span, "added": added, "value": cur["value"], "kind": cur["kind"],
                "what": what, "stated_due_mark": mark, "charge": cur["charge"], "reason": reason,
                "handling": handling_of(reason), "into_total": Decimal("0"), "forced": forced,
                "line_status": computed["line_status"], "changed": changed, "parser": parser}

    def void_options(self, gid: str, did: str, corrections: dict[str, dict] | None = None) -> dict:
        """What claim `did` may change in its processing block, given the saved corrections of the shipment and
        this claim's own reading edits (its voids left out): `removable` (line ids the roll-up voids in this claim)
        and `addable` (line ids of earlier claims whose PROCESS is still active)."""
        sh = self.shipments[gid]
        corr = dict(corrections or {})
        mine = corr.get(did) or {}
        own = {k: v for k, v in mine.items() if k != "voids"}
        pos = {d: k for k, d in enumerate(sh.claim_ids)}
        base = self.shipment_view(gid, corr | {did: own})["ledger"]["ledger"][1:]
        removable = [e["line_id"] for e in base if e["action"] == VOID and e["claim"] == did and not e["by_reviewer"]]
        rem = [x for x in (mine.get("voids") or {}).get("remove") or [] if x in removable]
        rows = self.shipment_view(gid, corr | {did: own | ({"voids": {"remove": rem}} if rem else {})})["ledger"]["ledger"][1:]
        voided = {e["voids_entry"] for e in rows if e["action"] == VOID}
        addable = [e["line_id"] for e in rows if e["action"] == PROCESS and pos.get(e["claim"], 1e9) < pos[did]
                   and e["entry_id"] not in voided]
        return {"removable": removable, "addable": addable}

    def queue_amount(self, did: str) -> Decimal:
        """Amount this claim puts into its shipment's total under the parser's reading (stored lines)."""
        c = self.claims[did]
        return sum((Decimal(str(ln["amount"])) for ln in self.shipments[c.gid].stored.get("lines") or []
                    if ln["explanation"] == did and ln["status"] == COUNTED), Decimal("0"))

    def rollup_inputs_match(self) -> dict:
        """Recompute every shipment from the rebuilt inputs (no correction) and compare with the stored results:
        totals, lines (id, amount, status, replaced_by) and flag codes. Returns counts and the differing keys."""
        from freight_lineitems import pipeline
        diff = []
        for gid, sh in self.shipments.items():
            res = pipeline.shipments_of([self.claims[d].rollup_input for d in sh.claim_ids], prior_history=self.history,
                                        relation_suggestions=self.relation_suggestions)[0]
            t = sh.stored
            same = all(str(res.get(k)) == str(t.get(k)) for k in ("new_total", "default_change", "original_amount",
                                                                   "other_readings", "complete"))
            same &= [(ln["line_id"], str(ln["amount"]), ln["status"], ln["replaced_by"]) for ln in res["lines"]] == \
                    [(ln["line_id"], str(ln["amount"]), ln["status"], ln["replaced_by"]) for ln in t["lines"]]
            same &= sorted(f["code"] for f in res["flags"]) == sorted(f["code"] for f in t["flags"])
            if not same:
                diff.append(gid)
        return {"compared": len(self.shipments), "different": len(diff), "keys": diff}


def _rollup_input(r: sqlite3.Row, toks: dict[str, dict], reading: dict | None, rows: list[dict] | None) -> dict:
    """The pipeline result shape (`rollup.explanation_from_result`) rebuilt from the stored tables."""
    nums = [{"id": t["id"], "value": t["value"], "span": list(t["span"]), "has_dollar": t["has_dollar"]}
            for t in toks.values() if t["type"] == "NUMBER"]
    unrec = [{"id": t["id"], "raw": t["raw"], "span": list(t["span"])} for t in toks.values() if t["type"] == "UNRECOGNIZED"]
    sid = (reading or {}).get("stated_amount_due_id")
    vals = {n["id"]: n["value"] for n in nums} | {u["id"]: str(region_value(u["raw"])) for u in unrec}
    et = r["event_time"]
    return {"record_id": r["dispute_id"],
            "facts": {"source": {"event_date": et.replace(" ", "T") if et else None, "row_number": r["row_number"],
                                 "shipment_key": r["shipment_gid"], "shipment_amount": r["shipment_amount"],
                                 "raw": {"SAP BOL": r["sap_bol"]}, "pk": r["pk"]},
                      "source_rows": rows or None, "number_table": {"numbers": nums, "unrecognized": unrec},
                      "text_redacted": r["description_redacted"] or "", "parse_status": r["status"],
                      "reading": reading,
                      "stated_amount_due": {"value": vals.get(sid)} if sid else None,
                      "n_rows": r["n_rows"], "n_orders": r["n_orders"]},
            "judgment": {"recommendation": r["recommendation"]}}


def _row_fields(j: dict, value: Decimal, line: dict | None) -> dict:
    """A judgment and its roll-up line as the six cells: value, kind, charge, reason (handling follows the reason)."""
    _, reason = number_handling(j, line)      # task 30: the one mapping lives in ledger.py
    into = Decimal(str(line["amount"])) if line is not None and line["status"] == COUNTED else Decimal("0")
    codes = j.get("charge_codes") or []
    return {"value": value, "kind": j.get("kind"), "charge": ", ".join(codes), "reason": reason,
            "into_total": into, "line_status": line["status"] if line else None}


def _corrected_judgment(j: dict, ed: dict) -> dict:
    """A copy of judgment `j` with the reviewer's kind, charge and reason applied (what the roll-up will read)."""
    j = copy.deepcopy(j)
    if "kind" in ed:
        j["kind"] = ed["kind"]
    if "charge" in ed:
        j["charge_codes"] = [ed["charge"]] if ed["charge"] else []
        if ed["charge"] == "OTHER" and not j.get("other_phrase"):
            j["other_phrase"] = "OTHER"
    if "reason" in ed:
        r = ed["reason"]
        if r in ("added", "credit"):
            j["status"] = j.get("status") if status_counted(j.get("status")) else "CLAIMED"
            j["is_credit"] = r == "credit"
        elif r == "history":
            j["status"] = j.get("status") if is_history(j.get("status")) else "BILLED"
            j["is_credit"] = False
        else:                                  # not_asked, covered, restated, removed: not posted from this claim
            j["status"] = "NONE"
            j["is_credit"] = False
    return j


def apply_correction(rollup_input: dict, corr: dict | None) -> dict:
    """A copy of one claim's roll-up input with a validated correction applied. The input itself is not changed."""
    res = copy.deepcopy(rollup_input)
    if not corr:
        return res
    f = res["facts"]
    reading = f.get("reading")
    if reading is None:
        reading = f["reading"] = {"response_type": "FIRST", "reason": None, "numbers": [], "line_items": [],
                                  "relations": [], "unrecognized_reads": []}
        f["parse_status"] = "PASSED_CHECKS"
    nt = f["number_table"]
    by_id = {j["id"]: j for j in reading.get("numbers", [])}
    by_id |= {u["region_id"]: u["as_number"] for u in reading.get("unrecognized_reads", [])}
    for nid, ed in (corr.get("rows") or {}).items():
        j = by_id[nid]
        j.update(_corrected_judgment(j, ed))
        if "value" in ed:
            num = next((n for n in nt["numbers"] if n["id"] == nid), None)
            if num is not None:
                num["value"] = str(ed["value"])
            else:                              # an unrecognized region: its value now comes from the number table
                u = next(u for u in nt["unrecognized"] if u["id"] == nid)
                nt["unrecognized"].remove(u)
                nt["numbers"].append({"id": nid, "value": str(ed["value"]), "span": u.get("span", [0, 0]),
                                      "has_dollar": False})
    for k, a in enumerate(corr.get("added") or []):
        nid = f"R{k + 1}"
        nt["numbers"].append({"id": nid, "value": str(a["value"]), "span": [0, 0], "has_dollar": False})
        reading.setdefault("numbers", []).append(_corrected_judgment(
            {"id": nid, "kind": a["kind"], "status": "NONE", "is_credit": False, "charge_codes": [],
             "other_phrase": None, "evidence_phrase": "", "exclusion_phrase": None}, a))
    return res


# Task 38 (audit U-01): a value a reviewer types is written plainly (1234.5) or with a comma every three digits
# (1,234.50), with at most two decimals and below MAX_VALUE. No exponent (1e30), no decimal comma (12,50 is refused,
# not read as 1250), no sign other than a leading minus (refused below with the credit hint).
VALUE_RE = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?")
MAX_VALUE = Decimal("1000000000")              # values must be below 1,000,000,000 (one billion)


def _parse_value(x) -> Decimal:
    if isinstance(x, bool) or not isinstance(x, (str, int, float, Decimal)):
        raise ValueError(f"not a number: {x!r}")
    s = str(x).strip()
    if s.startswith("-") and VALUE_RE.fullmatch(s[1:].strip()):
        raise ValueError("a value must be a number of 0 or more (use the reason "
                         f"'{REASONS['credit']['label']}' for a credit)")
    if not VALUE_RE.fullmatch(s):
        raise ValueError(f"not a valid amount: {s[:40]!r}. Write it like 1234.50 or 1,234.50: digits, a comma only "
                         "between groups of three digits, at most two decimals after a point")
    v = Decimal(s.replace(",", ""))
    if v >= MAX_VALUE:
        raise ValueError(f"a value must be below {MAX_VALUE:,}")
    return v


def validate_correction(data: RunData, did: str, corr, others: dict[str, dict] | None = None) -> tuple[dict, list[str]]:
    """Check a reviewer's correction of claim `did` and reduce it to the fields that differ from the parser.

    `corr`: {"rows": {number id: {"value": text, "kind": KIND, "charge": taxonomy code or "", "reason": reason key}},
    "added": [{"value", "kind", "charge", "reason"}], "voids": {"remove": [line id], "add": [line id]}}. Kinds are
    the reading kinds of review_terms.yaml `kinds`, charges the codes of config/taxonomy.yaml, reasons the keys of
    `reasons`. A processed reason (added, credit) needs a money kind. Voids (task 30): `remove` names VOIDs the
    roll-up made in this claim's processing block (the earlier amount counts again); `add` names PROCESS entries of
    earlier claims that are still active (this claim voids them). `others`: the saved corrections of the other claims
    (they decide which entries exist). Returns (normalised correction, list of readable problems); the correction is
    only usable when the list is empty. An empty normalised correction means "no change"."""
    errors: list[str] = []
    if not isinstance(corr, dict):
        return {}, ["the changes must be an object"]
    c = data.claims[did]
    judged = {x["j"]["id"]: x for x in data.judged(c)}
    stored_lines = {ln["line_id"]: ln for ln in data.shipments[c.gid].stored.get("lines") or []}
    out_rows: dict[str, dict] = {}

    def check(ed: dict, where: str, parser: dict | None) -> dict:
        clean = {}
        for k in ed:
            if k not in CORRECTION_FIELDS:
                errors.append(f"{where}: unknown field {k!r}")
        if "value" in ed:
            try:
                clean["value"] = str(_parse_value(ed["value"]))
            except ValueError as err:
                errors.append(f"{where}: {err}")
        if "kind" in ed:
            if ed["kind"] in READING_KINDS:
                clean["kind"] = ed["kind"]
            else:
                errors.append(f"{where}: unknown What it is {ed['kind']!r}")
        if "charge" in ed:
            if ed["charge"] in ("", None) or ed["charge"] in CHARGE_CODES:
                clean["charge"] = ed["charge"] or ""
            else:
                errors.append(f"{where}: {ed['charge']!r} is not a code of the charge-code table")
        if "reason" in ed:
            if ed["reason"] in REASONS:
                clean["reason"] = ed["reason"]
            else:
                errors.append(f"{where}: unknown reason {ed['reason']!r}")
        if parser is not None:                 # keep only what differs from the parser
            for k in list(clean):
                pv = parser[k]
                if (k == "value" and Decimal(clean[k]) == pv) or (k != "value" and clean[k] == pv):
                    del clean[k]
        kind = clean.get("kind", parser["kind"] if parser else None)
        reason = clean.get("reason", parser["reason"] if parser else None)
        if reason in ("added", "credit") and kind not in MONEY_KINDS:
            label = KINDS.get(kind, {}).get("label", kind)
            errors.append(f"{where}: a {label} cannot be processed into the total. Set Handling to Context, "
                          "or change What it is.")
        return clean

    rows = corr.get("rows") or {}
    if not isinstance(rows, dict):
        errors.append("rows must be an object")
        rows = {}
    for nid, ed in rows.items():
        if nid not in judged or not isinstance(ed, dict):
            errors.append(f"number {nid!r} is not in the reading of this claim")
            continue
        x = judged[nid]
        parser = _row_fields(x["j"], data.token_value(x["t"]), stored_lines.get(f"{did}:{nid}"))
        clean = check(ed, f"number {x['t']['raw']!r}", parser)
        if clean:
            out_rows[nid] = clean
    added = corr.get("added") or []
    if not isinstance(added, list) or len(added) > MAX_ADDED_LINES:
        errors.append(f"added must be a list of at most {MAX_ADDED_LINES} lines")
        added = []
    out_added = []
    for k, a in enumerate(added):
        if not isinstance(a, dict):
            errors.append(f"added line {k + 1}: must be an object")
            continue
        a = {"kind": "CHARGE_AMOUNT", "charge": "", "reason": "added"} | a
        if a.get("value") in (None, ""):
            errors.append(f"added line {k + 1}: give a value")
            continue
        out_added.append(check(a, f"added line {k + 1}", None))
    out = {}
    if out_rows:
        out["rows"] = out_rows
    if out_added:
        out["added"] = out_added
    voids = corr.get("voids") or {}
    if not isinstance(voids, dict) or set(voids) - {"remove", "add"}:
        errors.append("voids must be an object with the lists remove and add")
        voids = {}
    rem, add = voids.get("remove") or [], voids.get("add") or []
    if rem or add:
        if not (isinstance(rem, list) and isinstance(add, list)) or len(rem) + len(add) > MAX_VOIDS:
            errors.append(f"voids: remove and add must be lists (at most {MAX_VOIDS} items)")
        elif not errors:
            opt = data.void_options(c.gid, did, {k: v for k, v in (others or {}).items() if k != did}
                                    | {did: out | {"voids": {"remove": list(rem)}}})
            for lid in rem:
                if lid not in opt["removable"]:
                    errors.append(f"voids: {lid!r} is not a void of this claim's processing block")
            for lid in add:
                if lid not in opt["addable"]:
                    errors.append(f"voids: {lid!r} is not an active amount of an earlier claim on this shipment")
            if len(set(rem)) != len(rem) or len(set(add)) != len(add):
                errors.append("voids: an entry is listed twice")
            if not errors:
                out["voids"] = {k: v for k, v in (("remove", list(rem)), ("add", list(add))) if v}
    return out, errors
