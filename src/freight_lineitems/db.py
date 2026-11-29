"""S2 / P5: SQLite store built from config/schema_v1.yaml, and the two exports.

- Tables are created from the YAML (column names and types), so the schema file stays the single definition.
- `write_run` stores one pipeline run: source rows as read (raw layer), our facts, every attempt (process layer),
  flags and assessments (judgment layer). Nothing is updated in place; a new run adds rows.
- `export_facts` is the downstream export: only disputes whose parse passed the mandatory checks AND carry no
  attention or return flag (recommendation PASSED_CHECKS). Anything a reviewer still has to look at (copies,
  injection suspects, inconsistencies) stays in the review view until a reviewer clears it (decisions 3.9, 5.4;
  audit H2). Task 14 C1: agreement with the Excel Delta column is no longer a condition (Delta is not a fact).
- Delta, Invoice Amount and Invoice Dups Removed are stored as read, as the client's Excel baseline for evaluation
  only (task 14 C2); `parse_run.delta_consistency` and `parse_attempt.delta_check` are no longer written.
- `export_review` is the reviewer's view: every dispute, every attempt, every flag.
The database lives under data/ (git-ignored).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path

import yaml

from freight_lineitems.checks import region_value
from freight_lineitems.claim import is_counted
from freight_lineitems.config import CONFIG_DIR, ROOT, versions
from freight_lineitems.duplicates import content_key
from freight_lineitems.textprep import normalize

SCHEMA_PATH = CONFIG_DIR / "schema_v1.yaml"
DB_PATH = ROOT / "data" / "interim" / "freight.sqlite"
SHARED_TABLES = {"import_batch", "shipment", "carrier_invoice", "bill_record"}
SQL_TYPES = {"TEXT": "TEXT", "INTEGER": "INTEGER", "DECIMAL": "TEXT", "BOOLEAN": "INTEGER", "TIMESTAMP": "TEXT",
             "DATE": "TEXT", "JSON": "TEXT"}


@lru_cache(maxsize=1)
def schema() -> dict:
    return yaml.safe_load(SCHEMA_PATH.read_text())


def ddl() -> list[str]:
    out = []
    for name, t in schema()["tables"].items():
        cols = []
        for c, spec in t["columns"].items():
            typ = spec["type"]
            cols.append(f'"{c}" {SQL_TYPES.get(typ.split("[")[0], "TEXT")}')
        pk = ", ".join(f'"{c}"' for c in t["primary_key"])
        out.append(f'CREATE TABLE IF NOT EXISTS "{name}" ({", ".join(cols)}, PRIMARY KEY ({pk}))')
    return out


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    for s in ddl():
        con.execute(s)
    add_missing_columns(con)
    return con


def add_missing_columns(con) -> list[str]:
    """Bring a database written by an earlier schema up to schema v1 by adding the columns it lacks (task 28: the
    flag table's review_type, reason, targets; task 30: handling, reason, what, parse_state, ledger_complete). Additive only: no column is changed or dropped, and existing rows
    get NULL in the new columns. Returns the columns added, as 'table.column'."""
    added = []
    for name, t in schema()["tables"].items():
        have = {r[1] for r in con.execute(f'PRAGMA table_info("{name}")')}
        if not have:
            continue
        for c, spec in t["columns"].items():
            if c not in have:
                con.execute(f'ALTER TABLE "{name}" ADD COLUMN "{c}" {SQL_TYPES.get(spec["type"].split("[")[0], "TEXT")}')
                added.append(f"{name}.{c}")
    return added


@lru_cache(maxsize=None)
def _cols(table: str) -> list[str]:
    return list(schema()["tables"][table]["columns"])


def _ins(con, table: str, row: dict) -> None:
    cols = _cols(table)
    unknown = set(row) - set(cols)
    if unknown:
        raise KeyError(f"{table}: columns not in schema v1: {sorted(unknown)}")
    vals = [json.dumps(row[c], default=str, ensure_ascii=False) if isinstance(row.get(c), (dict, list)) else row.get(c)
            for c in cols]
    # shared entities repeat within a batch with identical values; every other table must never collide (audit L8)
    verb = "INSERT OR IGNORE" if table in SHARED_TABLES else "INSERT"
    names = ", ".join(f'"{c}"' for c in cols)     # named: a database upgraded by add_missing_columns has them last
    con.execute(f'{verb} INTO "{table}" ({names}) VALUES ({", ".join("?" * len(cols))})', vals)


def _span(text: str, phrase: str | None):
    if not phrase:
        return None
    i = text.find(phrase)
    return [i, i + len(phrase)] if i >= 0 else None


def _git() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return "unknown"


def write_run(con, run_id: str, source_name: str, records: list, results: list[dict], model_settings: dict,
              rules_cfg: dict) -> list[dict]:
    """Store one run. `records` are the InputRecords, `results` the pipeline outputs (same record ids).

    Task 30 section 9: each explanation is written inside its own savepoint. When writing one fails, its partial rows
    are rolled back and a minimal set is written instead (dispute, parse run, its flags plus RUN.MODEL.ERROR with
    stage `database write`, assessment HUMAN_REVIEW, parse state NO_READING), so the record never disappears from the
    database. Returns one {"record_id", "error"} per explanation written this way (empty when all were written)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    content_sha = hashlib.sha256(json.dumps([r.raw for r in records], default=str).encode()).hexdigest()
    batch_id = "batch-" + hashlib.sha256((source_name + content_sha).encode()).hexdigest()[:10]
    _ins(con, "import_batch", {"batch_id": batch_id, "source_file_name": source_name, "source_file_sha256": content_sha,
         "sheet_name": None, "imported_at": now, "row_count": len(records), "loader_version": _git()})
    v = versions()
    _ins(con, "pipeline_run", {"run_id": run_id, "batch_id": batch_id, "started_at": now, "finished_at": now,
         "code_version": _git(), "taxonomy_version": v["taxonomy"], "rules_version": v["rules"],
         "diagnostics_catalog_version": v["rules"], "prompt_version": v["skill_sha"], "model_id": model_settings.get("model"),
         "experiment_arm": "MAIN", "max_repair_rounds": rules_cfg["agent"]["max_repair_rounds"],
         "max_delta_feedback_rounds": None, "model_settings": model_settings})
    res = {r["record_id"]: r for r in results}
    # task 14 / T12-02: one result per explanation; the other rows of the explanation are order copies of it
    rep_of = {s["record_id"]: r["record_id"] for r in results for s in r["facts"].get("source_rows", [])}
    ranks: dict[str, int] = {}
    for r in sorted(records, key=lambda r: r.row_number):
        k = content_key(r)
        ranks[r.record_id] = ranks.get(k, 0) + 1
        ranks[k] = ranks[r.record_id]
    copies = []
    failed: list[dict] = []
    for r in records:
        out = res.get(r.record_id)
        if out is None:
            if r.record_id in rep_of:
                copies.append(r)
            continue
        con.execute("SAVEPOINT rec")
        try:
            f, j, p = out["facts"], out["judgment"], out["process"]
            srid = f"{batch_id}:{r.row_number}"
            rf = hashlib.sha256(json.dumps({k: v for k, v in r.raw.items() if k not in ("Dispute Status", "Invoice Dups Removed")},
                                           sort_keys=True, default=str).encode()).hexdigest()[:16]
            _ins(con, "source_row", {"source_row_id": srid, "batch_id": batch_id, "row_number": r.row_number,
                 "raw_columns": r.raw, "row_fingerprint": rf})
            _ins(con, "shipment", {"shipment_gid": r.shipment_key, "carrier_id": r.carrier, "sap_bol": r.raw.get("SAP BOL"),
                 "origin_city": r.raw.get("Source City"), "origin_state": r.origin_state,
                 "destination_city": r.raw.get("Destination City"), "destination_state": r.destination_state,
                 "origin_country": f["origin_country"], "destination_country": f["destination_country"],
                 "shipment_amount": str(r.shipment_amount), "planned_distance": None, "straight_line_km": None,
                 "first_seen_batch_id": batch_id})
            _ins(con, "carrier_invoice", {"carrier_invoice_id": r.invoice_key, "carrier_id": r.carrier,
                 "carrier_invoice_no": r.carrier_invoice, "shipment_gid": r.shipment_key})
            if r.pk:
                _ins(con, "bill_record", {"pk": r.pk, "invoice_bill_id": r.raw.get("Invoice/Bill ID"), "pk_date": None,
                     "carrier_invoice_id": r.invoice_key, "shipment_gid": r.shipment_key})
            did = r.record_id
            _ins(con, "dispute", {"dispute_id": did, "first_source_row_id": srid, "shipment_gid": r.shipment_key,
                 "carrier_invoice_id": r.invoice_key, "pk": r.pk, "event_time": str(r.event_date),
                 "description_sha256": f["text_sha256"], "description_redacted": f["text_redacted"],
                 "n_redactions": None, "invoice_amount": _str(r.invoice_amount), "delta": _str(r.delta),
                 "invoice_dups_removed": _str(r.invoice_dups_removed), "n_rows": f.get("n_rows", 1),
                 "n_orders": f.get("n_orders", 1 if r.pk else 0),
                 "currency": f["currency"], "currency_basis": f["currency_basis"], "reason_code": r.reason_code,
                 "content_key": content_key(r), "copy_rank": ranks[did], "created_in_batch_id": batch_id,
                 "row_number": r.row_number})
            _ins(con, "dispute_source_row", {"dispute_id": did, "source_row_id": srid, "link_type": "FIRST_SEEN"})
            nt = f["number_table"]
            for n in nt["numbers"]:
                _ins(con, "number_token", {"dispute_id": did, "token_id": n["id"], "token_type": "NUMBER", "raw": n["raw"],
                     "span_start": n["span"][0], "span_end": n["span"][1], "value": n["value"],
                     "features": {k: n[k] for k in ("has_dollar", "space_merged", "leading_dot", "trailing_dot", "decimals",
                                                     "minus_before", "prev_symbol", "unit_hint")}})
            for kind, key in (("DATE", "dates"), ("UNRECOGNIZED", "unrecognized")):
                for n in nt[key]:
                    _ins(con, "number_token", {"dispute_id": did, "token_id": n["id"], "token_type": kind, "raw": n["raw"],
                         "span_start": n["span"][0], "span_end": n["span"][1], "value": None, "features": {}})
            prid = f"{run_id}:{did}"
            attempts = p.get("attempts", [])
            fin = (p.get("final") or {}).get("attempt_no")
            _ins(con, "parse_run", {"parse_run_id": prid, "run_id": run_id, "dispute_id": did, "status": f["parse_status"],
                 "delta_consistency": None, "n_attempts": len(attempts),
                 "first_attempt_id": f"{prid}:1" if attempts else None,
                 "final_attempt_id": f"{prid}:{fin}" if fin else None, "reused_from_parse_run_id": None})
            text = f["text_redacted"]
            calls = p.get("transcript", {}).get("calls", [])
            # task 30: handling / reason / what of the final reading's numbers (finish_batch adds them; None otherwise)
            nh = {x["number_id"]: x for x in f.get("number_handling") or []}
            # task 38 (audit A08): the attempts are the final reading's model's; a group run records that model per claim
            # (process.model_route.reading_model: in the hybrid group Sonnet for a claim sent on), else the run's model
            route = p.get("model_route")
            attempt_model = route.get("reading_model") if route else model_settings.get("model")
            for a in attempts:
                aid = f"{prid}:{a['attempt_no']}"
                sub = a["raw_submission"] or {}
                _ins(con, "parse_attempt", {"attempt_id": aid, "parse_run_id": prid, "attempt_no": a["attempt_no"],
                     "llm_input": p["transcript"]["first_user_message"] if a["attempt_no"] == 1 else None,
                     "feedback_given": None, "raw_submission": sub,
                     "response_type": a.get("response_type"), "claimed_total": a["claim"]["signed_sum"] if a.get("claim") else None,
                     "counted_sum": a["claim"]["signed_sum"] if a.get("claim") else None, "delta_check": None,
                     "failed_checks": [e["code"] for e in a["repair_errors"]], "model_id": attempt_model,
                     "started_at": now, "usage": [c["usage"] for c in calls] if a["attempt_no"] == 1 else [],
                     "reason": sub.get("reason"), "repair_errors": a["repair_errors"]})
                if sub.get("reason"):
                    _ins(con, "model_statement", {"statement_id": f"{aid}:reason", "attempt_id": aid,
                         "type": "INSIST_REASON" if sub.get("response_type") == "INSISTED" else "REVISION_REASON",
                         "target_ref": None, "text": sub.get("reason")})
                judged = list(sub.get("numbers") or []) + [dict(x.get("as_number") or {}, digits_read=x.get("digits_read"))
                                                         for x in sub.get("unrecognized_reads") or [] if isinstance(x, dict)]
                seen_ids: set = set()
                for jn in (x for x in judged if isinstance(x, dict)):
                    if jn.get("id") is not None and jn.get("id") in seen_ids:   # a submission that lists one number twice (the checks reject it as a
                        continue                   # repair error; raw_submission keeps every entry): store the first once
                    seen_ids.add(jn.get("id"))
                    _ins(con, "number_reading", {"attempt_id": aid, "token_id": jn.get("id"), "digits_read": jn.get("digits_read"),
                         "kind": jn.get("kind"), "status": jn.get("status"), "counted_in_claim": is_counted(jn.get("kind"), jn.get("status")),
                         "evidence_span": _span(text, jn.get("evidence_phrase")), "exclusion_reason_span": _span(text, jn.get("exclusion_phrase")),
                         "is_credit": jn.get("is_credit"), "evidence_phrase": jn.get("evidence_phrase"),
                         "exclusion_phrase": jn.get("exclusion_phrase"),
                         **({k: (nh.get(jn.get("id")) or {}).get(k) for k in ("handling", "reason", "what")}
                            if a["attempt_no"] == fin else {})})
                byid = {x.get("id"): x for x in judged if isinstance(x, dict)}
                vals = {n["id"]: n["value"] for n in nt["numbers"]} | {     # region reads too (audit L10)
                    u["id"]: str(region_value(u["raw"])) for u in nt["unrecognized"]}
                for k, li in enumerate(x for x in (sub.get("line_items") or []) if isinstance(x, dict)):
                    jn = byid.get(li.get("amount_ref")) if li.get("amount_ref") else None
                    codes = (jn.get("charge_codes") if jn else li.get("charge_codes")) or [None]
                    for ci, code in enumerate(codes):
                        _ins(con, "line_item", {"line_item_id": f"{aid}:{k}" + (f".{ci}" if len(codes) > 1 else ""),
                             "attempt_id": aid, "amount_token_id": li.get("amount_ref"), "amount": vals.get(li.get("amount_ref")),
                             "combined_group": f"{aid}:{k}" if len(codes) > 1 else None, "charge_code": code,
                             "raw_charge_label": li.get("raw_charge_label"), "code_evidence_span": _span(text, li.get("raw_charge_label")),
                             "mapping_status": "OTHER" if code == "OTHER" else "PENDING_MEANING" if (code or "").startswith("PENDING")
                             else "NOT_CHECKED", "carrier_stated_reason_span": _span(text, li.get("carrier_stated_reason")),
                             "carrier_stated_basis_type": li.get("carrier_stated_basis_type"),
                             "carrier_stated_basis_span": _span(text, li.get("carrier_stated_basis")),
                             "is_credit": bool(jn and jn.get("is_credit"))})
                for k, rel in enumerate(x for x in (sub.get("relations") or []) if isinstance(x, dict)):
                    _ins(con, "arithmetic_relation", {"relation_id": f"{aid}:r{k}", "attempt_id": aid,
                         "relation_type": rel.get("relation_type"), "operands": rel.get("operand_ids"), "result_token_id": rel.get("result_id"),
                         "computed_value": None, "holds": None})
            for row in flag_rows(run_id, prid, did, j["flags"], j.get("rules_version")):
                _ins(con, "flag", row)
            _ins(con, "dispute_assessment", {"run_id": run_id, "dispute_id": did, "recommendation": j["recommendation"],
                 "decisive_flag_ids": j["decisive_flags"], "history_status": "HISTORY_NOT_AVAILABLE",
                 "return_draft": j.get("return_draft"), "parse_state": j.get("parse_state")})
            con.execute("RELEASE rec")
        except Exception as e:  # noqa: BLE001 - task 30 section 9: never lose a record because one write failed
            con.execute("ROLLBACK TO rec")
            con.execute("RELEASE rec")
            failed.append({"record_id": r.record_id, "error": f"{type(e).__name__}: {str(e)[:200]}"})
            _write_fallback(con, run_id, batch_id, r, out, failed[-1]["error"], now)
    for r in copies:           # an order copy keeps its own raw row and links to the explanation's dispute
        srid = f"{batch_id}:{r.row_number}"
        rf = hashlib.sha256(json.dumps({k: v for k, v in r.raw.items() if k not in ("Dispute Status", "Invoice Dups Removed")},
                                       sort_keys=True, default=str).encode()).hexdigest()[:16]
        _ins(con, "source_row", {"source_row_id": srid, "batch_id": batch_id, "row_number": r.row_number,
             "raw_columns": r.raw, "row_fingerprint": rf})
        if r.pk:
            _ins(con, "bill_record", {"pk": r.pk, "invoice_bill_id": r.raw.get("Invoice/Bill ID"), "pk_date": None,
                 "carrier_invoice_id": r.invoice_key, "shipment_gid": r.shipment_key})
        _ins(con, "dispute_source_row", {"dispute_id": rep_of[r.record_id], "source_row_id": srid, "link_type": "ORDER_COPY"})
    con.commit()
    return failed


WRITE_FAILED_EVIDENCE = {"stage": "database write"}


def write_failure_diag(error: str):
    """The flag a record gets when its rows could not be written (an existing code: the system has no usable stored
    reading for it, as with any other crash; the stage says where it failed)."""
    from freight_lineitems.checks import diag
    return diag("RUN.MODEL.ERROR", "run", WRITE_FAILED_EVIDENCE | {"error": error}, "3")


def _write_fallback(con, run_id: str, batch_id: str, r, out: dict, error: str, now: str) -> None:
    """The minimal rows of an explanation whose full write failed (each insert tolerates rows already present)."""
    from freight_lineitems.disposition import flags_from, recommend
    from freight_lineitems.schemas import Diagnostic
    did = r.record_id
    f, j = out.get("facts") or {}, out.get("judgment") or {}

    def ins(table, row):
        cols = _cols(table)
        vals = [json.dumps(row.get(c), default=str, ensure_ascii=False) if isinstance(row.get(c), (dict, list))
                else row.get(c) for c in cols]
        con.execute(f'INSERT OR IGNORE INTO "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)}) '
                    f'VALUES ({", ".join("?" * len(cols))})', vals)
    ins("dispute", {"dispute_id": did, "first_source_row_id": f"{batch_id}:{r.row_number}", "shipment_gid": r.shipment_key,
                    "carrier_invoice_id": r.invoice_key, "pk": r.pk, "event_time": str(r.event_date),
                    "description_sha256": f.get("text_sha256"), "description_redacted": f.get("text_redacted"),
                    "currency": f.get("currency"), "currency_basis": f.get("currency_basis"), "row_number": r.row_number,
                    "n_rows": f.get("n_rows", 1), "n_orders": f.get("n_orders", 1 if r.pk else 0)})
    prid = f"{run_id}:{did}"
    ins("parse_run", {"parse_run_id": prid, "run_id": run_id, "dispute_id": did, "status": "WRITE_FAILED",
                      "n_attempts": 0, "first_attempt_id": None, "final_attempt_id": None})
    diags = [Diagnostic(**d) for d in j.get("diagnostics") or [] if isinstance(d, dict)] + [write_failure_diag(error)]
    flags = flags_from(diags)
    for row in flag_rows(run_id, prid, did, flags, j.get("rules_version")):
        ins("flag", row)
    rec = recommend(flags)
    ins("dispute_assessment", {"run_id": run_id, "dispute_id": did, "recommendation": rec["recommendation"],
                               "decisive_flag_ids": rec["decisive_flags"], "history_status": "HISTORY_NOT_AVAILABLE",
                               "return_draft": rec.get("return_draft"), "parse_state": "NO_READING"})


def stored_counts(con, run_id: str) -> dict:
    """Explanations and shipments stored for one run: {"claims": ids with a parse run and an assessment,
    "shipments": ids with a shipment result}."""
    claims = {d for (d,) in con.execute("""SELECT pr.dispute_id FROM parse_run pr JOIN dispute_assessment a
                                           ON a.dispute_id = pr.dispute_id AND a.run_id = pr.run_id WHERE pr.run_id = ?""",
                                        (run_id,))}
    ships = {g for (g,) in con.execute("SELECT shipment_gid FROM shipment_result WHERE run_id = ?", (run_id,))}
    return {"claims": claims, "shipments": ships}


def flag_rows(run_id: str, prid: str, did: str, flags: list[dict], rules_version: str | None) -> list[dict]:
    """The `flag` rows of one explanation's flags. Task 28 adds review_type, reason and targets (null when the flag
    object has none, e.g. a stored result from before task 28); every other column is as before."""
    return [{"flag_id": f"{prid}:f{k}", "run_id": run_id, "code": fl["code"],
             "level": "ROW" if fl["code"].startswith("SHIP.COPY") else "SHIPMENT" if fl["code"].startswith("SHIP.ROLLUP")
             else "PARSE", "target_type": "DISPUTE", "target_id": did, "dispute_id": did,
             "severity": fl["severity"].upper(), "origin": fl["origin"], "points_to_dispute_id": fl.get("points_to"),
             "points_to_line_item_id": None,
             "n_later_copies": next((e.get("n_later_copies") for e in fl["evidence"] if e.get("n_later_copies")), None),
             "evidence": fl["evidence"], "explanation": None, "rules_version": rules_version,
             "review_type": fl.get("review_type"), "reason": fl.get("reason"), "targets": fl.get("targets")}
            for k, fl in enumerate(flags)]


def write_shipments(con, run_id: str, ships: list[dict]) -> None:
    """Store the shipment results of one run (task 20): one shipment_result row per shipment, one shipment_line row
    per line. `ships` are rollup results with client names (pipeline.finish_batch)."""
    for sh in ships:
        _ins(con, "shipment_result", {
            "run_id": run_id, "shipment_gid": sh["shipment_key"], "schema_version": sh.get("schema_version"),
            "sap_bol": sh.get("sap_bol"), "original_amount": sh["original_amount"], "default_change": sh["default_change"],
            "new_total": sh["new_total"], "other_readings": sh["other_readings"], "items_total": sh.get("items_total"),
            "stated_amount_due": sh.get("stated_amount_due"), "gap": sh.get("gap"), "complete": int(sh["complete"]),
            "prior_history_status": (sh.get("prior_history") or {}).get("status"),
            "relation_undecided": int(bool(sh.get("relation_undecided"))), "recommendation": sh["recommendation"],
            "result": sh, "ledger_complete": int(sh["ledger_complete"]) if "ledger_complete" in sh else None})
        for ln in sh["lines"]:
            _ins(con, "shipment_line", {
                "run_id": run_id, "line_id": ln["line_id"], "shipment_gid": sh["shipment_key"],
                "dispute_id": ln["explanation"], "number_id": ln["number_id"], "amount": ln["amount"],
                "internal_codes": ln["codes"], "client_name": ln.get("client_name"), "is_tax": int(ln["is_tax"]),
                "status": ln["status"], "replaced_by": ln["replaced_by"], "added_by_code": int(ln["added_by_code"]),
                "handling": ln.get("handling"), "reason": ln.get("reason"), "what": ln.get("what")})
    con.commit()


def export_reviewer_decisions(con, path: Path | None = None) -> str:
    """Reviewer feedback as CSV (task 20 section 2.5): every row of `reviewer_decision`, oldest first, the columns of
    schema_v1.yaml in that order. Returns the CSV text; also writes it to `path` when given. Field meanings:
    docs/shipment_output_contract.md section 6."""
    import csv
    import io
    cols = _cols("reviewer_decision")
    order = "decided_at, decision_id" if "decided_at" in cols else "decision_id"
    rows = con.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in cols)} FROM reviewer_decision ORDER BY {order}').fetchall()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    w.writerows(["" if v is None else v for v in r] for r in rows)
    if path is not None:
        Path(path).write_text(buf.getvalue())
    return buf.getvalue()


