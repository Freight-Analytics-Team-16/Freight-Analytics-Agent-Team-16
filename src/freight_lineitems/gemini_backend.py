"""Gemini Developer API adapter for the existing Messages-style tool loop."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from anthropic import APIError
from anthropic.types import Message, TextBlock, ToolUseBlock, Usage

MODEL = "gemini-3.5-flash-lite"
ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


def _block(value):
    return value if isinstance(value, dict) else value.model_dump(exclude_none=True)


def _text_parts(content):
    if isinstance(content, str):
        return [{"text": content}]
    return [{"text": b["text"]} for value in content or [] if (b := _block(value))["type"] == "text"]


def _contents(messages):
    contents, calls = [], {}
    for message in messages:
        content = message["content"]
        if message["role"] == "assistant":
            if not content:
                continue
            # Replay the provider's exact parts, including opaque thought signatures.
            parts, ids = content[0]._gemini_turn
            calls.update(ids)
            contents.append({"role": "model", "parts": parts})
            continue
        parts = _text_parts(content)
        for value in [] if isinstance(content, str) else content:
            block = _block(value)
            if block["type"] == "tool_result":
                call = calls[block["tool_use_id"]]
                result = {"name": call["name"], "response": {"result": block["content"]}}
                if "id" in call:
                    result["id"] = call["id"]
                parts.append({"functionResponse": result})
        if parts:
            contents.append({"role": "user", "parts": parts})
    return contents


class GeminiClient:
    def __init__(self, key, timeout):
        self.key = key
        self.timeout = timeout
        self.messages = self

    def create(self, *, system=None, tools=None, messages, max_tokens, **kwargs):
        body = {"contents": _contents(messages),
                "generationConfig": {"maxOutputTokens": max_tokens}}
        if system:
            body["systemInstruction"] = {"parts": _text_parts(system)}
        if tools:
            body["tools"] = [{"functionDeclarations": [
                {"name": t["name"], "description": t["description"], "parametersJsonSchema": t["input_schema"]}
                for t in tools
            ]}]
            body["toolConfig"] = {"functionCallingConfig": {"mode": "ANY"}}
        request = Request(ENDPOINT, data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = json.load(response)
        except HTTPError as exc:
            raise APIError(f"Gemini API returned HTTP {exc.code}", None, body=None) from None
        except (URLError, TimeoutError, ValueError):
            raise APIError("Gemini API request failed or returned invalid JSON", None, body=None) from None

        candidate = next(iter(data.get("candidates") or []), {})
        parts = candidate.get("content", {}).get("parts", [])
        blocks, ids = [], {}
        for part in parts:
            if call := part.get("functionCall"):
                tool_id = "toolu_gemini_" + uuid4().hex
                ids[tool_id] = call
                blocks.append(ToolUseBlock(type="tool_use", id=tool_id, name=call["name"],
                                           input=call.get("args") or {}))
            elif part.get("text") and not part.get("thought"):
                blocks.append(TextBlock(type="text", text=part["text"]))
        stats = data.get("usageMetadata") or {}
        cached = stats.get("cachedContentTokenCount", 0)
        stop = "max_tokens" if candidate.get("finishReason") == "MAX_TOKENS" else (
            "tool_use" if ids else "end_turn"
        )
        message = Message(id="msg_gemini_" + uuid4().hex, type="message", role="assistant",
                          model=MODEL, content=blocks, stop_reason=stop,
                          usage=Usage(input_tokens=max(0, stats.get("promptTokenCount", 0) - cached),
                                      output_tokens=stats.get("candidatesTokenCount", 0) + stats.get("thoughtsTokenCount", 0),
                                      cache_read_input_tokens=cached))
        if message.content:
            message.content[0]._gemini_turn = (parts, ids)
        return message
