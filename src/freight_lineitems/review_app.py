"""Task 29: the review page (rebuilt). A local web page over one stored run: Shipments, Claims, Carriers, Orders and
Review, a claim page with the parser's reading and the reviewer's arbitration, a review queue and an append-only log.

Rules kept from the first review page (review_ui.py, U2): it binds to 127.0.0.1 only and answers only requests
addressed to 127.0.0.1 or localhost; it shows only the redacted text (`dispute.description_redacted`), never the raw
text or the raw row columns; the page loads no external resource (Content-Security-Policy `default-src 'none'`, no
font or script from elsewhere); the page computes no total: every total, balance and count comes from this server.

It never says whether a charge should be paid. The run database is opened read-only; the reviewer's work goes to a
separate review file (review_store.py), which can be deleted without touching the run.

Task 40: the shipment ledger of the claim page is edited through POST /api/shipment/<gid>/ledger (`App.ledger`). The
ledger and the reading table share one state, the correction of the claim that owns a line: an amount changed in the
ledger is `rows[<number id>].value` of that correction, a line taken out is `rows[<number id>].reason = "removed"`.
How a ledger edit changes a claim's review status (the same status codes as the buttons; the words are task 40e's:
ACCEPTED reads "No changes needed", CORRECTED reads "Changed"):
 - an edit of a line (amount, Take out, Restore, confirming a suggestion or undoing the confirmation) is a change of
   the claim that owns the line, saved at once: that claim becomes Changed. A claim with No changes needed becomes
   Changed and the log says so. A claim on hold stays on hold and its changes count (task 38, U-03);
 - an edit that leaves the claim's correction empty returns the claim to no decision, as Undo does;
 - changing Original and dismissing a suggestion change no claim's status (shipment-level, logged).

Task 40e, the claim page: a claim is locked until the reviewer chooses Make changes (decide `reopen`: one MAKE_CHANGES
record every time). The page sends `claim` and `unlocked` with every ledger operation: a locked page changes nothing,
a line or suggestion of another claim is refused (it is changed on its own page), and every operation is saved at once
and recorded. No changes needed on a claim with changes asks for confirmation, then undoes each change with a record.
Every POST may carry `reviewer`, the name its records are written under. A caller that sends `draft` and `claim`
without `unlocked` keeps task 40's behaviour (an edit of the open claim's own line goes into the draft).

Task 42: the import entry. Started without --db (`uv run freight-app`), the server works over the import workspace
(imports.py, config/import.yaml): the Shipments page has Import an export, which uploads an OTM export (POST
/api/import/upload, the file's bytes), shows the file check or the confirmation summary, starts the batch on
confirmation (POST /api/import/start) and shows its progress (GET /api/import/status) and summary. Every finished
batch can be opened (POST /api/batches/open); the review page then works on that batch's run database and review file
exactly as with --db. An interrupted batch is resumed with POST /api/import/resume. With --db the server shows that one
run, as before, and has no import entry.

Run:  uv run freight-app [--port 8766]                       (the import workspace)
      uv run python -m freight_lineitems.review_app --db <run.sqlite> [--review-db <file>] [--reviewer R1] [--port 8766]
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from freight_lineitems import review_views as V
from freight_lineitems.review_data import (TERMS, RunData, _parse_value, money, open_run_db, validate_correction)
from freight_lineitems.terms import PROCESSED, handling_of
from freight_lineitems.review_store import ReviewStore, default_path, n_changes_words, reviewer_name

HOST = "127.0.0.1"
PAGE_PATH = Path(__file__).with_name("review_app.html")
MAX_BODY_BYTES = 50_000
IDLE_SECONDS = 20                  # task 40b: how long a connection may stay silent before the server drops it
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; "
       "img-src 'none'; font-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
ACTIONS = ("accept", "correct", "hold", "undo", "reopen")
# task 40: operations of the shipment ledger and the decisions on a suggestion
LEDGER_OPS = ("amount", "exclude", "restore", "original", "original_reset", "suggestion")
SUGGESTION_DECISIONS = ("confirm", "dismiss", "reopen")
ADDED_ID_RE = re.compile(r"R[1-9]\d*")


class App:
    """The run data, the review file and the operations the page calls (also used directly by tests)."""

    def __init__(self, run_db: Path, review_db: Path | None = None, reviewer_id: str = "reviewer-1",
                 run_id: str | None = None):
        con = open_run_db(run_db)
        try:
            self.data = RunData(con, run_id)
        finally:
            con.close()
        self.run_db = Path(run_db)
        self.review_db = Path(review_db) if review_db else default_path(run_db)
        self.store = ReviewStore(self.review_db, self.data, reviewer_id)
        self.lock = threading.Lock()
        from freight_lineitems import pipeline  # noqa: F401  (load the roll-up now, not on the first correction)

    def ctx(self) -> V.Context:
        return V.Context(self.data, self.store)

    def meta(self) -> dict:
        return {"run_id": self.data.run_id, "reviewer_id": self.store.reviewer_id, "terms": TERMS,
                "options": V.options(), "overview": V.overview(self.ctx()), "review": V.review_summary(self.ctx())}

    def claim(self, did: str, batch: bool) -> dict:
        self._known(did)
        return V.claim_view(self.ctx(), did, batch)

    def _known(self, did: str) -> None:
        if did not in self.data.claims:
            raise LookupError("claim not in this run")

    def preview(self, did: str, correction) -> dict:
        """The claim page computed with a draft correction (nothing saved), plus any problems with the draft."""
        self._known(did)
        ctx = self.ctx()
        clean, errors = validate_correction(self.data, did, correction, ctx.corr)
        view = V.claim_view(ctx, did, False, clean)
        return {"view": view, "errors": errors, "correction": clean}

    def open(self, did: str, mode: str, reviewer: str | None = None) -> dict:
        self._known(did)
        with self.lock, self.store.as_reviewer(reviewer):
            self.store.open(did, mode)
        return {"ok": True}

    def decide(self, did: str, body: dict) -> dict:
        """One decision on a claim (task 40e); returns the next claim of the queue in batch mode. `body`: "action"
        (accept = No changes needed, correct = Save changes, hold, undo, reopen = Make changes), "mode", "note",
        "reviewer" (the name the records of this request are written under), and
         - correct: "correction"; "stay": true keeps the page on the claim (`next` is null);
         - accept on a claim that has changes (a saved correction, or a suggestion of this claim confirmed or
           dismissed): "confirm_undo": true is required, else ValueError "This will undo the N changes on this
           claim ..." and nothing is written. With it every such suggestion is reopened (one log record each), the
           correction is dropped, and the ACCEPTED record lists what was undone (`undone`);
         - reopen: any status; writes one MAKE_CHANGES record and changes nothing."""
        self._known(did)
        action, mode = body.get("action"), body.get("mode", "single")
        if action not in ACTIONS:
            raise ValueError(f"action must be one of {', '.join(ACTIONS)}")
        if mode not in ("batch", "single"):
            raise ValueError("mode must be batch or single")
        note = body.get("note")
        with self.lock, self.store.as_reviewer(_reviewer(body)):
            if action == "accept":
                self._accept(did, mode, note, body.get("confirm_undo") is True)
            elif action == "hold":
                self.store.hold(did, mode, note)
            elif action == "undo":
                self.store.undo(did, mode, V.change_sentences(self.ctx(), did))
            elif action == "reopen":
                self.store.reopen(did, mode)
            else:
                ctx = self.ctx()
                clean, errors = validate_correction(self.data, did, body.get("correction") or {}, ctx.corr)
                if errors:
                    raise ValueError(" ".join(errors))
                before = V.change_sentences(ctx, did)
                view = self.data.shipment_view(self.data.claims[did].gid, ctx.corr | {did: clean})
                changes = V.describe_changes(view["rows"][did]) + V.describe_voids(self.data, did, clean, view)
                self.store.correct(did, mode, clean, changes, note, before)
            go = mode == "batch" and action in ("accept", "correct", "hold") and not (
                action == "correct" and body.get("stay") is True)
            nxt = self.store.next_in_queue(did) if go else None
        return {"ok": True, "next": nxt}

    def _accept(self, did: str, mode: str, note, confirmed: bool) -> None:
        """No changes needed. A claim with changes needs the reviewer's confirmation; then each change is undone
        and recorded (see `decide`)."""
        ctx = self.ctx()
        undone = V.claim_changes(ctx, did)
        if not undone:
            return self.store.accept(did, mode, note)
        if self.store.claim_state(did)["status"] == "ACCEPTED":
            raise ValueError("No changes needed is already chosen; undo it first")
        self.store._note(note)                         # an invalid note is refused before anything is written
        if not confirmed:
            raise ValueError(f"This will undo {n_changes_words(len(undone))}: " + "; ".join(undone)
                             + ". Confirm to go on.")
        gid = self.data.claims[did].gid
        for s in V.suggestion_decisions(ctx, did):     # each through the ledger's own path: one log record each
            _LedgerOp(self, gid, mode, None, None)._suggestion(s["key"], "reopen")
        self.store.accept(did, mode, note, undone)

    def ledger(self, gid: str, body: dict) -> dict:
        """One operation of the shipment ledger (task 40; the status rule is in the module docstring). `body`:
        {"op": "amount", "line_id", "value"} (the value is the magnitude, checked like any typed value, task 38 U-01;
        a credit stays a credit), {"op": "exclude" | "restore", "line_id"}, {"op": "original", "value"},
        {"op": "original_reset"}, {"op": "suggestion", "key", "decision": "confirm" | "dismiss" | "reopen"}; with
        "mode" (batch or single) and "reviewer" (the name the record is written under).

        Task 40e, the claim page: with "claim" (the id of the claim whose page sends the operation) the operation is
        checked against that page and always saved at once: "unlocked": true is required (the reviewer chose Make
        changes); a line or a suggestion must belong to that claim; the original amount may be changed. A "draft"
        is ignored then.

        Without "unlocked", "draft" (an unsaved correction) with "claim" keeps the behaviour of task 40: an edit of
        one of that claim's own lines goes into the draft, nothing is written, the changed draft is returned.
        Returns {"ok": True, "saved": bool, "changed": bool} and, when the edit went into the draft, "draft". Raises
        LookupError for an unknown shipment and ValueError for anything invalid (nothing is written then)."""
        if gid not in self.data.shipments:
            raise LookupError("shipment not in this run")
        op, mode = body.get("op"), body.get("mode", "single")
        if not isinstance(op, str) or op not in LEDGER_OPS:
            raise ValueError(f"op must be one of {', '.join(LEDGER_OPS)}")
        if not isinstance(mode, str) or mode not in ("batch", "single"):
            raise ValueError("mode must be batch or single")
        draft, open_did = body.get("draft"), body.get("claim")
        page_did = None
        if open_did is not None and (draft is None or "unlocked" in body):      # task 40e: sent by the claim page
            if not isinstance(open_did, str) or open_did not in self.data.shipments[gid].claim_ids:
                raise ValueError("claim must be a claim of this shipment")
            if body.get("unlocked") is not True:
                raise ValueError("This claim is locked. Choose Make changes first.")
            page_did, draft = open_did, None
        if draft is not None and (not isinstance(draft, dict) or not isinstance(open_did, str)
                                  or open_did not in self.data.shipments[gid].claim_ids):
            raise ValueError("draft must be an object and claim a claim of this shipment")
        with self.lock, self.store.as_reviewer(_reviewer(body)):
            return _LedgerOp(self, gid, mode, draft, open_did if draft is not None else None, page_did).run(op, body)

    def start(self, rate, reviewer: str | None = None) -> dict:
        with self.lock, self.store.as_reviewer(reviewer):
            self.store.start(rate)
        return V.review_summary(self.ctx())

    def raise_rate(self, rate, reviewer: str | None = None) -> dict:
        with self.lock, self.store.as_reviewer(reviewer):
            added = self.store.raise_rate(rate)
        return V.review_summary(self.ctx()) | {"added": added}


class _LedgerOp:
    """One ledger operation: works on copies of the saved corrections of the shipment's claims (or on the draft of
    the open claim), validates every correction it changed with `validate_correction`, and writes everything in one
    transaction (`ReviewStore.ledger_change`). Nothing is written when anything is invalid."""

    def __init__(self, app: App, gid: str, mode: str, draft: dict | None, open_did: str | None,
                 page_did: str | None = None):
        self.data, self.store, self.gid, self.mode = app.data, app.store, gid, mode
        self.page_did = page_did               # task 40e: the claim whose page sent the operation (unlocked)
        self.ctx = app.ctx()
        self.sh = self.data.shipments[gid]
        self.draft, self.open_did = copy.deepcopy(draft), open_did
        self.errors0: list[str] = []
        extra = None
        if open_did is not None:
            clean0, self.errors0 = validate_correction(self.data, open_did, self.draft, self.ctx.corr)
            extra = {open_did: clean0}
        self.saved_view = self.ctx.view(gid)                    # totals before: the saved state
        self.view = self.ctx.view(gid, extra)                   # what the page shows (with the draft)
        self.rows = V.ledger_rows(self.ctx, gid, self.view, open_did)
        self.work = {d: copy.deepcopy(self.ctx.corr.get(d) or {}) for d in self.sh.claim_ids}
        self.state = copy.deepcopy(self.ctx.ship.get(gid) or {})
        self.state = {"original": None, "suggestions": {}, "removed": {}} | self.state
        self.touched: list[str] = []

    # ------------------------------------------------------------ helpers
    def _line(self, line_id) -> dict:
        if not isinstance(line_id, str):
            raise ValueError("line_id must be the id of a line of this shipment's ledger")
        row = next((r for r in self.rows if r["row"] == "LINE" and r["line_id"] == line_id), None)
        if row is None:
            raise ValueError(f"{line_id[:80]!r} is not a line of this shipment's ledger")
        if self.page_did is not None and row["did"] != self.page_did:
            raise ValueError(OTHER_CLAIM)
        return row

    def _corr(self, did: str) -> dict:
        return self.draft if did == self.open_did else self.work[did]

    def _reason_edit(self, row: dict) -> str | None:
        corr = self._corr(row["did"])
        if row["added"]:
            return corr["added"][int(row["nid"][1:]) - 1].get("reason", "added")
        return ((corr.get("rows") or {}).get(row["nid"]) or {}).get("reason")

    def _set(self, row: dict, field: str, value) -> None:
        """Set one field of the line's row in its claim's correction; None drops the edit (the parser's value)."""
        did, nid = row["did"], row["nid"]
        corr = self._corr(did)
        if row["added"]:
            if not ADDED_ID_RE.fullmatch(nid) or int(nid[1:]) > len(corr.get("added") or []):
                raise ValueError(f"{row['line_id']!r} is not a line of this shipment's ledger")
            corr["added"][int(nid[1:]) - 1][field] = "added" if value is None else value
        else:
            rows = corr.setdefault("rows", {})
            ed = rows.setdefault(nid, {})
            if value is None:
                ed.pop(field, None)
            else:
                ed[field] = value
            if not ed:
                del rows[nid]
            if not rows:
                del corr["rows"]
        if did not in self.touched:
            self.touched.append(did)

    def _exclude(self, row: dict) -> None:
        prev = self._reason_edit(row)
        self._set(row, "reason", "removed")
        if row["did"] != self.open_did:
            self.state["removed"][row["line_id"]] = prev

    def _restore(self, row: dict) -> None:
        prev = self.state["removed"].pop(row["line_id"], None) if row["did"] != self.open_did else None
        if prev == "removed":
            prev = None
        if prev is None and not row["added"]:      # no edit before: the parser's reason, when it was processed
            r = next(x for x in self.view["rows"][row["did"]] if x["id"] == row["nid"])
            if handling_of(r["parser"]["reason"]) != PROCESSED:
                prev = "added"
        self._set(row, "reason", prev)

    def _label(self, row: dict) -> str:
        return f"Claim {row['claim_no']} {row['charge']} {row['amount']}"

    def _finish(self, action: str, did: str | None, detail: str, payload: dict, shipment_changed: bool = False) -> dict:
        cleaned = {}
        for d in self.touched:
            others = {k: v for k, v in self.work.items() if k != d and v}
            clean, errors = validate_correction(self.data, d, self._corr(d), others)
            if d == self.open_did:
                errors = [e for e in errors if e not in self.errors0]
            if errors:
                raise ValueError(" ".join(errors))
            cleaned[d] = clean
        if self.open_did in self.touched:              # the unlocked claim: into its draft, nothing written
            return {"ok": True, "saved": False, "changed": True, "draft": self.draft}
        changed = {d: c for d, c in cleaned.items() if c != (self.ctx.corr.get(d) or {})}
        if not changed and not shipment_changed:
            return {"ok": True, "saved": False, "changed": False}
        corr = {d: c for d, c in (self.ctx.corr | changed).items() if c}
        after = self.data.shipment_view(self.gid, corr, self.state["original"])
        tb, ta = self.saved_view["new_total"], after["new_total"]
        said = lambda x: money(x) if x is not None else "not known"  # noqa: E731
        detail += f" New total {said(tb)} to {said(ta)}."
        self.store.ledger_change(self.gid, action, self.mode, detail,
                                 payload | {"total_before": said(tb), "total_after": said(ta)}, did, changed,
                                 self.state)
        return {"ok": True, "saved": True, "changed": True}

    # ------------------------------------------------------------ operations
    def run(self, op: str, body: dict) -> dict:
        if op == "amount":
            value = _parse_value(body.get("value"))
            row = self._line(body.get("line_id"))
            if row["excluded"]:
                raise ValueError("this line is not in the total; restore it before changing its amount")
            if value == _dec(row["raw"]):               # the amount it already has: nothing to change
                return {"ok": True, "saved": False, "changed": False}
            before = money(_dec(row["raw"]))
            self._set(row, "value", str(value))
            return self._finish("LEDGER_AMOUNT_CHANGED", row["did"],
                                f"{self._label(row)}: amount {before} to {money(value)}.",
                                {"line_id": row["line_id"], "field": "amount", "before": before, "after": money(value)})
        if op in ("exclude", "restore"):
            row = self._line(body.get("line_id"))
            sg = TERMS["suggestions"]["not_counted"]
            if op == "exclude":
                if row["excluded"] or not row["in_total"]:
                    raise ValueError("this line is already out of the total")
                self._exclude(row)
                return self._finish("LEDGER_LINE_REMOVED", row["did"], f"{self._label(row)}: taken out of the total.",
                                    {"line_id": row["line_id"], "field": "in the total", "before": "In the total",
                                     "after": sg})
            if not row["excluded"]:
                raise ValueError("this line is in the total; there is nothing to restore")
            self._restore(row)
            return self._finish("LEDGER_LINE_RESTORED", row["did"], f"{self._label(row)}: restored to the total.",
                                {"line_id": row["line_id"], "field": "in the total", "before": sg,
                                 "after": "In the total"})
        if op in ("original", "original_reset"):
            cur, stored = self.saved_view["original"], self.saved_view["parser_original"]
            new = _parse_value(body.get("value")) if op == "original" else stored
            if new == cur:
                return {"ok": True, "saved": False, "changed": False}
            self.state["original"] = None if new == stored else new
            said = lambda x: money(x) if x is not None else "not known"  # noqa: E731
            what = "original amount" if op == "original" else "original amount reset to the stored amount,"
            return self._finish("ORIGINAL_CHANGED" if op == "original" else "ORIGINAL_RESET", None,
                                f"Shipment {self.gid}: {what} {said(cur)} to {said(new)}.",
                                {"field": "original", "before": said(cur), "after": said(new)}, True)
        return self._suggestion(body.get("key"), body.get("decision"))

    def _suggestion(self, key, decision) -> dict:
        if not isinstance(decision, str) or decision not in SUGGESTION_DECISIONS:
            raise ValueError(f"decision must be one of {', '.join(SUGGESTION_DECISIONS)}")
        if not isinstance(key, str):
            raise ValueError("key must be the key of a suggestion of this shipment")
        s = next((x for x in V.suggestion_list(self.ctx, self.gid, self.view) if x["key"] == key), None)
        if s is None:
            raise ValueError(f"{key[:120]!r} is not a suggestion of this shipment")
        if self.page_did is not None and s.get("claim") != self.page_did:
            raise ValueError(OTHER_CLAIM.replace("line", "suggestion"))
        labels = TERMS["suggestions"]["states"]
        lines = {r["line_id"]: r for r in self.rows if r["row"] == "LINE"}
        name = (f"Claim {s.get('claim_no', '?')} suggestion ({s.get('strength_label', '')}, "
                f"{money(_dec(s['amount']))})")
        payload = {"key": key, "field": "suggestion", "before": labels[s["state"]]["label"]}
        did = s.get("claim") if s.get("claim") in self.data.claims else None

        def guard(ids):
            if self.open_did is not None and any(lines[x]["did"] == self.open_did for x in ids):
                raise ValueError("this suggestion names a line of the claim whose reading is unlocked: save or "
                                 "discard your changes first")
        if decision == "confirm":
            if s["state"] == "CONFIRMED":
                raise ValueError("already confirmed; undo it first")
            take = [x for x in s.get("removes") or [] if x in lines and lines[x]["in_total"]]
            if not take:
                raise ValueError("none of the amounts this suggestion names is in the total")
            guard(take)
            for x in take:
                self._exclude(lines[x])
            snap = {k: s.get(k) for k in ("flag", "strength", "strength_label", "review_type", "claim", "claim_no",
                                          "removes", "amount", "reason")}
            self.state["suggestions"][key] = {"state": "CONFIRMED", "took_out": take, "snap": snap}
            return self._finish("SUGGESTION_CONFIRMED", did,
                                f"{name}: confirmed. Taken out of the total: "
                                + "; ".join(self._label(lines[x]) for x in take) + ".",
                                payload | {"after": labels["CONFIRMED"]["label"], "lines": take}, True)
        if decision == "dismiss":
            if s["state"] != "OPEN":
                raise ValueError("this suggestion already has a decision; undo it first")
            snap = {k: s.get(k) for k in ("flag", "strength", "strength_label", "review_type", "claim", "claim_no",
                                          "removes", "amount", "reason")}
            self.state["suggestions"][key] = {"state": "DISMISSED", "took_out": [], "snap": snap}
            return self._finish("SUGGESTION_DISMISSED", did, f"{name}: dismissed. The total is not changed.",
                                payload | {"after": labels["DISMISSED"]["label"]}, True)
        if key not in self.state["suggestions"] or s["state"] == "OPEN":
            raise ValueError("this suggestion has no decision to undo")
        back = [x for x in s["took_out"] if x in lines and lines[x]["excluded"]] if s["state"] == "CONFIRMED" else []
        guard(back)
        for x in back:
            self._restore(lines[x])
        del self.state["suggestions"][key]
        what = ("confirmation undone. Restored to the total: " + "; ".join(self._label(lines[x]) for x in back) + "."
                if s["state"] == "CONFIRMED" else "dismissal undone.")
        return self._finish("SUGGESTION_REOPENED", did, f"{name}: {what}",
                            payload | {"after": labels["OPEN"]["label"], "lines": back}, True)


OTHER_CLAIM = "This line belongs to another claim. Open that claim to change it."


def _reviewer(body: dict) -> str | None:
    """Task 40e: the reviewer name a request carries ("reviewer"), checked; None when it carries none."""
    return reviewer_name(body["reviewer"]) if body.get("reviewer") is not None else None


def _public(b: dict) -> dict:
    """A batch as the page sees it (no folder paths)."""
    return {k: b.get(k) for k in ("batch_id", "file_name", "file_sha256", "imported_at", "finished_at", "n_rows",
                                  "n_claims", "n_shipments", "model", "state", "n_done", "n_total", "error", "summary",
                                  "run_id", "archived")}


NO_BATCH = {"error": "No batch is open. Import an export on the Shipments page.", "no_batch": True}
IMPORT_ROUTES = ("import", "batches")


def _dec(x):
    from decimal import Decimal
    return Decimal(str(x))


def _filters(q: dict) -> dict:
    return {k[2:]: v for k, v in q.items() if k.startswith("f_")}


def table_args(q: dict) -> dict:
    d = q.get("dir")
    off, lim = q.get("offset", "0"), q.get("limit", "")
    return {"scope": q.get("scope") or None, "q": q.get("q", ""), "tab": q.get("tab", "all"),
            "filters": _filters(q), "sort": q.get("sort") or None,
            "direction": int(d) if d in ("1", "-1") else None, "ftype": q.get("type") or None,
            "offset": int(off) if off.isdigit() else 0, "limit": int(lim) if lim.isdigit() and int(lim) > 0 else None}


class ReviewServer(ThreadingHTTPServer):
    """One thread per connection, one request at work at a time.

    Task 40b: a browser opens connections ahead of use and may leave one idle. A server that reads one connection
    at a time waits on that idle connection and answers nobody else until the browser gives it up (tens of seconds:
    every link and button of the page looked dead). So each connection gets its own thread, and an idle connection
    is dropped after IDLE_SECONDS. The work itself is still done one request at a time (`work`, taken after the
    request has been read): the run data and the review file are never used by two requests at once.

    Task 42: with `imports` (an imports.Imports workspace) the open batch can change and `app` is None until a batch
    is opened (open_batch runs inside `work`); a batch's reading runs in its own thread and never touches `app`."""

    daemon_threads = True              # an idle connection never keeps the process from stopping
    request_queue_size = 64

    def __init__(self, app: App | None, port: int = 0, imports=None, reviewer_id: str = "reviewer-1"):
        self.app = app
        self.work = threading.RLock()
        self.imports = imports
        self.reviewer_id = reviewer_id
        self.batch_id: str | None = None
        super().__init__((HOST, port), _Handler)
        if imports is not None and app is None:
            self.open_available_batch(self._remembered())

    def open_available_batch(self, preferred: str | None = None) -> None:
        candidates = [b["batch_id"] for b in reversed(self.imports.batches())
                      if b["state"] == "DONE" and not b["archived"]]
        if preferred in candidates:
            candidates.remove(preferred)
            candidates.insert(0, preferred)
        for batch_id in candidates:
            try:
                self.open_batch(batch_id)
                return
            except (LookupError, ValueError, FileNotFoundError):
                continue

    def _remembered(self) -> str | None:
        p = self.imports.root / "open_batch.json"
        try:
            return json.loads(p.read_text())["batch_id"]
        except (OSError, ValueError, KeyError):
            return None

    def open_batch(self, batch_id: str) -> dict:
        """Open a finished batch on the review page (its run database and its review file)."""
        b = self.imports.status(batch_id)
        if b["archived"]:
            raise ValueError("Restore this batch before opening it.")
        if b["state"] != "DONE":
            raise ValueError(f"batch {batch_id} is not finished ({b['state'].lower()}); it cannot be opened yet")
        self.app = App(self.imports.run_db(batch_id), self.imports.review_db(batch_id), self.reviewer_id)
        self.batch_id = batch_id
        (self.imports.root / "open_batch.json").write_text(json.dumps({"batch_id": batch_id}))
        return {"ok": True, "batch_id": batch_id}

    def archive_batch(self, batch_id: str, archived: bool) -> dict:
        self.imports.set_archived(batch_id, archived)
        if archived and self.batch_id == batch_id:
            self.app = None
            self.batch_id = None
            (self.imports.root / "open_batch.json").unlink(missing_ok=True)
            self.open_available_batch()
        elif not archived and self.app is None:
            self.open_available_batch(batch_id)
        return {"ok": True, "open": self.batch_id}

    def workspace(self) -> dict | None:
        """What the page shows about imports: the batches, the open one, and the scope sentence."""
        if self.imports is None:
            return None
        from freight_lineitems.imports import scope_text
        return {"batches": [_public(b) for b in self.imports.batches()], "open": self.batch_id, "scope": scope_text()}

    def handle_error(self, request, client_address):
        """A browser that leaves a page cancels its open requests; that is not an error of the server (task 34: the
        terminal printed a traceback for each one during a walk through the pages). Anything else is printed."""
        import sys
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    server: ReviewServer
    server_version = "freight-review-app"
    timeout = IDLE_SECONDS             # task 40b: a connection that sends nothing is closed, its thread ends

    def log_message(self, fmt, *args):
        pass

    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

    def _local(self) -> bool:
        port = self.server.server_address[1]
        if self.headers.get("Host") in (f"{HOST}:{port}", f"localhost:{port}"):
            return True
        self._json(HTTPStatus.FORBIDDEN, {"error": "local requests only"})
        return False

    def do_GET(self):  # noqa: N802
        with self.server.work:           # task 40b: the request is read; the work is done one at a time
            self._get()

    def do_POST(self):  # noqa: N802
        try:                             # task 40b: read the body before taking the lock (a slow sender blocks nobody)
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        limit = MAX_BODY_BYTES
        if self.server.imports is not None and urlparse(self.path).path == "/api/import/upload":   # task 42: a file
            from freight_lineitems.imports import CFG
            limit = CFG["file"]["max_bytes"]
        self._raw = self.rfile.read(n) if 0 < n <= limit else b""
        with self.server.work:
            self._post()

    def _get(self):
        if not self._local():
            return
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        app = self.server.app
        parts = [unquote(p) for p in url.path.strip("/").split("/")]
        try:
            if url.path == "/":
                return self._send(HTTPStatus.OK, PAGE_PATH.read_bytes(), "text/html; charset=utf-8")
            if url.path == "/favicon.ico":            # task 34: no icon; answer it so the console shows no 404
                return self._send(HTTPStatus.NO_CONTENT, b"", "image/x-icon")
            ws = self.server.imports
            if parts == ["api", "meta"]:
                if app is None:
                    return self._json(HTTPStatus.OK, {"run_id": None, "no_batch": True, "terms": TERMS,
                                                      "workspace": self.server.workspace()})
                return self._json(HTTPStatus.OK, app.meta() | {"workspace": self.server.workspace()})
            if parts[:2] == ["api", "import"] and ws is not None:          # task 42
                if parts[2:] == ["status"]:
                    return self._json(HTTPStatus.OK, _public(ws.status(q.get("batch", ""))))
            if parts == ["api", "batches"] and ws is not None:
                return self._json(HTTPStatus.OK, self.server.workspace())
            if parts == ["api", "dictionary"]:
                return self._json(HTTPStatus.OK, V.dictionary())
            if app is None and parts[:1] == ["api"]:
                return self._json(HTTPStatus.CONFLICT, NO_BATCH)
            if parts[:2] == ["api", "table"] and len(parts) == 3:
                t = V.table(app.ctx(), parts[2], **table_args(q))
                t.pop("_raw")
                return self._json(HTTPStatus.OK, t)
            if parts[:2] == ["api", "export"] and len(parts) == 3:
                ctx = app.ctx()
                t = V.table(ctx, parts[2], **(table_args(q) | {"offset": 0, "limit": None}))
                body = (V.export_ledger_xlsx(ctx, t["scope"], run_id=app.data.run_id)
                        if parts[2] == "ledger" else V.export_xlsx(t, run_id=app.data.run_id))
                name = f"{parts[2]}.xlsx"
                return self._send(HTTPStatus.OK, body,
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
            if parts[:2] == ["api", "claim"] and len(parts) == 3:
                return self._json(HTTPStatus.OK, app.claim(parts[2], q.get("batch") == "1"))
            if parts[:2] == ["api", "shipment"] and len(parts) == 3:
                if parts[2] not in app.data.shipments:
                    raise LookupError("shipment not in this run")
                return self._json(HTTPStatus.OK, V.shipment_page(app.ctx(), parts[2]))
            if parts[:2] == ["api", "carrier"] and len(parts) == 3:
                return self._json(HTTPStatus.OK, V.carrier_page(app.ctx(), parts[2]))
            if parts == ["api", "dictionary"]:
                return self._json(HTTPStatus.OK, V.dictionary())
            if parts == ["api", "review"]:
                rate = q.get("rate")
                return self._json(HTTPStatus.OK, V.review_summary(app.ctx(), int(rate) if rate and rate.isdigit() else None))
        except LookupError as err:
            return self._json(HTTPStatus.NOT_FOUND, {"error": str(err)})
        except ValueError as err:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
        except Exception as err:  # noqa: BLE001  (task 38, U-10: always an answer, never a dropped connection)
            return self._unexpected(err)
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _malformed(self, err: Exception) -> None:
        """Task 38 (audit U-10): a body of the wrong shape (a list where text is expected, an object where an id is
        expected) makes the checks raise TypeError or AttributeError. That is the request's fault: answer 400."""
        self._json(HTTPStatus.BAD_REQUEST, {"error": f"malformed request: a field has the wrong type ({err})"})

    def _unexpected(self, err: Exception) -> None:
        """Any other error: answer 500 with a message instead of dropping the connection; the traceback is printed."""
        import traceback
        traceback.print_exc()
        self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"internal error: {type(err).__name__}"})

    def _upload(self) -> None:
        """Task 42: POST /api/import/upload. The body is the file's bytes (Content-Type application/octet-stream, which
        another site's plain form cannot send), its name in X-File-Name (URL-encoded). The answer is the file check:
        the batch it is already in, its problems, or the confirmation summary. The bytes are kept unchanged."""
        from freight_lineitems.imports import CFG
        ws = self.server.imports
        try:
            length = int(self.headers.get("Content-Length") or 0)
            limit = CFG["file"]["max_bytes"]
            if length <= 0:
                raise ValueError("The file is empty.")
            if length > limit:
                raise ValueError(f"The file is larger than {limit // 1_000_000} MB.")
            name = unquote(self.headers.get("X-File-Name") or "").replace("/", "_").replace("\\", "_").strip()
            if not name:
                raise ValueError("missing file name (X-File-Name)")
            if len(self._raw) != length:
                raise ValueError("the upload was not received completely; try again")
            return self._json(HTTPStatus.OK, ws.check(ws.stage(self._raw), name[:200]))
        except ValueError as err:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
        except Exception as err:  # noqa: BLE001
            return self._unexpected(err)

    def _post(self):
        if not self._local():
            return
        parts = [unquote(p) for p in urlparse(self.path).path.strip("/").split("/")]
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if parts == ["api", "import", "upload"] and self.server.imports is not None:
            if ctype != "application/octet-stream":
                return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/octet-stream"})
            return self._upload()
        # a JSON content type cannot be sent by another site's plain form
        if ctype != "application/json":
            return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json"})
        app = self.server.app
        ws = self.server.imports
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError("missing or oversized body")
            body = json.loads(self._raw)
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
            who = _reviewer(body)                      # task 40e: checked for every POST; 400 when invalid
            if ws is not None and parts[:2] == ["api", "import"] and len(parts) == 3:      # task 42
                if parts[2] == "start":
                    return self._json(HTTPStatus.OK, _wrap(ws.start(str(body.get("upload_id") or ""))))
                if parts[2] == "resume":
                    return self._json(HTTPStatus.OK, _wrap(ws.resume(str(body.get("batch_id") or ""))))
            if ws is not None and parts == ["api", "batches", "open"]:
                return self._json(HTTPStatus.OK, self.server.open_batch(str(body.get("batch_id") or "")))
            if ws is not None and parts[:2] == ["api", "batches"] and parts[2:] in (["archive"], ["restore"]):
                return self._json(HTTPStatus.OK, self.server.archive_batch(
                    str(body.get("batch_id") or ""), parts[2] == "archive"))
            if app is None:
                return self._json(HTTPStatus.CONFLICT, NO_BATCH)
            if parts[:2] == ["api", "claim"] and len(parts) == 4:
                did, op = parts[2], parts[3]
                if op == "open":
                    return self._json(HTTPStatus.OK, app.open(did, body.get("mode", "single"), who))
                if op == "preview":
                    return self._json(HTTPStatus.OK, app.preview(did, body.get("correction") or {}))
                if op == "decide":
                    return self._json(HTTPStatus.OK, app.decide(did, body))
            if parts[:2] == ["api", "shipment"] and len(parts) == 4 and parts[3] == "ledger":   # task 40
                return self._json(HTTPStatus.OK, app.ledger(parts[2], body))
            if parts == ["api", "review", "start"]:
                return self._json(HTTPStatus.OK, app.start(body.get("rate"), who))
            if parts == ["api", "review", "rate"]:
                return self._json(HTTPStatus.OK, app.raise_rate(body.get("rate"), who))
        except LookupError as err:
            return self._json(HTTPStatus.NOT_FOUND, {"error": str(err)})
        except ValueError as err:                       # includes json.JSONDecodeError
            return self._json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
        except (TypeError, AttributeError, ArithmeticError) as err:   # task 38 (U-10): malformed body
            return self._malformed(err)
        except Exception as err:  # noqa: BLE001  (task 38, U-10: always an answer, never a dropped connection)
            return self._unexpected(err)
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})