def _str(x) -> str | None:
    return None if x is None else str(x)


def export_facts(con, run_id: str) -> list[dict]:
    """Downstream export (fact layer only): passed disputes with no flag a person must look at; their final line
    items with currency."""
    q = """SELECT d.dispute_id, d.shipment_gid, d.carrier_invoice_id, d.currency, d.currency_basis, pr.final_attempt_id
           FROM parse_run pr JOIN dispute d ON d.dispute_id = pr.dispute_id
           JOIN dispute_assessment a ON a.dispute_id = pr.dispute_id AND a.run_id = pr.run_id
           WHERE pr.run_id = ? AND pr.status = 'PASSED_CHECKS' AND a.recommendation = 'PASSED_CHECKS'"""
    out = []
    for row in con.execute(q, (run_id,)).fetchall():
        items = con.execute("""SELECT line_item_id, amount, is_credit, charge_code, combined_group, raw_charge_label,
                               carrier_stated_basis_type FROM line_item WHERE attempt_id = ?""", (row[5],)).fetchall()
        out.append({"dispute_id": row[0], "shipment_gid": row[1], "carrier_invoice_id": row[2], "currency": row[3],
                    "currency_basis": row[4],
                    "line_items": [dict(zip(["line_item_id", "amount", "is_credit", "charge_code", "combined_group",
                                             "raw_charge_label", "carrier_stated_basis_type"], it)) for it in items]})
    return out


