"""Task L1: the optional local backend (synthetic examples only; no server is started, httpx is mocked)."""

from __future__ import annotations

import json

import httpx
import pytest

from freight_lineitems import budget, llm_client
from freight_lineitems.local_backend import (LocalBackendError, LocalClient, to_message, to_ollama_messages,
                                             to_ollama_tools)

TOOLS = [{"name": "calculate", "description": "Add numbers.", "input_schema": {"type": "object",
                                                                             "properties": {"expression": {"type": "string"}}}}]


def _client(handler) -> LocalClient:
    c = LocalClient("toy:1b")
    c.http = httpx.Client(base_url=c.url, transport=httpx.MockTransport(handler))
    return c


def test_messages_translate_tool_use_and_results_in_order():
    msgs = [{"role": "user", "content": [{"type": "text", "text": "Read: FUEL $10.00"}]},
            {"role": "assistant", "content": [{"type": "text", "text": "checking"},
                                              {"type": "tool_use", "id": "t1", "name": "calculate", "input": {"expression": "1+2"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{\"value\": \"3\"}"}]}]
    out = to_ollama_messages([{"type": "text", "text": "SYS"}], msgs)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool"]
    assert out[0]["content"] == "SYS"
    assert out[2]["tool_calls"][0]["function"] == {"name": "calculate", "arguments": {"expression": "1+2"}}
    assert out[3] == {"role": "tool", "content": "{\"value\": \"3\"}", "tool_name": "calculate", "tool_call_id": "t1"}


def test_tools_translate_to_functions():
    t = to_ollama_tools(TOOLS)[0]
    assert t["type"] == "function" and t["function"]["name"] == "calculate"
    assert t["function"]["parameters"]["properties"]["expression"]["type"] == "string"


def test_answer_with_tool_call_becomes_tool_use():
    m = to_message({"message": {"content": "", "tool_calls": [{"function": {"name": "calculate",
                                                                            "arguments": {"expression": "2*3"}}}]},
                    "done_reason": "stop", "prompt_eval_count": 50, "eval_count": 9}, "toy:1b")
    assert m.stop_reason == "tool_use" and m.model == "local:toy:1b"
    (b,) = m.content
    assert b.type == "tool_use" and b.name == "calculate" and b.input == {"expression": "2*3"}
    assert (m.usage.input_tokens, m.usage.output_tokens) == (50, 9)


def test_string_arguments_parsed_and_bad_ones_kept_visible():
    ok = to_message({"message": {"tool_calls": [{"function": {"name": "x", "arguments": "{\"a\": 1}"}}]}}, "m")
    assert ok.content[0].input == {"a": 1}
    bad = to_message({"message": {"tool_calls": [{"function": {"name": "x", "arguments": "{oops"}}]}}, "m")
    assert bad.content[0].input == {"_unparsed_arguments": "{oops"}


def test_text_only_and_truncated_answers():
    assert to_message({"message": {"content": "hello"}, "done_reason": "stop"}, "m").stop_reason == "end_turn"
    assert to_message({"message": {"content": "{\"partial"}, "done_reason": "length"}, "m").stop_reason == "max_tokens"


def test_tools_mode_sends_tools_and_ignores_anthropic_options():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json={"message": {"content": "done"}, "done_reason": "stop"})
    c = _client(handler)
    c.output = "tools"                                       # diagnostic mode
    r = c.messages.create(system=[{"type": "text", "text": "S", "cache_control": {"type": "ephemeral"}}], tools=TOOLS,
                          messages=[{"role": "user", "content": [{"type": "text", "text": "hi"}]}], max_tokens=123,
                          model="claude-x", thinking={"type": "between_tools"}, output_config={"effort": "medium"},
                          cache_control={"type": "ephemeral"})
    assert r.content[0].text == "done"
    assert seen["model"] == "toy:1b" and seen["think"] is False and seen["options"]["num_predict"] == 123
    assert seen["tools"][0]["function"]["name"] == "calculate"


def test_server_error_is_an_api_error():
    c = _client(lambda req: httpx.Response(500, text="model failed to parse tool call"))
    with pytest.raises(LocalBackendError) as e:
        c.messages.create(messages=[{"role": "user", "content": "hi"}])
    assert "HTTP 500" in str(e.value)
    import anthropic
    assert isinstance(e.value, anthropic.APIError)


def test_switch_and_zero_price(monkeypatch):
    monkeypatch.setenv("FL_LLM_BACKEND", "ollama")
    monkeypatch.setenv("FL_LOCAL_MODEL", "toy:1b")
    monkeypatch.setenv("FL_LOCAL_PREFLIGHT", "0")          # no network in tests
    assert isinstance(llm_client.client(), LocalClient)
    assert llm_client.request_kwargs()["model"] == "local:toy:1b"
    assert budget.cost_usd({"model": "local:toy:1b", "input": 10**6, "output": 10**6}) == 0.0
    monkeypatch.setenv("FL_LLM_BACKEND", "nonsense")
    with pytest.raises(ValueError):
        llm_client.client()


def test_unknown_cloud_model_still_raises():
    with pytest.raises(KeyError):
        budget.cost_usd({"model": "claude-unknown", "input": 1})


# ------------------------------------------------------------------ task L1b

@pytest.mark.parametrize("url", ["http://localhost:11434", "http://127.0.0.1:11434", "http://127.0.0.2:11434",
                                 "http://0.0.0.0:11434", "http://[::1]:11434", "http://198.51.100.140:11434",
                                 "http://198.51.100.4:11434"])
def test_laptop_and_main_network_urls_are_refused(url):
    with pytest.raises(SystemExit):
        LocalClient("toy:1b", url=url)


def test_gpu_machine_url_is_accepted_and_is_the_default():
    assert LocalClient("toy:1b").url == "http://192.0.2.2:11434"
    assert LocalClient("toy:1b", url="http://192.0.2.2:11434").url == "http://192.0.2.2:11434"


def test_env_refuses_loopback(monkeypatch):
    monkeypatch.setenv("FL_LOCAL_MODEL", "toy:1b")
    monkeypatch.setenv("FL_LOCAL_URL", "http://127.0.0.1:11434")
    with pytest.raises(SystemExit):
        LocalClient.from_env()


def test_tools_mode_sends_no_format_and_knobs_reach_the_request(tmp_path):
    seen = []

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"message": {"content": "ok"}, "done_reason": "stop"})
    c = _client(handler)
    c.output = "tools"                                       # diagnostic mode only (task L5)
    c.messages.create(system="S", messages=[{"role": "user", "content": "hi"}], tools=TOOLS)
    b = seen[-1]
    assert b["think"] is False and "temperature" not in b["options"] and "format" not in b
    c.think, c.temperature, c.raw_log = True, 0.0, str(tmp_path / "raw.jsonl")
    m = c.messages.create(system="S", messages=[{"role": "user", "content": "hi"}], tools=TOOLS)
    b = seen[-1]
    assert b["think"] is True and b["options"]["temperature"] == 0.0
    row = json.loads((tmp_path / "raw.jsonl").read_text())
    assert row["message_id"] == m.id == m._request_id and row["answer"]["message"]["content"] == "ok"


