"""One record through the whole pipeline, and the batch runner.

Every record goes through the model; there is no branch that skips or rejects a record before it (decision 2.1).
Output per record has three layers (decision 3.9 / task 06 C; P5 finalises the shape):
- facts: source fields as read, redacted text, number table, the final reading and line items, claim arithmetic;
- judgment: flags and the recommendation (rules only);
- process: every attempt (the first included), the full model transcript and usage.
Row-level output is written only under data/interim/runs/ (git-ignored).
"""

from __future__ import annotations

import json
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal

from freight_lineitems import budget, duplicates
from freight_lineitems.agent import Session, run_agent
from freight_lineitems.checks import Ctx, diag, reason_code_conflict, step2_diagnostics
from freight_lineitems.config import RULES, RUNS_DIR, country, versions
from freight_lineitems.disposition import flags_from, recommend
from freight_lineitems.numbers import parse
from freight_lineitems.records import InputRecord, group_explanations
from freight_lineitems.schemas import Diagnostic, LLMInput, LLMNumberView
from freight_lineitems import features, screen, skilltext, spaced
from freight_lineitems.skilltext import render_examples  # noqa: F401  (kept importable from here)
from freight_lineitems.textprep import injection_hits, normalize, redact, redaction_altered_digits, sha256
from freight_lineitems.tools import load_examples


_PROMPT_SHA: dict = {}
READING_SCHEMA_VERSION = "reading-output-1.3"      # docs/reading_output_contract.md (1.1, task 28: review fields on
                                                   # flags; 1.2, task 30: number_handling, parse_state;
                                                   # 1.3, task 43: facts.spaced_numbers, process.spaced_step)


def system_prompt(examples: list[dict] | None = None, lay: str | None = None) -> str:
    """The reading skill's system prompt for a layout (task 19; skilltext.py). `single`: the core with every topic
    reference and the fixed example set (the real dev examples, git-ignored; synthetic ones when absent). `routed`:
    the core with the generic examples of rules.yaml `features.examples.generic_ids`. `examples` replaces the default
    fixed examples (tests). A missing example set is an error, not an empty section."""
    lay = lay or skilltext.layout()
    if examples is not None:
        ex = examples
    elif lay == "routed":
        ex = features.generic_examples(features.example_library())
    else:
        ex = load_examples()
    if not ex:
        raise FileNotFoundError("worked examples missing: run data/interim/skill/build_examples.py")
    out = skilltext.system_prompt(lay, ex)
    _PROMPT_SHA["sha"] = sha256(out)[:16]
    return out


def prepare(rec: InputRecord) -> dict:
    """Steps 1-2 (deterministic). Returns the prepared record; nothing here rejects a record."""
    t = normalize(rec.text_raw)
    red, n_p, n_e = redact(t)
    d: list[Diagnostic] = []
    if n_p or n_e:
        d.append(diag("REC.TEXT.PII_REDACTED", "text", {"n_person": n_p, "n_email": n_e}, "1"))
    if redaction_altered_digits(t, red):
        d.append(diag("REC.TEXT.REDACTION_ALTERED_DIGITS", "text", {}, "1"))
    if t == "":
        d.append(diag("REC.TEXT.EMPTY", "text", {}, "1"))
    if any(ord(c) > 126 for c in t):
        d.append(diag("REC.TEXT.NON_ASCII", "text", {"chars": sorted({c for c in t if ord(c) > 126})[:10]}, "1"))
    hits = injection_hits(t)
    if hits:
        d.append(diag("REC.TEXT.INJECTION_SUSPECT", "text", {"patterns_hit": hits}, "1"))
    oc, dc = country(rec.origin_state), country(rec.destination_state)
    if oc != dc:
        d.append(diag("REC.FIELD.CROSS_BORDER", "source", {"origin_country": oc, "destination_country": dc}, "1"))
    base = {"rec": rec, "text_norm": t, "redacted": red, "n_person": n_p, "n_email": n_e, "step1_diags": d,
            "origin_country": oc, "destination_country": dc, "currency": RULES["currency"]["fixed"]}
    out = _number_stage(base)
    out["spaced"] = {"candidates": spaced.candidates(out["parse"], red), "decisions": None, "step": None}
    return out