def export_review(con, run_id: str) -> list[dict]:
    """Reviewer view: every dispute with its assessment and flags (attempts are in parse_attempt)."""
    q = """SELECT d.dispute_id, d.carrier_invoice_id, d.description_redacted, pr.status,
                  a.recommendation FROM dispute d JOIN parse_run pr ON pr.dispute_id = d.dispute_id
                  JOIN dispute_assessment a ON a.dispute_id = d.dispute_id AND a.run_id = pr.run_id WHERE pr.run_id = ?"""
    out = []
    for r in con.execute(q, (run_id,)).fetchall():
        fl = con.execute("SELECT code, severity, points_to_dispute_id FROM flag WHERE run_id = ? AND dispute_id = ?",
                         (run_id, r[0])).fetchall()
        out.append({"dispute_id": r[0], "carrier_invoice_id": r[1], "text_redacted": r[2], "parse_status": r[3],
                    "recommendation": r[4],
                    "flags": [{"code": c, "severity": s, "points_to": p} for c, s, p in fl]})
    return out


def ingest_only(con, records: list, source_name: str) -> int:
    """Deterministic ingest without the model (S2 check): raw rows, shipments, invoices, bill records, disputes."""
    from freight_lineitems.pipeline import assemble, prepare
    results = [assemble(prepare(r), None) for r in records]
    write_run(con, f"ingest-{source_name}", source_name, records, results, {"model": None},
              yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text()))
    return len(results)


_ = normalize  # re-exported for callers that build content keys