def test_schema_output_sends_no_tools_and_turns_json_into_a_tool_call():
    """Task L5 section 3.8: no `tools` field; the system message carries FORMAT_NOTE and the generated tool
    description; the reply is constrained by `format` and parsed by our code."""
    from freight_lineitems.local_backend import FORMAT_NOTE, tool_catalog
    seen = []
    reply = json.dumps({"name": "calculate", "arguments": {"expression": "1+2"}})

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"message": {"content": reply}, "done_reason": "stop"})
    c = _client(handler)
    m = c.messages.create(system="S", messages=[{"role": "user", "content": "hi"}], tools=TOOLS)
    b = seen[-1]
    assert "tools" not in b
    assert b["format"]["anyOf"][0]["properties"]["name"]["enum"] == ["calculate"]
    assert b["format"]["anyOf"][0]["properties"]["arguments"] == TOOLS[0]["input_schema"]
    assert b["messages"][0]["content"] == "S\n\n" + FORMAT_NOTE + "\n\n" + tool_catalog(TOOLS)
    assert m.stop_reason == "tool_use" and m.content[0].input == {"expression": "1+2"}


def test_tool_catalog_is_generated_from_tools_py_with_every_full_schema():
    from freight_lineitems import tools as T
    from freight_lineitems.local_backend import tool_catalog
    cat = tool_catalog(T.TOOLS)
    assert tool_catalog(T.TOOLS) is cat                      # generated once, reused
    for t in T.TOOLS:
        assert f"## Tool: {t['name']}\n{t['description']}\nArguments (JSON schema):\n" in cat
        assert json.dumps(t["input_schema"], ensure_ascii=False) in cat     # the complete schema, unabridged


