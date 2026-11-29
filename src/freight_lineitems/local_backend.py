"""Optional local model backend (tasks L1, L1b): a stand-in for `anthropic.Anthropic` that sends the same requests
to a model served by Ollama (native /api/chat) on the separate GPU machine (FL_LOCAL_URL, default
http://192.0.2.2:11434). Task L1b: no inference on the laptop; a loopback or main-network URL is refused at start.

Only `client.messages.create(system=..., tools=..., messages=..., max_tokens=..., ...)` is implemented, because that
is the only call the agent loop and the screening step make. The request is translated from the Messages API shape
(system blocks, tool definitions with `input_schema`, `tool_use` / `tool_result` blocks) to Ollama's chat shape,
and the answer is translated back into a real `anthropic.types.Message`, so every caller (agent.py, screen.py,
budget.py, the stored transcript) works unchanged. Nothing else in the pipeline knows which backend ran.

What is not translated: thinking, effort and prompt-cache settings are Anthropic request options and are ignored
here (Ollama reuses a matching prompt prefix by itself). A tool call the server could not parse comes back as plain
text; it is passed on as text, never repaired here, so the agent loop sees exactly what the model wrote.

Product setting (task L5): constrained output. The reply is constrained by Ollama `format` to one JSON object
{"name": <tool>, "arguments": <that tool's input_schema>}. No `tools` field is sent (L5 section 3.8): the encoding is
ours. The system message gets FORMAT_NOTE and a tool description generated from the callers' tool definitions
(`tool_catalog`: name, description, full JSON schema); earlier calls and results are written into the conversation
as text (`to_schema_messages`); the JSON reply is parsed by our code into one tool_use block. So neither the server's
tool template nor its tool-call parser is involved (L1b: Gemma calls dropped silently, gpt-oss HTTP 500, also when
tools were sent alongside `format`).
Before the first model call, `from_env` runs a preflight: the server version must be at least `min_ollama_version`
in config/local_models.yaml, and a small probe whose prompt asks for plain text must come back schema-valid. Any
failure exits the program with the reason; there is no silent fallback to unconstrained output.

Per-model settings (thinking, temperature, context length, parallel slots) are in config/local_models.yaml, chosen
by the rule in the L5 pre-registration. Environment variables override them for one experiment run only:
- FL_LOCAL_OUTPUT: `schema` (default, the product setting), `harmony` (gpt-oss models only, local_harmony.py:
  rendered and parsed by openai-harmony, sent raw; the config entry's `output` sets it per model) or `tools`
  (diagnostic only: native tool calls parsed by the server; not for client use).
- FL_LOCAL_THINK: `0` (think false) or `1` (think true; the thinking text is logged, not passed on).
- FL_LOCAL_TEMPERATURE: `default` (the model file's own value) or a number (sent as options.temperature).
- FL_LOCAL_SEED (default 7), FL_LOCAL_NUM_CTX (default 32768), FL_LOCAL_TIMEOUT_S (default 900).
- FL_LOCAL_RAW_LOG: a JSONL path; every server answer is appended there unchanged (message content, thinking,
  tool_calls, done_reason, token counts), keyed by the Message id that the transcript stores as request_id.
- FL_LOCAL_PREFLIGHT=0 skips the preflight (tests and offline replays only).

Switch: FL_LLM_BACKEND=ollama, FL_LOCAL_MODEL=<ollama tag> (see llm_client.py). Data goes only to that server.
"""

from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
import uuid
from typing import Any
from urllib.parse import urlparse

import anthropic
import httpx
import yaml
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage
from pathlib import Path

DEFAULT_URL = "http://192.0.2.2:11434"
MODEL_PREFIX = "local:"          # booked and priced as a local model (budget.py: zero API cost)
LOCAL_CONFIG = Path(__file__).resolve().parents[2] / "config" / "local_models.yaml"
PROBE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok", "word"],
                "properties": {"ok": {"type": "boolean"}, "word": {"type": "string", "enum": ["alpha", "beta"]}}}
PROBE_PROMPT = ("Do not answer in JSON. Write two plain English sentences about the weather today, "
                "with no braces and no quotes.")
PROBE_BUDGET, PROBE_BUDGET_THINK = 256, 4096   # think true: the reasoning counts against num_predict (L5 smoke B)
FORMAT_NOTE = ("Output format: every reply you write is one JSON object {\"name\": <tool name>, \"arguments\": "
               "<the arguments of that tool, following its parameter schema>}; it is run as that tool call.")


