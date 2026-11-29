"""Task 37 section 1: the three groups of the test-split run (run_groups.py, pipeline.run_batch(group=...)).

Synthetic explanations and fake models only: no API call, no local server, no real data, the budget ledger untouched.
- sonnet: the default path; every claim read by Sonnet and marked so.
- local: every claim read by the local model; the local client is built from code and config only (no FL_LOCAL_*).
- hybrid: a claim whose local result is Model unsure or No reading is read again by Sonnet with the same input as
  the sonnet group, and Sonnet's result replaces it; the others keep the local reading; each claim says why."""

import json
import threading

import anthropic
import httpx
import pytest

from freight_lineitems import budget, local_backend, pipeline, run_groups, screen
from freight_lineitems.run_groups import Reader

from test_failures_e2e import BAD_ID, MARK, OK_OTHER, OK_SAME, READINGS, _records

LOCAL = "local:" + run_groups.LOCAL_MODEL
SONNET = "claude-sonnet-5-5"


def _msg(content, stop, model):
    return anthropic.types.Message.model_validate({
        "id": "m", "type": "message", "role": "assistant", "model": model, "content": content,
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}})


class Fake:
    """A fake model. `fail` maps a claim id to how that claim fails on this model: error (no reading) or unsure (a
    reading plus report_uncertainty). Every request is kept, so a test can compare what two models were sent."""

    def __init__(self, model, fail=None):
        self.model, self.fail, self.messages, self.lock = model, fail or {}, self, threading.Lock()
        self.requests: dict[str, list] = {}

    def create(self, **kw):
        blob = json.dumps(kw.get("messages"), default=str)
        did = next(d for m, d in MARK.items() if m in blob)
        with self.lock:
            self.requests.setdefault(did, []).append({k: v for k, v in kw.items() if k != "model"})
        how = self.fail.get(did)
        if how == "error":
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "http://gpu.invalid/api/chat"))
        step = len(self.requests[did]) - (1 if how == "unsure" else 0)   # unsure: a doubt first, then the reading
        if step == 0:
            return _msg([{"type": "tool_use", "id": "tu0", "name": "report_uncertainty",
                          "input": {"target_path": "numbers/#1", "reason_type": "other", "note": "not sure"}}],
                        "tool_use", self.model)
        if step == 1:
            return _msg([{"type": "tool_use", "id": "tu1", "name": "submit_line_items", "input": READINGS[did]}],
                        "tool_use", self.model)
        return _msg([{"type": "text", "text": "Done."}], "end_turn", self.model)

    def settings(self):
        return {"model": self.model}


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(budget, "reserve", lambda run_id, est: (True, "synthetic test"))
    monkeypatch.setattr(budget, "append_entry", lambda *a, **k: None)
    monkeypatch.setattr(budget, "release", lambda *a, **k: None)
    monkeypatch.setattr(budget, "read_ledger", lambda: [])
    monkeypatch.setattr(screen, "enabled", lambda: False)
    monkeypatch.setenv("FL_SKILL_LAYOUT", "single")
    for k in pipeline.BEHAVIOUR_ENV[4:]:          # no FL_LLM_BACKEND / FL_LOCAL_*: the group alone decides
        monkeypatch.delenv(k, raising=False)
    kw = {"model": SONNET, "max_tokens": 200}

    def go(group, local=None, sonnet=None):
        local, sonnet = local or Fake(LOCAL), sonnet or Fake(SONNET)
        mk_l = lambda: local                                                                             # noqa: E731
        mk_s = lambda w: Reader("sonnet", sonnet, kw, w, {"model": SONNET})                              # noqa: E731
        run_id, _ = pipeline.run_batch(_records(), "t37group", 0.0, workers=2, group=group,
                                       make_local=mk_l, make_sonnet=mk_s)
        out = tmp_path / run_id
        recs = {r["record_id"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())}
        return recs, json.loads((out / "run_info.json").read_text()), local, sonnet
    return go


def _route(r):
    return r["process"]["model_route"]


def test_sonnet_group_reads_every_claim_with_sonnet(run):
    recs, info, local, sonnet = run("sonnet")
    assert {d: _route(r)["reading_model"] for d, r in recs.items()} == {d: SONNET for d in recs}
    assert not any(_route(r)["sent_to_sonnet"] for r in recs.values())
    assert local.requests == {} and set(sonnet.requests) == {BAD_ID, OK_SAME, OK_OTHER}
    assert info["group"]["group"] == "sonnet" and info["group"]["sent_on_to"] is None


def test_local_group_reads_every_claim_locally_and_keeps_a_failure(run):
    recs, info, local, sonnet = run("local", local=Fake(LOCAL, {BAD_ID: "error"}))
    assert {d: _route(r)["reading_model"] for d, r in recs.items()} == {d: LOCAL for d in recs}
    assert sonnet.requests == {}
    assert "RUN.MODEL.ERROR" in {f["code"] for f in recs[BAD_ID]["judgment"]["flags"]}
    assert info["group"]["first"]["model"] == LOCAL