def test_schema_history_is_our_own_text_encoding():
    from freight_lineitems.local_backend import to_schema_messages
    msgs = [{"role": "user", "content": [{"type": "text", "text": "Read: FUEL $10.00"}]},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "calculate", "input": {"expression": "1+2"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{\"value\": \"3\"}"}]},
            {"role": "user", "content": [{"type": "text", "text": "nudge"}]}]
    out = to_schema_messages("SYS", msgs)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "user", "user"]
    assert json.loads(out[2]["content"]) == {"name": "calculate", "arguments": {"expression": "1+2"}}
    assert out[3]["content"] == "Result of calculate:\n{\"value\": \"3\"}"
    assert all("tool_calls" not in m and m["role"] != "tool" for m in out)


def test_screening_goes_through_the_same_schema_path():
    """Both callers are covered: screen.screen sends SCREEN_TOOLS through the same backend path."""
    from freight_lineitems import screen
    from freight_lineitems.budget import UsageBook
    from freight_lineitems.local_backend import tool_catalog
    seen = []
    reply = json.dumps({"name": "submit_screen_result", "arguments": {"addressed_to_system": False, "quote": None, "kind": "none"}})

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"message": {"content": reply}, "done_reason": "stop", "prompt_eval_count": 5, "eval_count": 5})
    res = screen.screen("FUEL $10.00", _client(handler), {"model": "local:toy:1b", "max_tokens": 100}, UsageBook())
    b = seen[0]
    assert "tools" not in b and b["format"]["anyOf"][0]["properties"]["name"]["enum"] == ["submit_screen_result"]
    assert tool_catalog(screen.SCREEN_TOOLS) in b["messages"][0]["content"]
    assert res["result"] == {"addressed_to_system": False, "quote": None, "kind": "none"} and res["error"] is None


def test_reading_agent_goes_through_the_same_schema_path():
    from freight_lineitems import tools as T
    from freight_lineitems.local_backend import tool_catalog
    seen = []

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"message": {"content": "{}"}, "done_reason": "stop"})
    c = _client(handler)
    c.messages.create(system=[{"type": "text", "text": "SKILL"}], tools=T.TOOLS,
                      messages=[{"role": "user", "content": [{"type": "text", "text": "record"}]}])
    b = seen[0]
    assert "tools" not in b and {x["properties"]["name"]["enum"][0] for x in b["format"]["anyOf"]} == {t["name"] for t in T.TOOLS}
    assert b["messages"][0]["content"].endswith(tool_catalog(T.TOOLS))


def test_schema_output_leaves_non_envelope_text_visible():
    from freight_lineitems.local_backend import envelope_to_tool_calls
    d = {"message": {"content": "{\"x\": 1}"}}
    assert envelope_to_tool_calls(d) == d
    d2 = {"message": {"content": "not json"}}
    assert envelope_to_tool_calls(d2) == d2


# ------------------------------------------------------------------ task L5: product setting and preflight

def _server(version="0.40.19", probe='{"ok": true, "word": "alpha"}', status=200, seen=None):
    def handler(req):
        if seen is not None:
            seen.append((req.url.path, json.loads(req.content) if req.content else None))
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": version})
        return httpx.Response(status, json={"message": {"content": probe}, "done_reason": "stop"})
    return handler


def test_schema_is_the_default_output():
    assert LocalClient("toy:1b").output == "schema"


def test_preflight_passes_and_sends_a_plain_text_prompt_with_a_schema():
    seen = []
    c = _client(_server(seen=seen))
    res = c.preflight("0.40.19")
    assert res["probe"] == "schema-valid" and res["ollama_version"] == "0.40.19"
    path, body = seen[-1]
    assert path == "/api/chat" and body["format"]["required"] == ["ok", "word"]
    assert "Do not answer in JSON" in body["messages"][0]["content"]