def _number_stage(base: dict, spaced_decisions: list[dict] | None = None) -> dict:
    """Step 2 on a prepared record: the number table, its diagnostics and the model input. With the decisions of
    the spaced-number step (task 43) the table is built with their forced spans and the model input says how each
    place was read."""
    rec: InputRecord = base["rec"]
    red = base["redacted"]
    p = parse(red, spaced.forced_spans(spaced_decisions) if spaced_decisions else None)
    if spaced_decisions:
        spaced.attach_ids(spaced_decisions, p)
    ctx = Ctx(record_id=rec.record_id, text=red, parse=p, origin_state=rec.origin_state,
              destination_state=rec.destination_state, event_date=rec.event_date, spaced=spaced_decisions or [])
    d = list(base["step1_diags"]) + step2_diagnostics(ctx)
    llm_input = LLMInput(
        redacted_text=red, marked_text=p.marked_text,
        numbers=[LLMNumberView(id=n.id, raw=n.raw, value=str(n.value), has_dollar=n.has_dollar, space_merged=n.space_merged,
                               leading_dot=n.leading_dot, trailing_dot=n.trailing_dot, decimals=n.decimals,
                               minus_before=n.minus_before, prev_symbol=n.prev_symbol, unit_hint=n.unit_hint)
                 for n in p.numbers],
        unrecognized=p.unrecognized, origin_province=rec.origin_state, destination_province=rec.destination_state,
        spaced_numbers=spaced.llm_view(spaced_decisions) if spaced_decisions else None)
    return base | {"parse": p, "ctx": ctx, "pre_diags": d, "llm_input": llm_input}


def apply_spaced(prep: dict, res: dict | None) -> dict:
    """Task 43: a new prepared record built from the spaced-number step's answer (spaced.classify); `prep` itself is
    not changed (hybrid reads the same prepared record again with Sonnet). Places the answer left undecided or did
    not classify keep the parser's reading; their flags are added in assemble."""
    cands = prep["spaced"]["candidates"]
    decs = spaced.decisions(cands, res)
    out = _number_stage(prep, decs)
    out["spaced"] = {"candidates": cands, "decisions": decs, "step": spaced.summary(res)}
    return out


