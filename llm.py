"""Minimal client for the local Ollama HTTP API (standard library only)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

import settings

KEEP_MESSAGES = 16  # recent messages kept besides the system prompt and the boot message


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


def chat(messages: list[dict], tools: list[dict], temperature: float) -> dict:
    payload = {
        "model": settings.MODEL,
        "messages": trim(messages),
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
    return message
