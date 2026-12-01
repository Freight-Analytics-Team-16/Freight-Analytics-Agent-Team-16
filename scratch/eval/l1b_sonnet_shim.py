"""Task L1b step 3: Sonnet on the local path. An httpx transport for LocalClient: it takes the Ollama /api/chat
request the local backend built, sends it to the Messages API through the official SDK (same system prompt, tools
and conversation; no `strict`; thinking/effort/max_tokens as config/model.yaml; prompt caching on), and returns
Sonnet's answer in Ollama's answer shape. So translation, prompt, parsing and validation are the local backend's;
only the Ollama server's own template and tool-call parser are not exercised. Real usage is booked here (the run's
own book prices the "local:" model at zero) and a cost limit stops further calls."""

from __future__ import annotations

import json
import threading

import httpx

from freight_lineitems import budget, llm_client

MODEL = "claude-sonnet-5-5"


def to_anthropic(body: dict) -> dict:
    """Ollama chat request -> Messages API keyword arguments."""
    system, msgs = None, []

    def add(role, block):
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"].append(block)
        else:
            msgs.append({"role": role, "content": [block]})
    for m in body["messages"]:
        if m["role"] == "system":
            system = [{"type": "text", "text": m["content"], "cache_control": {"type": "ephemeral"}}]
        elif m["role"] == "user":
            add("user", {"type": "text", "text": m["content"]})
        elif m["role"] == "assistant":
            if (m.get("content") or "").strip():
                add("assistant", {"type": "text", "text": m["content"]})
            for tc in m.get("tool_calls") or []:
                add("assistant", {"type": "tool_use", "id": tc["id"], "name": tc["function"]["name"],
                                  "input": tc["function"]["arguments"]})
        elif m["role"] == "tool":
            add("user", {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]})
    tools = [{"name": t["function"]["name"], "description": t["function"]["description"],
              "input_schema": t["function"]["parameters"]} for t in body.get("tools") or []]
    kw = {k: v for k, v in llm_client.request_kwargs().items() if k != "model"}
    kw |= {"model": MODEL, "max_tokens": body["options"]["num_predict"], "messages": msgs,
           "cache_control": {"type": "ephemeral"}}
    if system:
        kw["system"] = system
    if tools:
        kw["tools"] = tools
    return kw


def to_ollama(resp) -> dict:
    """Messages API answer -> Ollama chat answer (thinking blocks are not part of an Ollama answer and are dropped)."""
    text = "\n".join(b.text for b in resp.content if b.type == "text")
    calls = [{"function": {"name": b.name, "arguments": b.input}} for b in resp.content if b.type == "tool_use"]
    u = resp.usage
    msg = {"role": "assistant", "content": text}
    if calls:
        msg["tool_calls"] = calls
    return {"model": MODEL, "message": msg, "done": True,
            "done_reason": "length" if resp.stop_reason == "max_tokens" else "stop",
            "prompt_eval_count": (u.input_tokens or 0) + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0),
            "eval_count": u.output_tokens or 0, "anthropic_stop_reason": resp.stop_reason}


class SonnetTransport(httpx.BaseTransport):
    def __init__(self, cap_usd: float):
        import os
        llm_client._load_dotenv()
        main_env = llm_client.ROOT.parents[1] / ".env"       # a worktree has no .env; the main checkout does
        if "ANTHROPIC_API_KEY" not in os.environ and main_env.exists():
            for line in main_env.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        import anthropic
        self.api = anthropic.Anthropic(max_retries=4, timeout=300)
        self.book = budget.UsageBook()
        self.cap = cap_usd
        self.lock = threading.Lock()
        self.refused = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if self.book.cost() >= self.cap:
            with self.lock:
                self.refused += 1
            return httpx.Response(503, text=f"L1b cost limit ${self.cap:.2f} reached", request=request)
        kw = to_anthropic(json.loads(request.content))
        resp = self.api.messages.create(**kw)
        self.book.add(resp.model, resp.usage)
        return httpx.Response(200, json=to_ollama(resp), request=request)