def run_spaced(prep: dict, client, req_kw: dict, book: budget.UsageBook) -> dict:
    """Task 43: the spaced-number step for one prepared record. No call when the text has no digits separated by
    spaces (the record is returned unchanged). A crash of the call is kept as the step's error; the places are then
    not classified and go to a person."""
    cands = prep["spaced"]["candidates"]
    if not cands:
        return prep
    try:
        res = spaced.classify(prep["redacted"], cands, client, req_kw, book)
    except BudgetCapReached:
        raise                                     # the run's budget stop (task 41) ends the claim as for any other call
    except Exception as e:  # noqa: BLE001 - a crash becomes NUM.SPACE.NOT_CLASSIFIED, never a silent default
        res = {"readings": {}, "errors": {}, "calls": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
    return apply_spaced(prep, res)


def prepare_or_fail(rec: InputRecord) -> dict:
    """`prepare`, and when it crashes on one record (task 30 section 9) a minimal prepared record with no text (the
    raw text is never kept) and a RUN.MODEL.ERROR finding (stage `prepare`); the record then goes through the
    pipeline without a model call and reaches a person."""
    try:
        return prepare(rec)
    except Exception as e:  # noqa: BLE001 - a crash on one record becomes an explicit flag, never a silent drop
        p = parse("")
        ctx = Ctx(record_id=rec.record_id, text="", parse=p, origin_state=rec.origin_state,
                  destination_state=rec.destination_state, event_date=rec.event_date)
        oc, dc = country(rec.origin_state), country(rec.destination_state)
        return {"rec": rec, "text_norm": "", "redacted": "", "n_person": 0, "n_email": 0, "parse": p, "ctx": ctx,
                "pre_diags": [], "llm_input": None, "origin_country": oc, "destination_country": dc,
                "currency": RULES["currency"]["fixed"], "spaced": {"candidates": [], "decisions": None, "step": None},
                "failed": diag("RUN.MODEL.ERROR", "run", {"stage": "prepare", "error": type(e).__name__,
                                                          "message": str(e)[:300]}, "3")}


def _clean_attempt(a: dict) -> dict:
    return {k: v for k, v in a.items() if not k.startswith("_")}


def run_model(prep: dict, client, req_kw: dict, book: budget.UsageBook, sys_prompt: str, examples: list[dict],
              exclude_record_ids: set[str], lay: str = "single", library: list[dict] | None = None) -> dict:
    """One explanation through the model. In the routed layout code first picks the topic references and similar
    examples for its input (features.routing); what was picked is kept in the output (process.routing)."""
    rec: InputRecord = prep["rec"]
    sess = Session(ctx=prep["ctx"], llm_input=prep["llm_input"])
    excl = exclude_record_ids | {rec.record_id}
    route = {"layout": lay}
    preamble = ""
    if lay == "routed":
        r = features.routing(prep["redacted"], prep["parse"].marked_text, library or [], excl, rec.shipment_key)
        preamble = r.pop("preamble")
        route |= r
    tr = run_agent(sess, sys_prompt, client, req_kw, book, examples, excl, rec.shipment_key, preamble=preamble)
    return {"session": sess, "transcript": tr, "routing": route}


def stated_amount_due(p, reading: dict | None) -> dict | None:
    """Task 19 addendum: the amount the text presents as owed now, as the reading gives it, with its value from the
    number table. Stored and counted in reports only; no rule reads it (concepts.stated_amount_due)."""
    sid = (reading or {}).get("stated_amount_due_id")
    if not sid:
        return None
    from freight_lineitems.checks import region_value
    vals = {n.id: str(n.value) for n in p.numbers} | {u.id: str(region_value(u.raw)) for u in p.unrecognized}
    return {"number_id": sid, "value": vals.get(sid), "evidence_phrase": reading.get("stated_amount_due_evidence")}


def assemble(prep: dict, model_out: dict | None, extra_diags: list[Diagnostic] | None = None) -> dict:
    """Build the output record (facts / judgment / process) from the prepared record and the model run."""
    rec: InputRecord = prep["rec"]
    p = prep["parse"]
    diags: list[Diagnostic] = list(prep["pre_diags"]) + list(extra_diags or [])
    sp = prep.get("spaced") or {"candidates": [], "decisions": None, "step": None}
    sp_decs = sp["decisions"] if sp["decisions"] is not None else spaced.decisions(sp["candidates"], None)
    diags += spaced.diagnostics(sp_decs)          # task 43: undecided or not classified -> a person
    process: dict = {"model_ran": model_out is not None}
    if sp["candidates"]:
        process["spaced_step"] = sp["step"]
    if model_out is not None and model_out.get("routing"):
        process["routing"] = model_out["routing"]
    if model_out is not None and "screening" in model_out:      # task 19: the screening call's answer and its flag
        diags += screen.diagnostics(model_out["screening"])
        process["screening"] = screen.summary(model_out["screening"])
    final_reading = None
    claim = None
    status = "NOT_RUN"
    if model_out is not None:
        sess: Session = model_out["session"]
        tr = model_out["transcript"]
        diags += sess.outcome_diagnostics() + list(tr["events"])
        if sess.final is not None:
            status = sess.final["status"]
            last = sess.attempts[sess.final["attempt_no"] - 1]
            diags += [Diagnostic(**x) for x in last["record_diagnostics"]]
            if last.get("_sub") is not None:
                diags += reason_code_conflict(rec.reason_code, last["_sub"])
            final_reading = last["raw_submission"]
            claim = last["claim"]
            from freight_lineitems.reading_checks import reading_diagnostics
            diags += reading_diagnostics(json.loads(p.model_dump_json()), final_reading)
        elif sess.attempts:
            status = "NO_FINAL_SUBMISSION"
            final_reading = sess.attempts[-1]["raw_submission"]
        else:
            status = "NO_SUBMISSION"
        if any(d.code in ("RUN.MODEL.ERROR", "RUN.MODEL.REFUSAL") for d in tr["events"]) and sess.final is None:
            status = "ERROR"
        process |= {"attempts": [_clean_attempt(a) for a in sess.attempts], "final": sess.final,
                    "n_model_calls": len(tr["calls"]), "transcript": tr}
    else:
        diags.append(diag("RUN.SUBMIT.NONE", "run", {"reason": "model not run"}, "3"))
    flags = flags_from(diags)
    judgment = recommend(flags)
    return {
        "schema_version": READING_SCHEMA_VERSION,
        "record_id": rec.record_id,
        "facts": {
            "source": {k: (str(v) if isinstance(v, (Decimal, datetime)) else v) for k, v in asdict(rec).items() if k != "text_raw"},
            "invoice_key": rec.invoice_key,
            "origin_country": prep["origin_country"], "destination_country": prep["destination_country"],
            "currency": prep["currency"], "currency_basis": "FIXED_USD",
            "text_sha256": sha256(prep["text_norm"]), "text_redacted": prep["redacted"],
            "number_table": json.loads(p.model_dump_json()),
            "parse_status": status,
            "reading": final_reading, "claim": claim,
            "stated_amount_due": stated_amount_due(p, final_reading),
            "spaced_numbers": sp_decs,             # task 43: one entry per place of digits separated by spaces
        },
        "judgment": {"flags": flags, **judgment, "diagnostics": [d.model_dump() for d in diags]},
        "process": process,
        "versions": versions() | {"system_prompt_sha": _PROMPT_SHA.get("sha")},
    }


def finish_batch(records: list[InputRecord], results: list[dict], *, prior_history,
                 relation_suggestions: dict[str, list[dict]] | None = None) -> tuple[list[dict], list[dict]]:
    """Everything after the model, for one batch (task 20 section 2.1): order-copy facts and flags on each
    explanation's result (duplicates.apply), then the shipment roll-up (rollup.rollup_results, with the cross-batch
    history source and the relation suggestions) and the client names of every line
    (charge_map.annotate). `results` are one per explanation, keyed by the representative row's record id. Returns
    (results, shipments). run_batch and every evaluation script call this one function, so production and
    evaluation compute the shipment results the same way. `prior_history` is required (task 31 section 6): the run's
    own source, history_sources.StoredHistory for a stored run, or history_sources.NO_HISTORY; leaving it out is an
    error, so no recomputation silently drops a history."""
    results = duplicates.apply(records, results)
    ships = shipments_of(results, prior_history=prior_history, relation_suggestions=relation_suggestions)
    from freight_lineitems import ledger
    ledger.annotate_results(results, ships)      # task 30: handling / reason / what per number, parse_state
    return results, ships


def shipments_of(results: list[dict], *, prior_history,
                 relation_suggestions: dict[str, list[dict]] | None = None) -> list[dict]:
    """The shipment half of finish_batch, for results that already carry their order-copy facts (stored runs): the
    roll-up, the client names and (task 30) the processing ledger. Evaluation scripts that start from stored
    explanations call this, never rollup.rollup_results directly. `prior_history` is required, as in finish_batch."""
    from freight_lineitems import charge_map, ledger, rollup
    from freight_lineitems.history_sources import require_history
    ships = rollup.rollup_results(results, require_history(prior_history), relation_suggestions)
    by_id = {r["record_id"]: r for r in results}
    for sh in ships:
        charge_map.annotate(sh)
        ledger.annotate_shipment(sh, by_id)      # task 30: the processing ledger (output fields only)
    return ships


# Task 31 section 5: THE list of environment variables that change how a run behaves or what it outputs. It is the only
# entry: run_record records the ones set (env_overrides) and the one test-split run (scratch/final/run_test_once.py)
# refuses while any is set in the environment or in .env. Add a new behaviour variable here and nowhere else.
BEHAVIOUR_ENV = (
    "FL_SKILL_LAYOUT", "FL_REDACTION_ENGINE", "FL_SCREENING", "FL_TAXONOMY_LAYOUT",   # reading and screening (task 30)
    "FL_LLM_BACKEND",            # anthropic or ollama: which model service reads the text (llm_client.backend)
    "FL_LOCAL_MODEL",            # the local model tag (local_backend, llm_client.request_kwargs)
    "FL_LOCAL_OUTPUT",           # schema or harmony: how the local model's answer is constrained
    "FL_LOCAL_THINK",            # thinking on or off
    "FL_LOCAL_TEMPERATURE",      # sampling temperature
    "FL_LOCAL_SEED",             # sampling seed
    "FL_LOCAL_NUM_CTX",          # context length (a long prompt can be cut)
    "FL_LOCAL_URL",              # which server, hence which model files
    "FL_LOCAL_TIMEOUT_S",        # a shorter timeout turns slow answers into failures
)
# Read by the code but left out, because they do not change a reading or a total: FL_LOCAL_RAW_LOG (only appends the
# server's answers to a log file), FL_LOCAL_PREFLIGHT (only skips the server probe before a local run; the local
# backend itself is refused through FL_LLM_BACKEND), FL_BUDGET_CAP_USD (where a run stops for cost; the owner sets
# it for the final run), FL_ALLOW_TEST_SPLIT and FL_ALLOW_RAW (access gates the final run needs), ANTHROPIC_API_KEY
# (the credential).


def behaviour_env() -> dict[str, str]:
    """The BEHAVIOUR_ENV variables set in this process, with their values."""
    import os
    return {k: os.environ[k] for k in BEHAVIOUR_ENV if k in os.environ}


def behaviour_env_in_dotenv(path=None) -> list[str]:
    """Names of the BEHAVIOUR_ENV variables the project's .env would set (llm_client loads .env only when the client
    is built, after any check). Names only."""
    from freight_lineitems.llm_client import dotenv_names
    names = set(dotenv_names(path))
    return [k for k in BEHAVIOUR_ENV if k in names]


def run_record(model_settings: dict) -> dict:
    """What a run must record to be reproduced (task 20 section 2.6): code version (git commit and whether the tree
    had uncommitted changes), redaction method, skill layout, skill / rules / taxonomy / example versions, model."""
    import subprocess
    from freight_lineitems.config import ROOT
    from freight_lineitems.textprep import redaction_engine

    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    status = git("status", "--porcelain", "--untracked-files=no")
    return {"git_commit": git("rev-parse", "HEAD") or "unknown", "git_dirty": bool(status) if status is not None else None,
            "redaction_engine": redaction_engine(), "screening_enabled": screen.enabled(),
            "model": model_settings.get("model"), "reading_schema_version": READING_SCHEMA_VERSION,
            "shipment_schema_version": __import__("freight_lineitems.ledger", fromlist=["x"]).SHIPMENT_SCHEMA_VERSION,
            "env_overrides": behaviour_env(),
            **versions()}


def write_outputs(out_dir, run_id: str, run_name: str, records: list[InputRecord], results: list[dict],
                  ships: list[dict], model_settings: dict, *, prior_history,
                  relation_suggestions: dict[str, list[dict]] | None) -> dict:
    """Write a finished batch: run.sqlite, records.jsonl, shipments.jsonl, the shipment table (CSV, JSON) and the
    two exports. Shared by run_batch and the offline replay (python -m freight_lineitems.offline).

    Task 30 section 9: an explanation whose database write failed is stored in a minimal form with RUN.MODEL.ERROR
    (stage `database write`, db.write_run); the same flag is added to its output record and the shipments are rolled
    up again, so the files and the database agree. `results` and `ships` are updated in place. Returns the count
    check (`count_check`): explanations and shipments in, and stored.

    Task 31 section 6: `prior_history` and `relation_suggestions` are the ones the batch's finish_batch was given
    (required); that recomputation goes through shipments_of with exactly them."""
    from freight_lineitems import db, ledger, shipment_table

    def files():
        with (out_dir / "records.jsonl").open("w") as f:
            for r in results:
                f.write(json.dumps(r, default=str, ensure_ascii=False) + "\n")
        with (out_dir / "shipments.jsonl").open("w") as f:
            for sh in ships:
                f.write(json.dumps(sh, default=str, ensure_ascii=False) + "\n")
        shipment_table.write(ships, out_dir)
    files()                                       # the files first: they exist even if the database write fails
    con = db.connect(out_dir / "run.sqlite")
    try:                                          # task 49 (F02): the connection is closed whatever happens
        failed = db.write_run(con, run_id, run_name, records, results, model_settings, RULES)
        if failed:
            by_id = {r["record_id"]: r for r in results}
            for x in failed:
                r = by_id[x["record_id"]]
                diags = [Diagnostic(**d) for d in r["judgment"].get("diagnostics") or []] + [db.write_failure_diag(x["error"])]
                fl = flags_from(diags)
                r["judgment"] |= {"flags": fl, **recommend(fl), "diagnostics": [d.model_dump() for d in diags]}
                r["facts"]["parse_status"] = "WRITE_FAILED"     # as stored: no usable reading, the shipment is incomplete
            ships[:] = shipments_of(results, prior_history=prior_history, relation_suggestions=relation_suggestions)
            ledger.annotate_results(results, ships)
            files()
        db.write_shipments(con, run_id, ships)
        facts, review = db.export_facts(con, run_id), db.export_review(con, run_id)
        (out_dir / "export_facts.json").write_text(json.dumps(facts, indent=1, default=str))
        (out_dir / "export_review.json").write_text(json.dumps(review, indent=1, default=str, ensure_ascii=False))
        counts = count_check(records, db.stored_counts(con, run_id), failed)
    finally:
        con.close()
    counts["csv_export"] = write_csvs(out_dir, facts, review)
    return counts


def write_csvs(out_dir, facts: list[dict], review: list[dict]) -> dict:
    """Task 49 (audits F02 / E-04): the two CSV files, derived from the JSON exports, for Excel. They are not needed by
    anything else of the run, so a failure here is recorded (returned; run_batch puts it in run_info.json and the
    test-split manifest copies it) and does not fail the run. Rebuild them later without a model call:
    `uv run python -m freight_lineitems.export_csv <run folder>`."""
    from freight_lineitems import export_csv
    try:
        paths = export_csv.write_run_csvs(out_dir, facts, review)
        return {"ok": True, "files": [p.name for p in paths]}
    except Exception as e:  # noqa: BLE001 - a derived file never fails a run whose readings are stored
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}",
                "rebuild": f"uv run python -m freight_lineitems.export_csv {out_dir}"}


