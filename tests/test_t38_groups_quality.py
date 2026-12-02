"""Task 38 (audit of 32bc9b9, section 2.4): tests for the three groups of the test-split run that catch regressions
the task-37 tests let through.

- T-10: the real `run_groups.sonnet_reader` is called (only the Anthropic client construction is replaced), and the
  request fields it sends are compared with a run without a group, `model` included. The hybrid group runs with
  screening on and the production skill layout (config/model.yaml), and the claim sent on to Sonnet is requested with
  the Sonnet model name of config/model.yaml for both the screening call and the reading call.
- T-11: every attention/return code of config/rules.yaml has the review type written out in an independent table;
  each of the local reader's failures (refusal, truncated output, no submission, submission failing the checks)
  sends the claim on to Sonnet.
- T-15: an empty locked digest refuses the run.

Synthetic explanations and fake models only: no API call, no local server, no data/, the budget ledger untouched."""

import json
import threading

import anthropic
import httpx
import pytest
import yaml

from freight_lineitems import budget, llm_client, local_backend, pipeline, run_groups, screen, skilltext
from freight_lineitems.config import CONFIG_DIR, FLAG_TYPES, RULES
from freight_lineitems.run_groups import Reader

from helpers import L, N, S
from test_failures_e2e import BAD_ID, LIFT, MARK, OK_OTHER, OK_SAME, READINGS, _records

LOCAL = local_backend.MODEL_PREFIX + run_groups.LOCAL_MODEL
CONFIG_MODEL = yaml.safe_load((CONFIG_DIR / "model.yaml").read_text())["model"]   # the Sonnet model name


def _msg(content, stop, model):
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": model, "content": content,
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}})


def _kind(kw: dict) -> str:
    return "screen" if [t["name"] for t in kw.get("tools") or []] == ["submit_screen_result"] else "read"


class Recorder:
    """A fake model that keeps every request it is sent, EVERY field included (`model` too). Requests are routed by
    the amount of the claim's text (MARK). `fail` maps a claim id to how its reading call fails on this model:
    error, refusal, truncated, never (no submission) or bad (every submission fails the checks). Screening calls
    always get a clean "not addressed to a system" answer."""

    def __init__(self, model: str, fail: dict | None = None):
        self.model, self.fail, self.messages, self.lock = model, fail or {}, self, threading.Lock()
        self.requests: dict[str, list[dict]] = {}

    def create(self, **kw):
        blob = json.dumps(kw.get("messages"), default=str)
        did = next(d for m, d in MARK.items() if m in blob)
        with self.lock:
            self.requests.setdefault(did, []).append(kw)
        if _kind(kw) == "screen":
            return _msg([{"type": "tool_use", "id": "ts", "name": "submit_screen_result",
                          "input": {"addressed_to_system": False, "quote": None, "kind": "none"}}], "tool_use", self.model)
        how = self.fail.get(did)
        if how == "error":
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "http://gpu.invalid/api/chat"))
        if how == "refusal":
            return _msg([{"type": "text", "text": "I cannot help with that."}], "refusal", self.model)
        if how == "truncated":
            return _msg([{"type": "text", "text": "Reading the text and"}], "max_tokens", self.model)
        if how == "never":
            return _msg([{"type": "text", "text": "Done."}], "end_turn", self.model)
        if '"tool_result"' in blob and how != "bad":
            return _msg([{"type": "text", "text": "Done."}], "end_turn", self.model)
        reading = READINGS[did]
        if how == "bad":                           # the evidence phrase is not in the text: every attempt fails
            reading = S([N("#1", codes=[LIFT], ev="NOT IN THE TEXT")], [L("#1", label="LIFTGATE")])
        return _msg([{"type": "tool_use", "id": "tu1", "name": "submit_line_items", "input": reading}],
                    "tool_use", self.model)

    def settings(self):
        return {"model": self.model}


