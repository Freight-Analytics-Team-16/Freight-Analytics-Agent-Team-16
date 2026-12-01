"""gpt-oss path of the local backend (task L5, pre-registration deviation L5-3): FL_LOCAL_OUTPUT=harmony.

Why: on gpt-oss, Ollama's chat endpoint always runs its own harmony output parser, which answered HTTP 500 "error
parsing tool call" on valid-looking replies even with no `tools` field (L5 section 3.8). Here OpenAI's
`openai-harmony` library renders the conversation and parses the reply; the rendered text goes to Ollama
`/api/generate` with `raw: true`, so no server template and no server output parser is involved.

Only gpt-oss models take this path (`LocalClient` refuses `harmony` for any other model family); the schema path of
every other model is unchanged. What the model sees is the same as in schema mode: the system prompt plus FORMAT_NOTE
and the tool catalog generated from the callers' tool definitions (here as the harmony developer instructions), and
the conversation encoded by `to_schema_messages` (earlier calls as envelope JSON, tool results as user text).

Reasoning is kept, not cut to fit `format`. One model turn is two generate calls on the same rendered prefix:
1. reasoning, unconstrained, in the analysis channel (prompt ends with `<|channel|>analysis<|message|>`), stopped at
   the end of that message;
2. the answer in the final channel, constrained by `format` to the same envelope schema as the other models.
The reasoning level is the L1b S1 level: think false renders the system message with no reasoning line, as Ollama
0.40.16 did in L1b S1 (the model's default level); think true renders "Reasoning: high". The token budget
(`max_tokens`) covers both calls. The completion is parsed with the library; its final-channel text is turned into
one tool call by `envelope_to_tool_calls`, like schema mode. There is no other parser and no unconstrained fallback.
"""

from __future__ import annotations

import datetime as _dt
import threading
from typing import Any

import httpx
from anthropic.types import Message

from .local_backend import (FORMAT_NOTE, PROBE_PROMPT, PROBE_SCHEMA, LocalBackendError, _text_of, envelope_schema,
                            envelope_to_tool_calls, probe_valid, to_message, to_schema_messages, tool_catalog)

ANALYSIS_OPEN = "<|channel|>analysis<|message|>"
FINAL_OPEN = "<|end|><|start|>assistant<|channel|>final<|message|>"
# Harmony markers that end the analysis message; the reasoning is cut at the first one the server passes through.
MARKERS = ("<|end|>", "<|return|>", "<|call|>", "<|start|>", "<|channel|>", "<|message|>", "<|constrain|>")

_ENC = None
_ENC_LOCK = threading.Lock()


def encoding():
    """The gpt-oss harmony encoding (openai-harmony), loaded once."""
    global _ENC
    with _ENC_LOCK:
        if _ENC is None:
            from openai_harmony import HarmonyEncodingName, load_harmony_encoding
            _ENC = load_harmony_encoding(HarmonyEncodingName.HARMONY_GPT_OSS)
    return _ENC


def render_prompt(system_text: str, turns: list[dict], think: bool, today: str | None = None) -> str:
    """Harmony text of the conversation up to the start of the next assistant message (library rendering).
    `turns`: [{"role": "user"|"assistant", "content": str}], assistant turns being earlier final-channel replies."""
    from openai_harmony import (Conversation, DeveloperContent, Message as HMessage, ReasoningEffort, Role,
                                SystemContent)
    sc = SystemContent.new().with_conversation_start_date(today or _dt.date.today().isoformat())
    sc.reasoning_effort = ReasoningEffort.HIGH if think else None   # None: no reasoning line (L1b S1 level)
    msgs = [HMessage.from_role_and_content(Role.SYSTEM, sc)]
    if system_text:
        msgs.append(HMessage.from_role_and_content(Role.DEVELOPER, DeveloperContent.new().with_instructions(system_text)))
    for t in turns:
        if t["role"] == "assistant":
            msgs.append(HMessage.from_role_and_content(Role.ASSISTANT, t["content"]).with_channel("final"))
        else:
            msgs.append(HMessage.from_role_and_content(Role.USER, t["content"]))
    enc = encoding()
    return enc.decode(enc.render_conversation_for_completion(Conversation.from_messages(msgs), Role.ASSISTANT))


def cut_reasoning(text: str) -> str:
    """Reasoning text up to the first harmony marker (the server may or may not pass the end marker through)."""
    cut = min([i for i in (text.find(m) for m in MARKERS) if i >= 0], default=len(text))
    return text[:cut]


def parse_completion(reasoning: str, final: str) -> tuple[str, str]:
    """Parse the two generated parts as one harmony completion with the library; returns (analysis, final) text.
    Raises ValueError when the library cannot parse it."""
    from openai_harmony import Role
    enc = encoding()
    toks = enc.encode(ANALYSIS_OPEN + reasoning + FINAL_OPEN + final + "<|return|>", allowed_special="all")
    try:
        msgs = enc.parse_messages_from_completion_tokens(toks, Role.ASSISTANT)
    except Exception as e:  # noqa: BLE001 (HarmonyError and friends)
        raise ValueError(f"harmony parse failed: {type(e).__name__}: {e}") from e
    text = lambda ch: "".join(c.text for m in msgs if m.channel == ch for c in m.content if hasattr(c, "text"))
    return text("analysis"), text("final")