def count_check(records: list[InputRecord], stored: dict, failed: list[dict] | None = None) -> dict:
    """Task 30 section 9 (b): how many explanations (claims) and shipments came in, and how many were stored.
    `ok` is false when any is missing; the missing ids are listed. The caller fails the run then."""
    reps = {g[0].record_id for g in group_explanations(records)}
    ships = {r.shipment_key for r in records}
    miss_c, miss_s = sorted(reps - stored["claims"]), sorted(ships - stored["shipments"])
    return {"claims_in": len(reps), "claims_stored": len(stored["claims"] & reps), "shipments_in": len(ships),
            "shipments_stored": len(stored["shipments"] & ships), "missing_claims": miss_c, "missing_shipments": miss_s,
            "stored_after_write_failure": [x["record_id"] for x in failed or []], "ok": not miss_c and not miss_s}


class CountCheckFailed(RuntimeError):
    """A run stored fewer explanations or shipments than came in (task 30 section 9 (b))."""


def assert_counts(counts: dict, run_id: str) -> None:
    if not counts["ok"]:
        raise CountCheckFailed(f"run {run_id}: {counts['claims_stored']} of {counts['claims_in']} claims and "
                               f"{counts['shipments_stored']} of {counts['shipments_in']} shipments stored; missing claims "
                               f"{counts['missing_claims'][:20]}, missing shipments {counts['missing_shipments'][:20]}")