@pytest.fixture
def batch(monkeypatch, tmp_path):
    """Run pipeline.run_batch on the three synthetic claims. Nothing about the model call is replaced except the
    clients: llm_client.anthropic_client hands out the next Sonnet recorder, so the REAL sonnet_reader and the REAL
    request_kwargs build every request field. Budget calls are stubbed; no FL_* behaviour variable is set unless a
    test sets it, so the layout and screening come from the config files."""
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: None)
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "read_ledger", lambda: [])
    for k in pipeline.BEHAVIOUR_ENV:
        monkeypatch.delenv(k, raising=False)
    made: list[Recorder] = []

    def make_anthropic():
        made.append(Recorder(CONFIG_MODEL))
        return made[-1]
    monkeypatch.setattr(llm_client, "anthropic_client", make_anthropic)

    def go(group=None, local=None):
        n0 = len(made)
        mk_l = (lambda: local) if local is not None else None
        run_id, _ = pipeline.run_batch(_records(), "t38group", 0.0, workers=2, group=group, make_local=mk_l)
        out = tmp_path / run_id
        recs = {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
        sonnet = made[n0:]
        assert len(sonnet) <= 1
        return recs, json.loads((out / "run_info.json").read_text()), (sonnet[0] if sonnet else None)
    return go


def _route(r):
    return r["process"]["model_route"]


# ------------------------------------------------------------------------------------------------------------ T-10
def test_t10_real_sonnet_reader_uses_the_request_fields_of_a_run_without_a_group(monkeypatch):
    """T-10: run_groups.sonnet_reader (the real one) builds its client with llm_client.anthropic_client and sends
    exactly llm_client.request_kwargs() of a run without a group, `model` included."""
    for k in pipeline.BEHAVIOUR_ENV:
        monkeypatch.delenv(k, raising=False)
    fake = Recorder(CONFIG_MODEL)
    monkeypatch.setattr(llm_client, "anthropic_client", lambda: fake)
    r = run_groups.sonnet_reader(3)
    assert r.name == "sonnet" and r.client is fake and r.workers == 3
    assert r.kw == llm_client.request_kwargs()
    assert r.kw["model"] == CONFIG_MODEL and r.facts["model"] == CONFIG_MODEL


def test_t10_sonnet_group_sends_every_field_a_run_without_a_group_sends(batch):
    """T-10: with the production layout and screening of the config files, the sonnet group (real sonnet_reader)
    sends, claim by claim and call by call, exactly the requests of a run without a group: every field, `model`
    included, and the model-level fields equal llm_client.request_kwargs()."""
    plain_recs, plain_info, plain = batch(None)
    recs, info, grouped = batch("sonnet")
    assert set(grouped.requests) == {BAD_ID, OK_SAME, OK_OTHER}
    assert grouped.requests == plain.requests
    kw = llm_client.request_kwargs()
    for reqs in grouped.requests.values():
        for q in reqs:
            assert q["model"] == CONFIG_MODEL
            if _kind(q) == "read":
                assert {k: q[k] for k in kw} == kw
            else:                                   # screening: the same fields, its own max_tokens (screen.py)
                assert {k: q[k] for k in kw if k != "max_tokens"} == {k: v for k, v in kw.items() if k != "max_tokens"}
    assert info["model_settings"] == plain_info["model_settings"] == kw
    for d, r in recs.items():
        assert r["facts"]["reading"] == plain_recs[d]["facts"]["reading"]
        assert r["judgment"]["flags"] == plain_recs[d]["judgment"]["flags"]
        assert _route(r)["reading_model"] == CONFIG_MODEL


def test_t10_hybrid_with_screening_and_production_layout_asks_sonnet_by_its_config_name(batch, monkeypatch):
    """T-10: hybrid group, screening on (screen.enabled() true), production skill layout (config/model.yaml
    skill_layout). The claim the local model could not read is sent on to Sonnet, and BOTH its screening call and
    its reading call carry the Sonnet model name of config/model.yaml (not the local model's), with the same
    requests the sonnet group sends for it."""
    monkeypatch.setenv("FL_SCREENING", "on")
    assert screen.enabled() is True
    lay = yaml.safe_load((CONFIG_DIR / "model.yaml").read_text())["skill_layout"]
    assert skilltext.layout() == lay == "routed"
    s_only = batch("sonnet")[2].requests[BAD_ID]
    local = Recorder(LOCAL, {BAD_ID: "error"})
    recs, info, sonnet = batch("hybrid", local=local)
    assert set(sonnet.requests) == {BAD_ID}
    sent = sonnet.requests[BAD_ID]
    assert {_kind(q) for q in sent} == {"screen", "read"}
    assert [q["model"] for q in sent] == [CONFIG_MODEL] * len(sent)
    assert sent == s_only                           # every field of every call, model included
    # the local model saw every claim (screening and reading), always under its own name
    assert set(local.requests) == {BAD_ID, OK_SAME, OK_OTHER}
    assert {q["model"] for qs in local.requests.values() for q in qs} == {LOCAL}
    assert {_kind(q) for q in local.requests[OK_SAME]} == {"screen", "read"}
    bad = _route(recs[BAD_ID])
    assert bad["reading_model"] == CONFIG_MODEL and bad["sent_to_sonnet"] is True
    assert recs[BAD_ID]["process"]["routing"]["layout"] == "routed"
    assert recs[BAD_ID]["process"].get("screening") is not None
    assert info["group"]["sent_on_to"]["model"] == CONFIG_MODEL and info["group"]["first"]["model"] == LOCAL


# ------------------------------------------------------------------------------------------------------------ T-11
# Derived once from config/rules.yaml (attention/return codes) and config/flag_types.yaml on 2026-11-28, then written
# out by hand. Any code added, removed or retyped makes the test fail; update this table only on purpose.
EXPECTED_REVIEW_TYPES = {
    "REC.TEXT.EMPTY": "NO_READING",
    "REC.TEXT.NUMBERS_ONLY": "MISSING",
    "REC.TEXT.NO_NUMBER": "MISSING",
    "REC.TEXT.INJECTION_SUSPECT": "SUSPECTED_MALICIOUS",
    "REC.TEXT.SCREEN_ADDRESSED_TO_SYSTEM": "SUSPECTED_MALICIOUS",
    "RUN.SCREEN.FAILED": "SUSPECTED_MALICIOUS",
    "REC.TEXT.REDACTION_ALTERED_DIGITS": "INCONSISTENT",
    "NUM.JUDGMENT.EXCLUSION_BASIS_UNLISTED": "MISSING",
    "NUM.JUDGMENT.SPACE_MERGED_IN_CLAIM": "TWO_READINGS",
    "NUM.SPACE.UNDECIDED": "TWO_READINGS",              # task 43
    "NUM.SPACE.NOT_CLASSIFIED": "TWO_READINGS",         # task 43
    "NUM.SPACE.READING_DISAGREES": "TWO_READINGS",      # task 43
    "NUM.JUDGMENT.CREDIT_MARK_NOT_CREDIT": "INCONSISTENT",
    "NUM.JUDGMENT.CREDIT_MINUS_UNCLEAR": "TWO_READINGS",
    "ITEM.ARITH.QTY_RATE_NO_RESULT": "TWO_READINGS",
    "ITEM.CODE.OTHER": "MISSING",
    "ITEM.CODE.MAPPING_UNCONFIRMED": "TWO_READINGS", "ITEM.CODE.OUTSIDE_EXAMPLES": "TWO_READINGS",   # task 53
    "ITEM.AMOUNT.MISSING": "MISSING",
    "ITEM.AMOUNT.LEADING_DOT_COUNTED": "TWO_READINGS",
    "ITEM.AMOUNT.UNNAMED": "MISSING",
    "ITEM.TAX.NO_AMOUNT": "MISSING",
    "ITEM.ARITH.RELATION_FAILS": "INCONSISTENT",
    "CLAIM.NOTHING_COUNTED": "MISSING",
    "CLAIM.EARLIER_CLAIM_MENTIONED": "TWO_READINGS",
    "CLAIM.ATTEMPT.STATUS_CHANGED": "MODEL_UNSURE",
    "CLAIM.RECON.TOTAL_MISMATCH": "INCONSISTENT",
    "SHIP.COPY.SAME_OR_NO_PK": "MISSING",
    "SHIP.ROLLUP.SUPERSEDED_SAME_CHARGE": "TWO_READINGS",
    "SHIP.ROLLUP.SAME_AMOUNT_EARLIER": "TWO_READINGS",
    "SHIP.ROLLUP.SAME_CHARGE_ADDED": "TWO_READINGS", "SHIP.ROLLUP.SUSPECTED_DUPLICATE": "TWO_READINGS",   # task 40
    "SHIP.ROLLUP.RATIO_SUPERSEDED": "TWO_READINGS",
    "SHIP.ROLLUP.RATIO_FOR_REVIEW": "TWO_READINGS",
    "SHIP.ROLLUP.BALANCE_DUE_UNRESOLVED": "TWO_READINGS",
    "SHIP.ROLLUP.BALANCE_DUE_READING_DIFFERS": "INCONSISTENT",
    "SHIP.ROLLUP.TAX_PARTLY_ORPHANED": "MISSING",
    "SHIP.ROLLUP.RELATION_UNDECIDED": "TWO_READINGS",
    "SHIP.ROLLUP.INCOMPLETE": "NO_READING",
    "SHIP.HISTORY.REPEATED_EXPLANATION": "TWO_READINGS",
    "SHIP.HISTORY.REPLACES_EARLIER_EXPORT": "TWO_READINGS",
    "SHIP.HISTORY.SAME_CHARGE_EARLIER_EXPORT": "TWO_READINGS",
    "SHIP.HISTORY.REPLACEMENT_WITHOUT_EARLIER": "MISSING",
    "SHIP.ROLLUP.ECHO_OF_HISTORY_AMOUNT": "TWO_READINGS",
    "SHIP.ROLLUP.ORDER_TIED": "TWO_READINGS",
    "RUN.AGENT.UNCERTAINTY_REPORTED": "MODEL_UNSURE",
    "RUN.SUBMIT.FAILED_CHECKS": "NO_READING",
    "RUN.SUBMIT.NONE": "NO_READING",
    "RUN.MODEL.REFUSAL": "NO_READING",
    "RUN.MODEL.ERROR": "NO_READING",
    "RUN.MODEL.TRUNCATED": "NO_READING",
    "RUN.AGENT.UNCERTAINTY_OVER_LIMIT": "MODEL_UNSURE",
}


def test_t11_every_attention_or_return_code_has_the_review_type_of_the_table():
    """T-11: an independent 45-row table pins the review type of every attention/return code. A swapped type (e.g.
    RUN.MODEL.REFUSAL and CLAIM.EARLIER_CLAIM_MENTIONED, which would stop a refusal from going on to Sonnet), an
    added or a removed code fails here, both in the config files and in what flag_types.review_fields gives."""
    from freight_lineitems import flag_types
    from freight_lineitems.checks import diag
    assert len(EXPECTED_REVIEW_TYPES) == 52   # task 40: two codes added; task 43: three NUM.SPACE.* codes; task 53: two ITEM.CODE.* codes
    sent = {c for c, v in RULES["flags"].items() if v["severity"] in ("attention", "return")}
    assert sent == set(EXPECTED_REVIEW_TYPES)
    assert {c: v["type"] for c, v in FLAG_TYPES["codes"].items()} == EXPECTED_REVIEW_TYPES
    for code, rtype in EXPECTED_REVIEW_TYPES.items():
        sev = RULES["flags"][code]["severity"]
        got = flag_types.review_fields(code, sev, [diag(code, "run", {}, "1")])
        assert got["review_type"] == rtype, code


def test_t11_the_codes_that_send_a_hybrid_claim_on_are_exactly_the_no_reading_and_model_unsure_ones():
    """T-11: the review types that send a hybrid claim on to Sonnet, and hence the codes, by name."""
    assert set(run_groups.ESCALATE_TYPES) == {"MODEL_UNSURE", "NO_READING"}
    on = sorted(c for c, t in EXPECTED_REVIEW_TYPES.items() if t in run_groups.ESCALATE_TYPES)
    assert on == sorted(["REC.TEXT.EMPTY", "SHIP.ROLLUP.INCOMPLETE", "RUN.SUBMIT.FAILED_CHECKS", "RUN.SUBMIT.NONE",
                         "RUN.MODEL.REFUSAL", "RUN.MODEL.ERROR", "RUN.MODEL.TRUNCATED", "CLAIM.ATTEMPT.STATUS_CHANGED",
                         "RUN.AGENT.UNCERTAINTY_REPORTED", "RUN.AGENT.UNCERTAINTY_OVER_LIMIT"])


@pytest.fixture
def hybrid(monkeypatch, tmp_path):
    """The hybrid group driven with fakes, as in tests/test_run_groups.py (screening off, single layout), but the
    Sonnet recorder keeps every field."""
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: None)
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "read_ledger", lambda: [])
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    for k in pipeline.BEHAVIOUR_ENV[4:]:
        monkeypatch.delenv(k, raising=False)
    kw = {"model": CONFIG_MODEL, "max_tokens": 200}

    def go(local):
        sonnet = Recorder(CONFIG_MODEL)
        run_id, _ = pipeline.run_batch(_records(), "t38hyb", 0.0, workers=2, group="hybrid", make_local=lambda: local,
                                       make_sonnet=lambda w: Reader("sonnet", sonnet, kw, w, {"model": CONFIG_MODEL}))
        out = tmp_path / run_id
        recs = {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
        return recs, json.loads((out / "run_info.json").read_text()), sonnet
    return go


@pytest.mark.parametrize("how, code", [("refusal", "RUN.MODEL.REFUSAL"), ("truncated", "RUN.MODEL.TRUNCATED"),
                                       ("never", "RUN.SUBMIT.NONE"), ("bad", "RUN.SUBMIT.FAILED_CHECKS")])
def test_t11_every_local_failure_is_sent_on_to_sonnet(hybrid, how, code):
    """T-11: each way the local reader can fail (model refusal, truncated output, no submission, a submission that
    fails the checks) sends the claim on to Sonnet, names the No reading code as the reason, and Sonnet's reading
    replaces the local one; the other claims keep the local reading."""
    recs, info, sonnet = hybrid(Recorder(LOCAL, {BAD_ID: how}))
    bad = _route(recs[BAD_ID])
    assert bad["sent_to_sonnet"] is True and bad["reading_model"] == CONFIG_MODEL
    assert f"NO_READING:{code}" in bad["sent_to_sonnet_because"]
    assert code in bad["local_first_reading"]["flags"]
    assert recs[BAD_ID]["facts"]["parse_status"] == "PASSED_CHECKS" and recs[BAD_ID]["facts"]["reading"] is not None
    assert code not in {f["code"] for f in recs[BAD_ID]["judgment"]["flags"]}
    assert set(sonnet.requests) == {BAD_ID}
    assert all(q["model"] == CONFIG_MODEL for q in sonnet.requests[BAD_ID])
    for d in (OK_SAME, OK_OTHER):
        assert _route(recs[d])["reading_model"] == LOCAL and _route(recs[d])["sent_to_sonnet"] is False
    assert info["group"]["sent_to_sonnet"] == 1


# ------------------------------------------------------------------------------------------------------------ T-15
class _TagsClient:
    """The two attributes check_digest reads, and /api/tags listing the model with `digest`."""

    def __init__(self, digest):
        self.model, self.url = run_groups.LOCAL_MODEL, "http://gpu.invalid:11434"
        tags = {"models": [{"name": run_groups.LOCAL_MODEL, "digest": digest}]}
        self.http = httpx.Client(base_url=self.url,
                                 transport=httpx.MockTransport(lambda req: httpx.Response(200, json=tags)))


@pytest.mark.parametrize("locked", ["", None])
def test_t15_an_empty_locked_digest_refuses_any_model(locked):
    """T-15: run_groups.check_digest with an empty locked digest in config refuses (LocalPreflightError), whatever
    digest the server lists; an empty lock must never mean "any model"."""
    with pytest.raises(local_backend.LocalPreflightError, match="refused"):
        run_groups.check_digest(_TagsClient("b37049369adf" + "0" * 52), locked or "")


def test_t15_an_empty_locked_digest_in_config_refuses_the_local_client(monkeypatch):
    """T-15: the same through local_client: the model's entry in config/local_models.yaml with digest '' refuses."""
    cfg = local_backend.local_config()
    entry = dict(cfg["models"][run_groups.LOCAL_MODEL], digest="")
    monkeypatch.setattr(run_groups, "local_entry", lambda: entry)

    def handler(req: httpx.Request):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.19"})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": run_groups.LOCAL_MODEL, "digest": "b37049369adf" + "0" * 52}]})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": '{"ok": true, "word": "alpha"}'},
                                         "done_reason": "stop"})
    with pytest.raises(local_backend.LocalPreflightError, match="digest"):
        run_groups.local_client(transport=httpx.MockTransport(handler))