def check_url(url: str) -> str:
    """Task L1b: refuse a server on this laptop (localhost, loopback, 0.0.0.0) or on the main home network
    (10.0.0.x); inference runs only on the GPU machine. Exits the program with a message; returns the URL otherwise."""
    host = (urlparse(url).hostname or "").lower()
    bad = host in ("localhost", "") or host.endswith(".localhost")
    try:
        ip = ipaddress.ip_address(host)
        bad = bad or ip.is_loopback or ip.is_unspecified or ip in ipaddress.ip_network("198.51.100.0/24")
    except ValueError:
        pass
    if bad:
        raise SystemExit(f"FL_LOCAL_URL {url!r} is refused: no inference on this laptop or the main network; "
                         f"use the GPU machine ({DEFAULT_URL})")
    return url


class LocalPreflightError(SystemExit):
    """The local server failed the start-up check (version too old, probe not schema-valid, unreachable). Raised
    before any record is read; it ends the program, because a run without constrained output is not allowed."""


def local_config() -> dict:
    """config/local_models.yaml: min_ollama_version and per-model settings."""
    return yaml.safe_load(LOCAL_CONFIG.read_text()) if LOCAL_CONFIG.exists() else {}


def version_tuple(v: str) -> tuple[int, ...]:
    """'0.40.19' or 'v0.40.19' -> (0, 40, 19). A pre-release suffix ('-rc1') is ignored here; preflight refuses it."""
    core = v.strip().lstrip("v").split("-")[0].split("+")[0]
    return tuple(int(x) for x in core.split("."))


def probe_valid(content: str) -> tuple[bool, str]:
    """Whether a probe reply is exactly one object that satisfies PROBE_SCHEMA."""
    try:
        obj = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return False, f"reply is not JSON: {str(content)[:120]!r}"
    if not isinstance(obj, dict) or set(obj) != {"ok", "word"}:
        return False, f"reply keys are {sorted(obj) if isinstance(obj, dict) else type(obj).__name__}, not ['ok', 'word']"
    if not isinstance(obj["ok"], bool) or obj["word"] not in ("alpha", "beta"):
        return False, f"reply values do not match the schema: {obj}"
    return True, "ok"


class LocalBackendError(anthropic.APIError):
    """A failed request to the local server (connection, HTTP error, unreadable answer). It subclasses
    anthropic.APIError so the agent loop and the screening step record it exactly like an API error."""

    def __init__(self, message: str, request: httpx.Request):
        super().__init__(message, request, body=None)


def _block(b: Any) -> dict:
    if isinstance(b, dict):
        return b
    return b.model_dump(mode="json", exclude_none=True)


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(_block(b).get("text", "") for b in content if _block(b).get("type") == "text")