class BudgetCapReached(RuntimeError):
    """The next model call could take the cumulative spending past the budget cap (task 41, audit N-01): no new
    model call. `stage` is what agent.run_agent records with the error (task 41, audits R03 / N-06)."""
    stage = "budget"


class _CapGuard:
    """Task 41 (audit N-01): stops new model calls once the cumulative spending would pass the budget cap.

    `room` = the cap minus what the ledgers held when this run started minus the reservations of other runs in
    flight (budget.room_usd). A new call starts only while measured + margin <= room, where measured is this run's
    measured cost (UsageBook) and margin = the largest single call measured so far in this run x `in_flight` (the
    calls that can be under way at once: the workers). So the calls already in flight, each costing at most as much
    as the largest so far, keep the cumulative spending within the cap. The reservation (--est x claims) is checked
    when the run starts (budget.reserve) and no longer stops a running test-split run (task 38's rule).

    Per thread it counts the calls a claim actually made since `begin()` and whether a call of it was stopped, so a
    claim stopped by the budget records its real calls (task 41, audits R03 / N-06)."""

    def __init__(self, book, room: float, in_flight: int):
        import threading
        self.book, self.room, self.in_flight = book, float(room), max(1, int(in_flight))
        self.largest, self.stopped_calls, self.stopped_claims = 0.0, 0, []
        self.lock, self._tl = threading.Lock(), threading.local()

    def begin(self, claim_id: str) -> None:
        self._tl.claim, self._tl.calls, self._tl.stopped = claim_id, 0, False

    def calls_here(self) -> int:
        return getattr(self._tl, "calls", 0)

    def stopped_here(self) -> bool:
        return getattr(self._tl, "stopped", False)

    def margin(self) -> float:
        return self.largest * self.in_flight

    def spent(self) -> bool:
        return self.book.cost() + self.margin() > self.room

    def message(self) -> str:
        return (f"measured ${self.book.cost():.4f} + margin ${self.margin():.4f} (largest call x {self.in_flight} in "
                f"flight) exceeds the room ${self.room:.4f} left under the budget cap: no new model call")

    def stop(self) -> None:
        with self.lock:
            self.stopped_calls += 1
            c = getattr(self._tl, "claim", None)
            if c is not None and c not in self.stopped_claims:
                self.stopped_claims.append(c)
        self._tl.stopped = True

    def facts(self) -> dict:
        return {"rule": "cumulative cap (task 41)", "room_usd": round(self.room, 6),
                "measured_usd": round(self.book.cost(), 6), "largest_call_usd": round(self.largest, 6),
                "in_flight": self.in_flight, "reached": self.spent(), "calls_stopped": self.stopped_calls,
                "claims_stopped": sorted(self.stopped_claims)}

    def wrap(self, client):
        guard = self

        class _Messages:
            def create(self, **kw):
                if guard.spent():
                    guard.stop()
                    raise BudgetCapReached(guard.message())
                resp = client.messages.create(**kw)
                guard._tl.calls = guard.calls_here() + 1
                u = budget.Usage(model=resp.model)
                u.add_response_usage(resp.usage)
                one_call = budget.cost_usd(u.as_dict())
                with guard.lock:
                    guard.largest = max(guard.largest, one_call)
                return resp

        class _Guarded:
            messages = _Messages()

            def __getattr__(self, name):          # settings(), base_url, http ... of the wrapped client
                return getattr(client, name)
        return _Guarded()