def test_t15_the_locked_digest_still_passes():
    """T-15 control: the matching locked prefix is accepted, so the refusals above are about the empty lock."""
    assert run_groups.check_digest(_TagsClient("b37049369adf" + "0" * 52), "b37049369adf") == "b37049369adf"


@pytest.mark.parametrize("code, sent", [("NUM.SPACE.UNDECIDED", True), ("NUM.SPACE.NOT_CLASSIFIED", True),
                                        ("NUM.SPACE.READING_DISAGREES", False), ("NUM.PARSE.SPACE_MERGED", False)])
def test_t49_hybrid_sends_on_the_spaced_places_the_local_model_left_undecided_or_unclassified(code, sent):
    """Task 49 (owner and Claude, 2026-11-30; audit E-07): of the spaced-number step's flags, exactly undecided and not
    classified send a hybrid claim on to Sonnet (the local model was not sure); the others do not. The review type
    stays "Two readings" (config/flag_types.yaml)."""
    from freight_lineitems import flag_types
    from freight_lineitems.checks import diag
    sev = RULES["flags"][code]["severity"]
    flag = {"code": code, **flag_types.review_fields(code, sev, [diag(code, "run", {}, "1")])}
    want = [f"{flag['review_type']}:{code}"] if sent else []
    assert run_groups.escalation_reasons({"judgment": {"flags": [flag]}}) == want
    assert set(run_groups.ESCALATE_CODES) == {"NUM.SPACE.NOT_CLASSIFIED", "NUM.SPACE.UNDECIDED"}
