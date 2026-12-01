"""Task L5 (deviation L5-3): the gpt-oss harmony path (synthetic examples; httpx is mocked, no server)."""

from __future__ import annotations

import json

import httpx
import pytest

from freight_lineitems.local_backend import (FORMAT_NOTE, LocalBackendError, LocalClient, LocalPreflightError,
                                             envelope_schema, tool_catalog)
from freight_lineitems.local_harmony import (ANALYSIS_OPEN, FINAL_OPEN, HarmonyMessages, cut_reasoning, is_gpt_oss,
                                             parse_completion, render_prompt)

TOOLS = [{"name": "calculate", "description": "Add numbers.", "input_schema": {
    "type": "object", "additionalProperties": False, "required": ["expression"],
    "properties": {"expression": {"type": "string"}}}}]
GPT_OSS_SHOW = {"details": {"family": "gptoss", "families": ["gptoss"]}, "model_info": {"general.architecture": "gptoss"}}


def _server(answers, seen, show=GPT_OSS_SHOW, version="0.40.19"):
    """answers: list of /api/generate JSON answers, served in order. Every request body is recorded in `seen`."""
    it = iter(answers)

    def handler(req):
        path = req.url.path
        body = json.loads(req.content) if req.content else None
        seen.append((path, body))
        if path == "/api/show":
            return httpx.Response(200, json=show)
        if path == "/api/version":
            return httpx.Response(200, json={"version": version})
        if path == "/api/generate":
            return httpx.Response(200, json=next(it))
        return httpx.Response(404, json={"error": f"unexpected {path}"})
    return handler


def _client(handler, think=False, temperature=None) -> LocalClient:
    c = LocalClient("gpt-oss:20b", output="harmony", think=think, temperature=temperature, seed=11)
    c.http = httpx.Client(base_url=c.url, transport=httpx.MockTransport(handler))
    return c


def _reply(name="calculate", args=None):
    return json.dumps({"name": name, "arguments": args if args is not None else {"expression": "1+2"}})


def test_harmony_output_selects_the_harmony_path_and_others_keep_theirs():
    assert isinstance(LocalClient("gpt-oss:20b", output="harmony").messages, HarmonyMessages)
    assert not isinstance(LocalClient("gemma4:12b-it-qat").messages, HarmonyMessages)


def test_render_keeps_the_l1b_reasoning_level_and_uses_the_library_format():
    p = render_prompt("SYSTEM TEXT", [{"role": "user", "content": "record"}], think=False, today="2026-11-28")
    assert p.startswith("<|start|>system<|message|>") and "Current date: 2026-11-28" in p
    assert "Reasoning:" not in p              # L1b S1 (Ollama 0.40.16, think false) rendered no reasoning line
    assert "<|start|>developer<|message|># Instructions\n\nSYSTEM TEXT<|end|>" in p
    assert p.endswith("<|start|>user<|message|>record<|end|><|start|>assistant")
    assert "Reasoning: high" in render_prompt("S", [{"role": "user", "content": "x"}], think=True)


def test_two_calls_reasoning_free_then_answer_constrained_and_no_tools_or_chat():
    seen = []
    answers = [{"response": "Let me add the numbers.<|end|>", "done_reason": "stop", "prompt_eval_count": 50, "eval_count": 12},
               {"response": _reply(), "done_reason": "stop", "prompt_eval_count": 64, "eval_count": 9}]
    c = _client(_server(answers, seen), temperature=0.0)
    m = c.messages.create(system=[{"type": "text", "text": "SKILL"}], tools=TOOLS, max_tokens=100,
                          messages=[{"role": "user", "content": [{"type": "text", "text": "record"}]}])
    gens = [b for p, b in seen if p == "/api/generate"]
    assert [p for p, _ in seen] == ["/api/show", "/api/generate", "/api/generate"]      # never /api/chat
    r1, r2 = gens
    assert all(b["raw"] is True and "tools" not in b and "messages" not in b for b in gens)
    assert "format" not in r1 and r1["prompt"].endswith("<|start|>assistant" + ANALYSIS_OPEN)
    assert r1["options"]["num_predict"] == 100 and "<|end|>" in r1["options"]["stop"]
    assert r2["format"] == envelope_schema(TOOLS) and r2["prompt"].endswith(ANALYSIS_OPEN + "Let me add the numbers." + FINAL_OPEN)
    assert r2["options"]["num_predict"] == 88                                              # budget covers both calls
    assert all(b["options"]["seed"] == 11 and b["options"]["temperature"] == 0.0 for b in gens)
    assert ("SKILL\n\n" + FORMAT_NOTE + "\n\n" + tool_catalog(TOOLS)) in r1["prompt"]       # same text as schema mode
    assert m.stop_reason == "tool_use" and m.content[0].name == "calculate" and m.content[0].input == {"expression": "1+2"}
    assert m.usage.input_tokens == 50 and m.usage.output_tokens == 21


def test_history_is_rendered_as_final_channel_envelope_and_tool_result_text():
    seen = []
    answers = [{"response": "ok", "done_reason": "stop", "eval_count": 1}, {"response": _reply(), "done_reason": "stop", "eval_count": 1}]
    c = _client(_server(answers, seen))
    c.messages.create(tools=TOOLS, messages=[
        {"role": "user", "content": "record"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "calculate", "input": {"expression": "2+2"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "4"}]}])
    p = seen[1][1]["prompt"]
    assert '<|start|>assistant<|channel|>final<|message|>{"name": "calculate", "arguments": {"expression": "2+2"}}<|end|>' in p
    assert "<|start|>user<|message|>Result of calculate:\n4<|end|>" in p