def run_batch(records: list[InputRecord], run_name: str, estimate_per_record: float, workers: int = 6,
              exclude_record_ids: set[str] | None = None, note: str = "", prior_history=None,
              relation_suggestions: dict[str, list[dict]] | None = None, group: str | None = None,
              make_local=None, make_sonnet=None, stop_at_cap: bool = False, run_id: str | None = None,
              checkpoint=None, progress=None) -> tuple[str, list[dict]]:
    """Merge order copies into explanations, prepare one record per explanation (its first row), check the budget,
    run the model in parallel, write outputs and the ledger entry. The estimate is per explanation. `prior_history`
    (task 25): earlier exports of the same shipments, e.g. `rollup.ResultsHistory.from_runs([...])`; none given
    means this run has no history source (history_sources.NO_HISTORY, every shipment NOT_PROVIDED). The same
    history and relation suggestions are handed to finish_batch and to write_outputs (task 31 section 6).

    `group` (task 37, run_groups.py): None = the model of the environment, as before; `sonnet`, `local` or `hybrid` =
    that group, built in code (no environment variable is read for it); every claim then records where its reading
    came from (process.model_route). In `hybrid`, the claims whose local result carries a Model unsure or No reading
    flag are read again by Sonnet with the same input, and Sonnet's result replaces the local one. `make_local` and
    `make_sonnet` replace the readers' construction (tests).

    `stop_at_cap` (task 41, audit N-01; the test-split run sets it; task 38 stopped at the run's reservation): no new
    model call is made once the cumulative spending (the ledgers read when the run starts, this run's measured cost
    and a margin for the calls in flight) would pass the budget cap (_CapGuard). A claim stopped before any model call
    for it gets RUN.MODEL.ERROR (stage `budget`, model_calls 0) and no reading model; a claim stopped part-way keeps
    the calls it made, its error records stage `budget`, and its reading model is the model it called (audits R03 /
    N-06). Either goes to a person; a budget stop is never a screening failure. Off (the default), nothing changes.

    Task 42 (the Excel import, imports.py), three optional arguments; left out, nothing changes:
    - `run_id`: use this run id (and its folder) instead of a new one, so a run resumed after an interruption writes
      to the same place;
    - `checkpoint`: an object with `done() -> {record id: result}` and `save(result)`. Explanations whose
      representative row is in `done()` are not prepared or read again; their stored result is used. Every new result
      is saved the moment it is assembled, so an interruption loses at most the explanations in flight. Every result
      (stored or new) then goes through the same JSON round trip, so a resumed run is computed exactly as one that was
      never interrupted. Output files left by an interrupted write are removed and written again from the full set;
      the budget estimate and the ledger entry cover only the explanations read in this call. Not combined with
      `group` (the hybrid second pass is not checkpointed);
    - `progress(n_done, n_total)`: called after each explanation (stored ones count as done from the start)."""
    from freight_lineitems.history_sources import NO_HISTORY
    from freight_lineitems.llm_client import client as make_client, request_kwargs

    prior_history = NO_HISTORY if prior_history is None else prior_history

    if checkpoint is not None and group is not None:
        raise ValueError("a checkpointed run (task 42) uses the model of the environment; group runs are not checkpointed")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    all_reps = [g[0] for g in group_explanations(records)]      # task 14 / T12-02: one model reading per explanation
    done = dict(checkpoint.done()) if checkpoint is not None else {}     # task 42: explanations already read
    reps = [r for r in all_reps if r.record_id not in done]
    est = round(estimate_per_record * len(reps), 4)
    run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + run_name + "-" + uuid.uuid4().hex[:4]
    if checkpoint is not None:
        budget.release(run_id)                 # a reservation left by an interrupted call of the same run
    ok, msg = budget.reserve(run_id, est)      # audit M6: check and reserve atomically across processes
    if not ok:
        raise RuntimeError("budget: " + msg)
    out_dir = RUNS_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    preps = [prepare_or_fail(r) for r in reps]     # Presidio sequentially (not thread-safe)
    book = budget.UsageBook()
    if group is None:
        cl, kw, second, group_facts = make_client(), request_kwargs(), None, None
    else:
        from freight_lineitems import run_groups
        first, second = run_groups.readers(group, workers, make_local, make_sonnet)
        cl, kw, workers = first.client, first.kw, first.workers
        group_facts = {"group": group, "first": {**first.facts, "name": first.name, "model": kw["model"]},
                       "sent_on_to": None if second is None else {**second.facts, "name": second.name,
                                                                   "model": second.kw["model"]}}
    lay = skilltext.layout()
    ex = load_examples()
    library = features.example_library() if lay == "routed" else None
    sp = system_prompt(None, lay)
    # routed: an example may be chosen for any other explanation (the generic ones are excluded by id in features.py);
    # an explanation never gets itself or its shipment as an example (run_model adds its own id, features its shipment)
    excl = set(exclude_record_ids or set())

    use_screen = screen.enabled()
    guard = None
    if stop_at_cap:
        guard = _CapGuard(book, budget.room_usd(run_id), max(workers, second.workers if second is not None else 1))
    if guard is not None:
        cl = guard.wrap(cl)
        if second is not None:
            second.client = guard.wrap(second.client)

    def budget_stopped(prep):
        """Task 41 (R03 / N-06): the budget stopped this claim; the evidence records the calls it actually made."""
        return assemble(prep, None, [diag("RUN.MODEL.ERROR", "run", {"stage": "budget", "error": "BudgetCapReached",
                                                                      "message": guard.message(),
                                                                      "model_calls": guard.calls_here()}, "3")])

    def one(prep, cl=cl, kw=kw):
        if prep.get("failed"):                    # task 30 section 9: preparation crashed; no model call, flagged
            return assemble(prep, None, [prep["failed"]])
        if guard is not None:
            guard.begin(prep["rec"].record_id)
            if guard.spent():                     # task 41: the cap would be passed; no call, sent to a person
                return budget_stopped(prep)
        scr = None
        if use_screen:     # task 19: the screening call runs on every explanation, before the reading; it skips nothing
            try:
                scr = screen.screen(prep["redacted"], cl, kw, book)
            except BudgetCapReached:              # task 41 (R03): a budget stop, not a failed screening
                return budget_stopped(prep)
            except Exception as e:  # noqa: BLE001
                scr = {"result": None, "quote_found": None, "calls": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
        try:
            prep = run_spaced(prep, cl, kw, book)     # task 43: only claims with digits separated by spaces call it
            mo = run_model(prep, cl, kw, book, sp, ex, excl, lay, library)
            if guard is not None and guard.stopped_here() and guard.calls_here() == 0:
                return budget_stopped(prep)       # stopped at its first call: no model was called for it
            if use_screen:
                mo["screening"] = scr
            return assemble(prep, mo)
        except BudgetCapReached:
            return budget_stopped(prep)
        except Exception as e:  # noqa: BLE001 - any crash becomes an explicit flag, never a silent drop
            return assemble(prep, None, [diag("RUN.MODEL.ERROR", "run", {"error": type(e).__name__, "message": str(e)[:300]}, "3")]
                            + screen.diagnostics(scr))

    if checkpoint is not None or progress is not None:        # task 42: save each result as soon as it exists
        import threading
        bare, tick, n_total = one, threading.Lock(), len(all_reps)
        n_done = [len(done)]
        if progress is not None:
            progress(n_done[0], n_total)

        def one(prep, cl=cl, kw=kw):
            r = bare(prep, cl, kw)
            if checkpoint is not None:
                checkpoint.save(r)
            with tick:
                n_done[0] += 1
                k = n_done[0]
            if progress is not None:
                progress(k, n_total)
            return r

    # the first record runs alone so it writes the shared prompt cache; the rest then read it in parallel
    results = [one(preps[0])] if preps else []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results += list(pool.map(one, preps[1:]))
    if checkpoint is not None:     # task 42: one result per explanation, in input order, all through the same round trip
        fresh = {r["record_id"]: r for r in results}
        both = set(fresh) & set(done)
        if both:
            raise RuntimeError(f"run {run_id}: explanations read twice: {sorted(both)[:10]}")
        results = [json.loads(json.dumps(done[r.record_id] if r.record_id in done else fresh[r.record_id], default=str,
                                         ensure_ascii=False)) for r in all_reps]
        for name in ("run.sqlite", "run.sqlite-journal"):       # left by an interrupted write; rebuilt below
            (out_dir / name).unlink(missing_ok=True)
    if group is not None:
        from freight_lineitems import run_groups
        for r in results:
            run_groups.mark(r, group, kw["model"])
    if second is not None:                        # hybrid: Model unsure / No reading -> Sonnet reads it again
        send = [(i, run_groups.escalation_reasons(r)) for i, r in enumerate(results)]
        send = [(i, why) for i, why in send if why]

        def again(item):
            i, why = item
            return i, why, one(preps[i], second.client, second.kw)
        redo = [again(send[0])] if send else []   # the first alone writes Sonnet's prompt cache, as in the sonnet group
        with ThreadPoolExecutor(max_workers=second.workers) as pool:
            redo += list(pool.map(again, send[1:]))
        for i, why, r in redo:
            results[i] = run_groups.mark(r, group, second.kw["model"], True, why,
                                         run_groups.first_reading_summary(results[i]))
        group_facts["sent_to_sonnet"] = len(redo)
        group_facts["sent_to_sonnet_because"] = dict(Counter(w for _, why, _ in redo for w in why))
    def dump(name):
        with (out_dir / name).open("w") as f:
            for r in results:
                f.write(json.dumps(r, default=str, ensure_ascii=False) + "\n")

    # audit M2: model output and the ledger are saved before any post-processing that could crash
    dump("records_before_duplicates.jsonl")
    entry = budget.append_entry(run_id, book.usages(), note=(note or msg) + (f" (resumed: {len(done)} explanations "
                                f"read before)" if done else ""), started_at=started, n_records=len(reps), estimate_usd=est)
    budget.release(run_id)

    results, ships = finish_batch(records, results, prior_history=prior_history, relation_suggestions=relation_suggestions)
    counts = write_outputs(out_dir, run_id, run_name, records, results, ships, kw, prior_history=prior_history,
                           relation_suggestions=relation_suggestions)
    csv_export = counts.pop("csv_export", None)    # task 49 (F02): recorded, never fails the run
    (out_dir / "run_info.json").write_text(json.dumps({"run_id": run_id, "n_records": len(records), "n_explanations": len(all_reps),
                                                       "n_shipments": len(ships), "ledger_entry": entry,
                                                       "csv_export": csv_export,
                                                       "run_record": run_record(kw), "versions": versions(),
                                                       "model_settings": kw, "counts": counts,
                                                       **({"group": group_facts} if group_facts else {}),
                                                       **({"resumed": {"read_before": len(done), "read_now": len(reps)}}
                                                          if checkpoint is not None else {}),
                                                       **({"budget_stop": guard.facts()} if guard is not None else {})},
                                                      default=str, indent=1))
    assert_counts(counts, run_id)                # task 30 section 9 (b): a missing record fails the run
    return run_id, results