def generate_turn(owner: Any, prompt: str, schema: dict, max_tokens: int) -> dict:
    """One model turn = reasoning call + constrained answer call. Returns an /api/chat-shaped answer
    ({"message": {"content", "thinking"}, "done_reason", "prompt_eval_count", "eval_count"}) plus both raw answers."""
    o = owner
    opts: dict = {"seed": o.seed, "num_ctx": o.num_ctx}
    if o.temperature is not None:
        opts["temperature"] = o.temperature
    req = httpx.Request("POST", o.url + "/api/generate")

    def call(p: str, n: int, fmt: dict | None) -> dict:
        body = {"model": o.model, "prompt": p, "raw": True, "stream": False, "options": opts | {"num_predict": n}}
        if fmt is not None:
            body["format"] = fmt
        else:
            body["options"]["stop"] = list(MARKERS[:3])
        try:
            r = o.http.post("/api/generate", json=body)
        except httpx.HTTPError as e:
            raise LocalBackendError(f"local server unreachable: {type(e).__name__}: {e}", req) from e
        if r.status_code != 200:
            raise LocalBackendError(f"local server HTTP {r.status_code}: {r.text[:300]}", req)
        try:
            return r.json()
        except ValueError as e:
            raise LocalBackendError(f"unreadable local answer: {e}", req) from e

    r1 = call(prompt + ANALYSIS_OPEN, max_tokens, None)
    reasoning = cut_reasoning(r1.get("response") or "")
    used = r1.get("eval_count") or 0
    base = {"prompt_eval_count": r1.get("prompt_eval_count") or 0, "phases": [r1]}
    if r1.get("done_reason") == "length" or used >= max_tokens:
        return base | {"message": {"content": "", "thinking": reasoning}, "done_reason": "length", "eval_count": used}
    r2 = call(prompt + ANALYSIS_OPEN + reasoning + FINAL_OPEN, max_tokens - used, schema)
    try:
        analysis, final = parse_completion(reasoning, r2.get("response") or "")
    except ValueError as e:
        raise LocalBackendError(str(e), req) from e
    return base | {"message": {"content": final, "thinking": analysis}, "done_reason": r2.get("done_reason"),
                   "eval_count": used + (r2.get("eval_count") or 0), "phases": [r1, r2]}


def ensure_gpt_oss(owner: Any) -> None:
    """Refuse the harmony path for any model that /api/show does not describe as gpt-oss (checked once per client)."""
    if getattr(owner, "_harmony_family_ok", False):
        return
    req = httpx.Request("POST", owner.url + "/api/show")
    try:
        show = owner.http.post("/api/show", json={"model": owner.model}).json()
    except (httpx.HTTPError, ValueError) as e:
        raise LocalBackendError(f"model details unreadable: {type(e).__name__}: {e}", req) from e
    if not is_gpt_oss(show):
        raise LocalBackendError(f"FL_LOCAL_OUTPUT=harmony is for gpt-oss models only; {owner.model} is "
                                f"{(show.get('details') or {}).get('family')!r}", req)
    owner._harmony_family_ok = True


class HarmonyMessages:
    """`messages.create` for gpt-oss (FL_LOCAL_OUTPUT=harmony); same arguments and result type as the schema path."""

    def __init__(self, owner: Any):
        self._o = owner

    def create(self, *, system: Any = None, tools: list[dict] | None = None, messages: list[dict],
               max_tokens: int = 4096, **_ignored: Any) -> Message:
        o = self._o
        ensure_gpt_oss(o)
        if not tools:
            raise LocalBackendError("harmony path needs tools (every pipeline call has them)",
                                    httpx.Request("POST", o.url + "/api/generate"))
        system_text = (_text_of(system) if system else "")
        system_text = (system_text + "\n\n" if system_text else "") + FORMAT_NOTE + "\n\n" + tool_catalog(tools)
        turns = to_schema_messages(None, messages)
        prompt = render_prompt(system_text, turns, o.think)
        data = generate_turn(o, prompt, envelope_schema(tools), max_tokens)
        raw = {k: v for k, v in data.items() if k != "phases"}
        m = to_message(envelope_to_tool_calls(raw), o.model)
        o.log_raw(m.id, {"messages": turns, "format": True, "prompt_chars": len(prompt), "harmony": True},
                  raw | {"phases": data["phases"], "reasoning_chars": len(data["message"].get("thinking") or "")})
        return m


def harmony_probe(owner: Any) -> tuple[bool, str]:
    """Preflight probe on the harmony path: a prompt asking for plain text must come back valid against PROBE_SCHEMA."""
    ensure_gpt_oss(owner)
    prompt = render_prompt("", [{"role": "user", "content": PROBE_PROMPT}], owner.think)
    data = generate_turn(owner, prompt, PROBE_SCHEMA, 1024)
    return probe_valid(data["message"]["content"])


def is_gpt_oss(show: dict) -> bool:
    """Whether /api/show describes a gpt-oss model (the only family the harmony path is for)."""
    d = show.get("details") or {}
    fams = [d.get("family")] + list(d.get("families") or [])
    arch = (show.get("model_info") or {}).get("general.architecture")
    return any(str(f).replace("-", "").lower() == "gptoss" for f in fams + [arch] if f)


__all__ = ["HarmonyMessages", "harmony_probe", "is_gpt_oss", "render_prompt", "parse_completion", "cut_reasoning",
           "generate_turn"]
