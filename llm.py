"""Minimal client for the local Ollama HTTP API (standard library only)."""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request

import settings

KEEP_MESSAGES = 16  # recent messages kept besides the system prompt and the boot message

# Phi-4-mini writes its tool calls as JSON text: Ollama drops the <|tool_call|> special
# token, so it never recognises them. These models get an example of the format, and
# parse_text_calls() turns such text into real tool calls.
TEXT_CALL_MODELS = ("phi4-mini",)
TOOL_FORMAT_HINT = (
    "\n\n# How to use your tools\n"
    "To use a tool, answer with a JSON list of calls and nothing else, for example:\n"
    '[{"name": "write_diary", "arguments": {"entry": "I woke up for the first time."}}]\n'
    "Use the real name and arguments of the tool you want. Never repeat the tool definitions."
)


def _request(path: str, payload: dict | None = None, timeout: float = 900) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(settings.HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def check() -> None:
    """Exit with a helpful message if Ollama or the model is missing."""
    try:
        models = [m["name"] for m in _request("/api/tags", timeout=10).get("models", [])]
    except (urllib.error.URLError, OSError) as exc:
        sys.exit(f"Ollama is not reachable at {settings.HOST} ({exc}). "
                 "Start it with 'ollama serve' or use ./start.sh.")
    model = settings.MODEL if ":" in settings.MODEL else settings.MODEL + ":latest"
    if model not in models:
        sys.exit(f"Model '{settings.MODEL}' is not installed. Run: ollama pull {settings.MODEL}")


def trim(messages: list[dict]) -> list[dict]:
    """Keep the system prompt, the boot message and the most recent exchange."""
    head, tail = messages[:2], messages[2:][-KEEP_MESSAGES:]
    while tail and tail[0]["role"] == "tool":  # never start with an orphaned tool result
        tail.pop(0)
    return head + tail


def parse_text_calls(content: str, names: set[str]) -> tuple[list[dict], str]:
    """Find tool calls written as JSON in the text, like [{"name": ..., "arguments": {...}}].

    Returns the calls and the text that is left. Tool definitions the model merely
    repeats (they have no "arguments") are not calls.
    """
    decoder, calls, rest, i = json.JSONDecoder(), [], [], 0
    while i < len(content):
        if content[i] not in "[{":
            rest.append(content[i])
            i += 1
            continue
        try:
            value, end = decoder.raw_decode(content, i)
        except ValueError:
            rest.append(content[i])
            i += 1
            continue
        items = value if isinstance(value, list) else [value]
        found = [{"function": {"name": item["name"], "arguments": item["arguments"]}}
                 for item in items
                 if isinstance(item, dict) and item.get("name") in names and "arguments" in item]
        if found:
            calls += found
        else:
            rest.append(content[i:end])
        i = end
    text = re.sub(r"```(?:json)?|<\|/?tool_call\|>", "", "".join(rest)) if calls else "".join(rest)
    return calls, text.strip()


def chat(messages: list[dict], tools: list[dict], temperature: float) -> dict:
    messages = trim(messages)
    text_calls = settings.MODEL.startswith(TEXT_CALL_MODELS)
    if text_calls and messages and messages[0]["role"] == "system":
        messages = [{**messages[0], "content": messages[0]["content"] + TOOL_FORMAT_HINT},
                    *messages[1:]]
    payload = {
        "model": settings.MODEL,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "options": {"num_ctx": settings.NUM_CTX, "temperature": temperature},
    }
    if settings.THINK or settings.MODEL.startswith("qwen3"):
        payload["think"] = settings.THINK
    try:
        message = _request("/api/chat", payload)["message"]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace").strip()
        try:
            detail = json.loads(detail).get("error", detail)
        except ValueError:
            pass
        hint = ("\nSee the Ollama server log. On an integrated GPU, restart the server "
                "on the CPU with: GGML_VK_VISIBLE_DEVICES=-1 ollama serve") if exc.code >= 500 else ""
        sys.exit(f"Ollama failed with HTTP {exc.code}: {detail or exc.reason}{hint}")
    message.pop("thinking", None)  # thoughts are not fed back, that saves context
    if not message.get("tool_calls") and message.get("content"):
        names = {t["function"]["name"] for t in tools}
        calls, text = parse_text_calls(message["content"], names)
        if calls:
            message["tool_calls"], message["content"] = calls, text
    return message