@pytest.mark.parametrize("how, rtype", [("error", "NO_READING"), ("unsure", "MODEL_UNSURE")])
def test_hybrid_sends_no_reading_and_model_unsure_to_sonnet(run, how, rtype):
    recs, info, local, sonnet = run("hybrid", local=Fake(LOCAL, {BAD_ID: how}))
    bad = _route(recs[BAD_ID])
    assert bad["reading_model"] == SONNET and bad["sent_to_sonnet"] is True
    assert bad["sent_to_sonnet_because"] and all(w.startswith(rtype + ":") for w in bad["sent_to_sonnet_because"])
    assert bad["local_first_reading"]["model"] == LOCAL
    # Sonnet's whole result replaced the local one: the claim now has Sonnet's reading and no local flag
    assert not run_groups.escalation_reasons(recs[BAD_ID])
    assert recs[BAD_ID]["facts"]["reading"] is not None
    for d in (OK_SAME, OK_OTHER):                 # the others keep the local reading, and Sonnet never saw them
        assert _route(recs[d]) == {"group": "hybrid", "reading_model": LOCAL, "sent_to_sonnet": False,
                                   "sent_to_sonnet_because": []}
    assert set(sonnet.requests) == {BAD_ID}
    assert info["group"]["sent_to_sonnet"] == 1 and info["group"]["sent_on_to"]["model"] == SONNET


def test_hybrid_sends_sonnet_exactly_the_input_of_the_sonnet_group(run):
    s_only = run("sonnet")[3].requests[BAD_ID]
    hyb = run("hybrid", local=Fake(LOCAL, {BAD_ID: "error"}))[3].requests[BAD_ID]
    assert hyb == s_only                          # system prompt, tools, messages, every field but none extra


def test_hybrid_sends_nothing_when_the_local_model_reads_everything(run):
    recs, info, _, sonnet = run("hybrid")
    assert sonnet.requests == {} and info["group"]["sent_to_sonnet"] == 0
    assert all(_route(r)["reading_model"] == LOCAL for r in recs.values())


def test_unknown_group_is_refused():
    with pytest.raises(run_groups.GroupError):
        run_groups.readers("both", 2)


# ----------------------------------------------------------------------------------------------- local client from code
def _server(digest="b37049369adf" + "0" * 52, version="0.40.19", probe='{"ok": true, "word": "alpha"}'):
    def handler(req: httpx.Request):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": version})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": run_groups.LOCAL_MODEL, "digest": digest}]})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": probe}, "done_reason": "stop"})
    return httpx.MockTransport(handler)


def test_local_client_settings_come_from_code_and_config_not_the_environment(monkeypatch):
    for k, v in {"FL_LOCAL_URL": "http://198.51.100.9:11434", "FL_LOCAL_SEED": "11", "FL_LOCAL_TEMPERATURE": "0.9",
                 "FL_LOCAL_THINK": "1", "FL_LOCAL_NUM_CTX": "4096", "FL_LOCAL_TIMEOUT_S": "5",
                 "FL_LOCAL_MODEL": "other:1b", "FL_LOCAL_OUTPUT": "tools"}.items():
        monkeypatch.setenv(k, v)
    c = run_groups.local_client(transport=_server())
    entry = local_backend.local_config()["models"][run_groups.LOCAL_MODEL]
    assert c.settings() == {"model": run_groups.LOCAL_MODEL, "url": local_backend.DEFAULT_URL, "seed": 7,
                            "num_ctx": entry["num_ctx"], "output": "schema", "think": entry["think"],
                            "temperature": entry["temperature"]}
    assert c.digest == entry["digest"] and c.preflight_result["probe"] == "schema-valid"


def test_a_different_digest_refuses_the_run():
    with pytest.raises(local_backend.LocalPreflightError, match="digest"):
        run_groups.local_client(transport=_server(digest="ffffffffffff" + "0" * 52))


def test_an_old_server_refuses_the_run():
    with pytest.raises(local_backend.LocalPreflightError, match="older"):
        run_groups.local_client(transport=_server(version="0.40.16"))


def test_the_chosen_local_model_has_a_locked_entry():
    e = local_backend.local_config()["models"][run_groups.LOCAL_MODEL]
    assert e["digest"] and e["parallel"] >= 1


def test_the_sonnet_group_sends_what_a_run_without_a_group_sends(run, monkeypatch):
    """The default path is unchanged: same request fields, same requests per claim, same readings."""
    from freight_lineitems import llm_client
    assert llm_client.request_kwargs() == llm_client.request_kwargs_for("anthropic")
    plain = Fake(SONNET)
    monkeypatch.setattr(llm_client, "client", lambda: plain)
    monkeypatch.setattr(llm_client, "request_kwargs", lambda: {"model": SONNET, "max_tokens": 200})
    run_id, results = pipeline.run_batch(_records(), "t37plain", 0.0, workers=2)
    recs, _, _, grouped = run("sonnet")
    assert grouped.requests == plain.requests
    by_id = {r["record_id"]: r for r in results}
    for d, r in recs.items():
        assert r["facts"]["reading"] == by_id[d]["facts"]["reading"]
        assert r["judgment"]["flags"] == by_id[d]["judgment"]["flags"]
        assert "model_route" not in by_id[d]["process"]