def _wrap(x: dict) -> dict:
    return {k: (_public(v) if k in ("batch", "duplicate") and v else v) for k, v in x.items()}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Local review page (binds to 127.0.0.1 only). Without --db: the import "
                                             "workspace, where an OTM export is imported and every batch reviewed.")
    ap.add_argument("--db", type=Path, help="one run database (opened read-only); no import entry")
    ap.add_argument("--workspace", type=Path, help="the import workspace (default: config/import.yaml workspace)")
    ap.add_argument("--review-db", type=Path, help="the review file (default: <db name>.review.sqlite next to --db)")
    ap.add_argument("--run", help="run id, when the database holds more than one")
    ap.add_argument("--reviewer", default="reviewer-1", help="internal reviewer id stored with each action (no names)")
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args(argv)
    if args.db is None:
        from freight_lineitems.imports import WORKSPACE, Imports, WorkspaceBusy, model_description
        try:
            ws = Imports(args.workspace or WORKSPACE, lock=True)
        except WorkspaceBusy as err:
            ap.error(str(err))
        srv = ReviewServer(None, args.port, imports=ws, reviewer_id=args.reviewer)
        m = model_description()
        print(f"Freight adjustment parser: http://{HOST}:{srv.server_address[1]}/\nimport workspace: {ws.root}\n"
              f"model: {m['label']} (API key {m['key']})" + (f"\nnot ready: {m['problem']}" if m["problem"] else "")
              + f"\nopen batch: {srv.batch_id or 'none'}\nCtrl-C to stop", flush=True)
    else:
        try:
            app = App(args.db, args.review_db, args.reviewer, args.run)
        except (ValueError, FileNotFoundError) as err:
            ap.error(str(err))
        srv = ReviewServer(app, args.port)
        print(f"review page: http://{HOST}:{srv.server_address[1]}/   run {app.data.run_id}   reviewer "
              f"{app.store.reviewer_id}\nreview file: {app.review_db}\nCtrl-C to stop", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