def test_reasoning_truncated_by_the_budget_is_reported_as_max_tokens():
    seen = []
    c = _client(_server([{"response": "long thought", "done_reason": "length", "eval_count": 100}], seen))
    m = c.messages.create(tools=TOOLS, max_tokens=100, messages=[{"role": "user", "content": "record"}])
    assert m.stop_reason == "max_tokens" and m.content == []
    assert len([1 for p, _ in seen if p == "/api/generate"]) == 1


def test_http_500_is_an_api_error_and_other_families_are_refused():
    def bad(req):
        if req.url.path == "/api/show":
            return httpx.Response(200, json=GPT_OSS_SHOW)
        return httpx.Response(500, json={"error": "boom"})
    with pytest.raises(LocalBackendError, match="HTTP 500"):
        _client(bad).messages.create(tools=TOOLS, messages=[{"role": "user", "content": "x"}])
    seen = []
    c = _client(_server([], seen, show={"details": {"family": "gemma4", "families": ["gemma4"]}}))
    with pytest.raises(LocalBackendError, match="gpt-oss models only"):
        c.messages.create(tools=TOOLS, messages=[{"role": "user", "content": "x"}])
    assert [p for p, _ in seen] == ["/api/show"]


def test_raw_log_keeps_both_calls_and_the_reasoning(tmp_path):
    seen = []
    log = tmp_path / "raw.jsonl"
    answers = [{"response": "think", "done_reason": "stop", "eval_count": 1}, {"response": _reply(), "done_reason": "stop", "eval_count": 1}]
    c = _client(_server(answers, seen))
    c.raw_log = str(log)
    m = c.messages.create(tools=TOOLS, messages=[{"role": "user", "content": "x"}])
    row = json.loads(log.read_text())
    assert row["message_id"] == m.id and row["answer"]["message"] == {"content": _reply(), "thinking": "think"}
    assert len(row["answer"]["phases"]) == 2 and row["answer"]["reasoning_chars"] == 5 and row["format"] is True


def test_parse_and_cut_helpers():
    assert cut_reasoning("abc<|end|><|start|>assistant") == "abc" and cut_reasoning("abc") == "abc"
    assert parse_completion("thinking", '{"a": 1}') == ("thinking", '{"a": 1}')
    assert is_gpt_oss(GPT_OSS_SHOW) and not is_gpt_oss({"details": {"family": "gemma4"}})


def test_screening_and_reading_callers_go_through_the_harmony_path():
    from freight_lineitems import screen
    from freight_lineitems import tools as T
    from freight_lineitems.budget import UsageBook
    seen = []
    sr = json.dumps({"name": "submit_screen_result", "arguments": {"addressed_to_system": False, "quote": None, "kind": "none"}})
    answers = [{"response": "t", "done_reason": "stop", "eval_count": 1}, {"response": sr, "done_reason": "stop", "eval_count": 1},
               {"response": "t", "done_reason": "stop", "eval_count": 1}, {"response": "{}", "done_reason": "stop", "eval_count": 1}]
    c = _client(_server(answers, seen))
    res = screen.screen("FUEL $10.00", c, {"model": "local:gpt-oss:20b", "max_tokens": 100}, UsageBook())
    assert res["result"] == {"addressed_to_system": False, "quote": None, "kind": "none"} and res["error"] is None
    c.messages.create(system=[{"type": "text", "text": "SKILL"}], tools=T.TOOLS, messages=[{"role": "user", "content": "r"}])
    gens = [b for p, b in seen if p == "/api/generate"]
    assert tool_catalog(screen.SCREEN_TOOLS) in gens[0]["prompt"] and gens[1]["format"] == envelope_schema(screen.SCREEN_TOOLS)
    assert tool_catalog(T.TOOLS) in gens[2]["prompt"] and gens[3]["format"] == envelope_schema(T.TOOLS)


def test_preflight_runs_the_probe_on_the_harmony_path():
    seen = []
    ok = [{"response": "plain text asked", "done_reason": "stop", "eval_count": 3},
          {"response": '{"ok": true, "word": "beta"}', "done_reason": "stop", "eval_count": 3}]
    assert _client(_server(ok, seen)).preflight("0.40.19")["probe"] == "schema-valid (harmony path)"
    assert [p for p, _ in seen if p == "/api/generate"] and seen[-1][1]["format"]["required"] == ["ok", "word"]
    bad = [{"response": "x", "done_reason": "stop", "eval_count": 1}, {"response": '{"ok": 1}', "done_reason": "stop", "eval_count": 1}]
    with pytest.raises(LocalPreflightError, match="harmony path"):
        _client(_server(bad, [])).preflight("0.40.19")


def test_from_env_takes_harmony_from_the_model_config(monkeypatch, tmp_path):
    from freight_lineitems import local_backend
    cfg = tmp_path / "local_models.yaml"
    cfg.write_text('min_ollama_version: "0.40.19"\nmodels:\n  gpt-oss:20b: {output: harmony}\n')
    monkeypatch.setattr(local_backend, "LOCAL_CONFIG", cfg)
    monkeypatch.setenv("FL_LOCAL_MODEL", "gpt-oss:20b")
    monkeypatch.delenv("FL_LOCAL_OUTPUT", raising=False)
    assert local_backend.LocalClient.from_env().output == "harmony"
    monkeypatch.setenv("FL_LOCAL_MODEL", "gemma4:12b-it-qat")
    assert local_backend.LocalClient.from_env().output == "schema"