def to_ollama_messages(system: Any, messages: list[dict]) -> list[dict]:
    """Messages API conversation -> Ollama chat messages. `tool_use` blocks become assistant `tool_calls`;
    every `tool_result` block becomes its own `tool` message, in order, carrying the tool name it answers."""
    out: list[dict] = []
    sys_text = _text_of(system) if system else ""
    if sys_text:
        out.append({"role": "system", "content": sys_text})
    names: dict[str, str] = {}
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        blocks = [_block(b) for b in content]
        if m["role"] == "assistant":
            calls = []
            for b in blocks:
                if b.get("type") == "tool_use":
                    names[b["id"]] = b["name"]
                    calls.append({"id": b["id"], "function": {"name": b["name"], "arguments": b.get("input") or {}}})
            msg = {"role": "assistant", "content": "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        texts = []
        for b in blocks:
            if b.get("type") == "tool_result":
                c = b.get("content")
                out.append({"role": "tool", "content": c if isinstance(c, str) else _text_of(c or []),
                            "tool_name": names.get(b.get("tool_use_id"), ""), "tool_call_id": b.get("tool_use_id")})
            elif b.get("type") == "text":
                texts.append(b["text"])
        if texts:
            out.append({"role": "user", "content": "\n".join(texts)})
    return out


TOOL_RESULT_PREFIX = "Result of {name}:\n"


def to_schema_messages(system: Any, messages: list[dict]) -> list[dict]:
    """Schema mode (task L5 section 3.8): the conversation encoded by us, with no tool-call fields for the server's
    template to render or parse. An assistant tool call is written back as the envelope JSON the model produced
    ({"name", "arguments"}); each tool result becomes user text "Result of <tool>:\n<content>", in order."""
    out: list[dict] = []
    sys_text = _text_of(system) if system else ""
    if sys_text:
        out.append({"role": "system", "content": sys_text})
    names: dict[str, str] = {}
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        blocks = [_block(b) for b in content]
        parts = []
        for b in blocks:
            if b.get("type") == "text" and b.get("text"):
                parts.append(b["text"])
            elif b.get("type") == "tool_use":
                names[b["id"]] = b["name"]
                parts.append(json.dumps({"name": b["name"], "arguments": b.get("input") or {}}, ensure_ascii=False))
            elif b.get("type") == "tool_result":
                c = b.get("content")
                parts.append(TOOL_RESULT_PREFIX.format(name=names.get(b.get("tool_use_id"), "tool")) +
                             (c if isinstance(c, str) else _text_of(c or [])))
        out.append({"role": m["role"], "content": "\n\n".join(parts)})
    return out


_CATALOG_CACHE: dict[str, str] = {}


def tool_catalog(tools: list[dict]) -> str:
    """Schema mode: the fixed tool description placed in the system message, generated from the callers' tool
    definitions (tools.TOOLS for the reading, screen.SCREEN_TOOLS for screening): per tool its name, description
    and the complete JSON schema of its arguments. Generated once per tool list and reused, never written by hand."""
    key = json.dumps([[t["name"], t.get("description", ""), t.get("input_schema")] for t in tools], sort_keys=True)
    if key not in _CATALOG_CACHE:
        parts = ["Tools. Each reply calls exactly one of these tools, written as the JSON object described above."]
        for t in tools:
            parts.append(f"## Tool: {t['name']}\n{t.get('description', '')}\nArguments (JSON schema):\n"
                         + json.dumps(t.get("input_schema") or {"type": "object", "properties": {}}, ensure_ascii=False))
        _CATALOG_CACHE[key] = "\n\n".join(parts)
    return _CATALOG_CACHE[key]


def to_ollama_tools(tools: list[dict] | None) -> list[dict]:
    """Messages API tool definitions (name, description, input_schema) -> Ollama function tools."""
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                              "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}}
            for t in (tools or [])]


def envelope_schema(tools: list[dict]) -> dict:
    """FL_LOCAL_OUTPUT=schema: the JSON schema for one reply = one call of one of the given tools."""
    return {"anyOf": [{"type": "object", "additionalProperties": False, "required": ["name", "arguments"],
                       "properties": {"name": {"type": "string", "enum": [t["name"]]},
                                      "arguments": t.get("input_schema") or {"type": "object", "properties": {}}}}
                      for t in tools]}


def envelope_to_tool_calls(data: dict) -> dict:
    """FL_LOCAL_OUTPUT=schema: a reply whose content is one {"name", "arguments"} JSON object becomes that tool call
    (the server's own tool_calls, if it parsed one itself, are kept as they are). Anything else is left as text."""
    msg = data.get("message") or {}
    if msg.get("tool_calls"):
        return data
    try:
        obj = json.loads(msg.get("content") or "")
    except json.JSONDecodeError:
        return data
    if isinstance(obj, dict) and isinstance(obj.get("name"), str) and "arguments" in obj and set(obj) <= {"name", "arguments"}:
        msg = dict(msg) | {"content": "", "tool_calls": [{"function": {"name": obj["name"], "arguments": obj["arguments"]}}]}
        return dict(data) | {"message": msg}
    return data


def to_message(data: dict, model: str) -> Message:
    """Ollama /api/chat answer -> anthropic Message. Tool calls become `tool_use` blocks with fresh ids; any text
    becomes one text block. stop_reason: tool_use when a tool was called, max_tokens when generation hit the token
    limit, end_turn otherwise."""
    msg = data.get("message") or {}
    content: list = []
    if (msg.get("content") or "").strip():
        content.append(TextBlock(type="text", text=msg["content"]))
    for c in msg.get("tool_calls") or []:
        fn = c.get("function") or {}
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {"_unparsed_arguments": args}
        content.append(ToolUseBlock(type="tool_use", id="toolu_local_" + uuid.uuid4().hex[:20],
                                    name=fn.get("name", ""), input=args if isinstance(args, dict) else {"_value": args}))
    uses = any(b.type == "tool_use" for b in content)
    stop = "tool_use" if uses else ("max_tokens" if data.get("done_reason") == "length" else "end_turn")
    usage = Usage(input_tokens=data.get("prompt_eval_count") or 0, output_tokens=data.get("eval_count") or 0,
                  cache_creation_input_tokens=0, cache_read_input_tokens=0)
    m = Message(id="msg_local_" + uuid.uuid4().hex[:20], type="message", role="assistant", model=MODEL_PREFIX + model,
                content=content, stop_reason=stop, stop_sequence=None, usage=usage)
    m._request_id = m.id          # stored by the agent loop as request_id: the key into FL_LOCAL_RAW_LOG
    return m