@pytest.mark.parametrize("version", ["0.40.16", "0.39.9", "0.40.19-rc1"])
def test_preflight_refuses_an_old_or_pre_release_server(version):
    with pytest.raises(SystemExit, match="older than the locked minimum|pre-release"):
        _client(_server(version=version)).preflight("0.40.19")


def test_newer_server_is_accepted():
    assert _client(_server(version="0.41.2")).preflight("0.40.19")["probe"] == "schema-valid"


@pytest.mark.parametrize("probe", ["The weather is sunny today.", '{"ok": true}', '{"ok": "yes", "word": "alpha"}',
                                   '{"ok": true, "word": "gamma"}', '{"ok": true, "word": "alpha", "x": 1}'])
def test_preflight_exits_when_the_reply_breaks_the_schema(probe):
    with pytest.raises(SystemExit, match="constrained output does not hold"):
        _client(_server(probe=probe)).preflight("0.40.19")


def test_preflight_exits_on_http_error_and_unreachable_server():
    with pytest.raises(SystemExit, match="HTTP 500"):
        _client(_server(status=500)).preflight("0.40.19")

    def down(req):
        raise httpx.ConnectError("refused")
    with pytest.raises(SystemExit, match="unreachable"):
        _client(down).preflight("0.40.19")


def test_tools_mode_checks_the_version_but_skips_the_probe():
    seen = []
    c = _client(_server(seen=seen))
    c.output = "tools"
    assert "skipped" in c.preflight("0.40.19")["probe"] and [p for p, _ in seen] == ["/api/version"]


def test_from_env_runs_the_preflight_and_reads_the_model_config(monkeypatch, tmp_path):
    from freight_lineitems import local_backend as LB
    cfg = tmp_path / "local_models.yaml"
    cfg.write_text('min_ollama_version: "0.40.19"\nmodels:\n  toy:1b: {think: true, temperature: 0, num_ctx: 16384}\n')
    monkeypatch.setattr(LB, "LOCAL_CONFIG", cfg)
    monkeypatch.setenv("FL_LOCAL_MODEL", "toy:1b")
    for k in ("FL_LOCAL_THINK", "FL_LOCAL_TEMPERATURE", "FL_LOCAL_NUM_CTX", "FL_LOCAL_OUTPUT", "FL_LOCAL_PREFLIGHT"):
        monkeypatch.delenv(k, raising=False)
    calls = []
    orig = LB.LocalClient.__init__

    def init(self, *a, **kw):
        orig(self, *a, **kw)
        self.http = httpx.Client(base_url=self.url, transport=httpx.MockTransport(_server(version="0.40.16", seen=calls)))
    monkeypatch.setattr(LB.LocalClient, "__init__", init)
    with pytest.raises(SystemExit):              # the old server is refused before any record is read
        LB.LocalClient.from_env()
    monkeypatch.setenv("FL_LOCAL_PREFLIGHT", "0")
    c = LB.LocalClient.from_env()
    assert (c.think, c.temperature, c.num_ctx, c.output) == (True, 0.0, 16384, "schema")
    monkeypatch.setenv("FL_LOCAL_THINK", "0")
    assert LB.LocalClient.from_env().think is False   # an experiment override


def test_preflight_gives_thinking_room_and_names_a_cut_reply():
    """L5 smoke setting B: with think true the reasoning counts against num_predict; 256 tokens cut the probe JSON."""
    from freight_lineitems.local_backend import LocalPreflightError
    seen = []
    c = LocalClient("toy:1b", think=True)
    c.http = httpx.Client(base_url=c.url, transport=httpx.MockTransport(_server(seen=seen)))
    c.preflight("0.40.19")
    assert [b for _p, b in seen if b and "format" in b][0]["options"]["num_predict"] == 4096

    def cut(req):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.19"})
        return httpx.Response(200, json={"message": {"content": '{"ok": true, "word": "be'}, "done_reason": "length"})
    c = LocalClient("toy:1b")
    c.http = httpx.Client(base_url=c.url, transport=httpx.MockTransport(cut))
    with pytest.raises(LocalPreflightError, match="token budget"):
        c.preflight("0.40.19")