class _Messages:
    def __init__(self, owner: "LocalClient"):
        self._o = owner

    def create(self, *, system: Any = None, tools: list[dict] | None = None, messages: list[dict],
               max_tokens: int = 4096, **_ignored: Any) -> Message:
        """Same keyword arguments as anthropic `messages.create`. `model`, `thinking`, `output_config` and
        `cache_control` are accepted and ignored (the local model is fixed by the client). Raises
        LocalBackendError when the server cannot be reached or answers with an error."""
        o = self._o
        schema_mode = o.output == "schema" and bool(tools)
        msgs = to_schema_messages(system, messages) if schema_mode else to_ollama_messages(system, messages)
        options: dict = {"num_predict": max_tokens, "seed": o.seed, "num_ctx": o.num_ctx}
        if o.temperature is not None:
            options["temperature"] = o.temperature
        body = {"model": o.model, "messages": msgs, "stream": False, "think": o.think, "options": options}
        if schema_mode:          # no `tools` field: the server's tool template and tool-call parser are not used
            body["format"] = envelope_schema(tools)
            extra = FORMAT_NOTE + "\n\n" + tool_catalog(tools)
            if msgs and msgs[0]["role"] == "system":
                msgs[0] = msgs[0] | {"content": msgs[0]["content"] + "\n\n" + extra}
            else:
                msgs.insert(0, {"role": "system", "content": extra})
        elif tools:
            body["tools"] = to_ollama_tools(tools)
        req = httpx.Request("POST", o.url + "/api/chat")
        try:
            r = o.http.post("/api/chat", json=body)
        except httpx.HTTPError as e:
            raise LocalBackendError(f"local server unreachable: {type(e).__name__}: {e}", req) from e
        if r.status_code != 200:
            raise LocalBackendError(f"local server HTTP {r.status_code}: {r.text[:300]}", req)
        try:
            data = r.json()
            raw = data
            if schema_mode:
                data = envelope_to_tool_calls(data)
            m = to_message(data, o.model)
        except (ValueError, KeyError) as e:
            raise LocalBackendError(f"unreadable local answer: {type(e).__name__}: {e}", req) from e
        o.log_raw(m.id, body, raw)
        return m


class LocalClient:
    """Drop-in for anthropic.Anthropic with only `.messages.create`. Thread-safe (one httpx client)."""

    def __init__(self, model: str, url: str = DEFAULT_URL, seed: int = 7, num_ctx: int = 32768, timeout_s: float = 900,
                 output: str = "schema", think: bool = False, temperature: float | None = None,
                 raw_log: str | None = None, transport: httpx.BaseTransport | None = None):
        if output not in ("tools", "schema", "harmony"):
            raise ValueError(f"output must be tools, schema or harmony, not {output!r}")
        if transport is None:
            check_url(url)
        self.model, self.url, self.seed, self.num_ctx = model, url.rstrip("/"), seed, num_ctx
        self.output, self.think, self.temperature, self.raw_log = output, think, temperature, raw_log
        self.http = httpx.Client(base_url=self.url, timeout=timeout_s, transport=transport)
        self.messages = _Messages(self)
        if output == "harmony":          # gpt-oss only (local_harmony.py); every other model keeps _Messages
            from .local_harmony import HarmonyMessages
            self.messages = HarmonyMessages(self)
        self._lock = threading.Lock()

    def preflight(self, min_version: str) -> dict:
        """Start-up check (task L5): server version >= min_version (no pre-release), then a probe with a small schema
        and a prompt that asks for plain text; the reply must be schema-valid. Raises LocalPreflightError."""
        try:
            v = self.http.get("/api/version").json()["version"]
        except Exception as e:  # noqa: BLE001
            raise LocalPreflightError(f"local server {self.url} unreachable or unreadable: {type(e).__name__}: {e}")
        if "-" in v or version_tuple(v) < version_tuple(min_version):
            raise LocalPreflightError(f"Ollama {v} on {self.url} is older than the locked minimum {min_version} or a "
                                      f"pre-release; update the server (docs/deployment/local_model.md)")
        out = {"ollama_version": v, "min_version": min_version, "output": self.output}
        if self.output == "harmony":
            from .local_harmony import harmony_probe
            try:
                ok, why = harmony_probe(self)
            except Exception as e:  # noqa: BLE001
                raise LocalPreflightError(f"probe (harmony path) failed: {type(e).__name__}: {e}")
            if not ok:
                raise LocalPreflightError(f"probe: constrained output does not hold on {self.model} (Ollama {v}, "
                                          f"harmony path): {why}")
            return out | {"probe": "schema-valid (harmony path)"}
        if self.output != "schema":
            return out | {"probe": "skipped (diagnostic tools mode)"}
        body = {"model": self.model, "stream": False, "think": self.think, "format": PROBE_SCHEMA,
                "messages": [{"role": "user", "content": PROBE_PROMPT}],
                "options": {"num_predict": PROBE_BUDGET_THINK if self.think else PROBE_BUDGET, "seed": self.seed,
                            "num_ctx": self.num_ctx}}
        try:
            r = self.http.post("/api/chat", json=body)
            data = r.json()
        except Exception as e:  # noqa: BLE001
            raise LocalPreflightError(f"probe request to {self.url} failed: {type(e).__name__}: {e}")
        if r.status_code != 200:
            raise LocalPreflightError(f"probe: HTTP {r.status_code}: {str(data)[:200]}")
        ok, why = probe_valid((data.get("message") or {}).get("content", ""))
        if not ok and data.get("done_reason") == "length":
            raise LocalPreflightError(f"probe: reply cut at the probe's token budget "
                                      f"({body['options']['num_predict']}) on {self.model}; not a schema result: {why}")
        if not ok:
            raise LocalPreflightError(f"probe: constrained output does not hold on {self.model} (Ollama {v}): {why}")
        return out | {"probe": "schema-valid"}

    def settings(self) -> dict:
        """What this client sends, for the run record."""
        return {"model": self.model, "url": self.url, "seed": self.seed, "num_ctx": self.num_ctx, "output": self.output,
                "think": self.think, "temperature": "model default" if self.temperature is None else self.temperature}

    def log_raw(self, message_id: str, body: dict, data: dict) -> None:
        if not self.raw_log:
            return
        row = {"message_id": message_id, "time": round(time.time(), 2), "settings": self.settings(),
               "n_messages": len(body["messages"]), "tools": [t["function"]["name"] for t in body.get("tools", [])],
               "format": "format" in body, "answer": data}
        with self._lock, open(self.raw_log, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    @classmethod
    def from_env(cls) -> "LocalClient":
        """The product path: settings from config/local_models.yaml for FL_LOCAL_MODEL (environment variables
        override them for one experiment run), then the preflight unless FL_LOCAL_PREFLIGHT=0."""
        model = os.environ.get("FL_LOCAL_MODEL")
        if not model:
            raise RuntimeError("FL_LLM_BACKEND=ollama needs FL_LOCAL_MODEL (an Ollama model tag)")
        cfg = local_config()
        m = (cfg.get("models") or {}).get(model) or {}
        env = os.environ.get
        t = env("FL_LOCAL_TEMPERATURE")
        t = (m.get("temperature", "default") if t is None else t)
        t = str(t).strip().lower()
        think = env("FL_LOCAL_THINK")
        think = bool(m.get("think", False)) if think is None else think.strip() == "1"
        c = cls(model, env("FL_LOCAL_URL", DEFAULT_URL), int(env("FL_LOCAL_SEED", "7")),
                int(env("FL_LOCAL_NUM_CTX") or m.get("num_ctx", 32768)), float(env("FL_LOCAL_TIMEOUT_S", "900")),
                output=(env("FL_LOCAL_OUTPUT") or m.get("output", "schema")).strip().lower(), think=think,
                temperature=None if t in ("", "default") else float(t), raw_log=env("FL_LOCAL_RAW_LOG") or None)
        c.config_entry = m
        c.preflight_result = None
        if env("FL_LOCAL_PREFLIGHT", "1") != "0":
            c.preflight_result = c.preflight(str(cfg.get("min_ollama_version", "0")))
        return c
