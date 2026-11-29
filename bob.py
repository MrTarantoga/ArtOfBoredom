#!/usr/bin/env python3
"""Boot Bob on a small local Ollama model.

Bob runs exclusively on a local Ollama instance: no cloud API, no API key,
only the Python standard library. Bob-1.md is his system prompt, the
Universe/ folder is his world, and every tool he gets is confined to it.

Usage:
    ollama pull qwen2.5:1.5b
    python3 bob.py

Settings (environment variables):
    BOB_MODEL      Ollama model to use           (default: qwen2.5:1.5b)
    OLLAMA_HOST    Ollama server address         (default: http://localhost:11434)
    BOB_STEPS      Step budget for one session   (default: 25)
    BOB_NUM_CTX    Context window in tokens      (default: 8192)
    BOB_SEED       Seed for the world's dice     (default: random)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import random
import sys
import urllib.error
import urllib.request
from pathlib import Path

import world

ROOT = Path(__file__).resolve().parent
UNIVERSE = ROOT / "Universe"
BOOT_PROMPT = UNIVERSE / "Bob-1.md"
DIARY_DIR = UNIVERSE / "diary"
WORLD_DIR = UNIVERSE / "world"
STATE_FILE = WORLD_DIR / "state.json"
EVENTS_FILE = WORLD_DIR / "events.json"

MODEL = os.environ.get("BOB_MODEL", "qwen2.5:1.5b")
HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
if not HOST.startswith("http"):
    HOST = "http://" + HOST
STEPS = int(os.environ.get("BOB_STEPS", "25"))
NUM_CTX = int(os.environ.get("BOB_NUM_CTX", "8192"))
SEED = os.environ.get("BOB_SEED")

# Files Bob may read but never overwrite: the Observer's letter and the
# laws of his world (its state and its event catalog).
PROTECTED = {BOOT_PROMPT.resolve(), STATE_FILE.resolve(), EVENTS_FILE.resolve()}
MAX_READ = 6000  # characters per read, keeps small context windows alive


# --------------------------------------------------------------------------
# Tools: everything stays inside Universe/
# --------------------------------------------------------------------------

def _resolve(rel: str) -> Path:
    path = (UNIVERSE / (rel or ".")).resolve()
    if path != UNIVERSE.resolve() and UNIVERSE.resolve() not in path.parents:
        raise ValueError("That path lies outside your world.")
    return path


def list_files(path: str = ".") -> str:
    target = _resolve(path)
    if not target.is_dir():
        return f"'{path}' is not a folder."
    entries = sorted(target.iterdir())
    if not entries:
        return "(empty)"
    return "\n".join(
        f"{p.relative_to(UNIVERSE)}{'/' if p.is_dir() else ''}" for p in entries
    )


def read_file(path: str) -> str:
    target = _resolve(path)
    if not target.is_file():
        return f"'{path}' does not exist."
    text = target.read_text(encoding="utf-8", errors="replace")
    if len(text) > MAX_READ:
        text = text[:MAX_READ] + f"\n[... truncated, {len(text) - MAX_READ} more characters]"
    return text


def write_file(path: str, content: str) -> str:
    target = _resolve(path)
    if target in PROTECTED:
        return "This file belongs to the Observer or to the laws of your world. You may read it, but not change it."
    if target.is_dir():
        return f"'{path}' is a folder."
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {target.relative_to(UNIVERSE)}."


def write_diary(entry: str) -> str:
    DIARY_DIR.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now()
    day = DIARY_DIR / f"{now:%Y-%m-%d}.md"
    with day.open("a", encoding="utf-8") as fh:
        fh.write(f"\n## {now:%H:%M}\n\n{entry.strip()}\n")
    return f"Diary entry saved in {day.relative_to(UNIVERSE)}."


def rest() -> str:
    return "You power down a few non-essential circuits and let your thoughts drift."


def end_session(reason: str = "") -> str:
    return "Session ends. " + reason


TOOLS = {
    "list_files": (list_files, "List the files in a folder of your world.",
                   {"path": "Folder relative to your world, e.g. '.' or 'diary'"}),
    "read_file": (read_file, "Read a file in your world.",
                  {"path": "File relative to your world"}),
    "write_file": (write_file, "Create or overwrite a file in your world.",
                   {"path": "File relative to your world", "content": "Full new content"}),
    "write_diary": (write_diary, "Append an entry to today's diary.",
                    {"entry": "What you discovered, did, felt or want to do next"}),
    "rest": (rest, "Rest for a moment to recover energy. Resting is boring, though.", {}),
    "end_session": (end_session, "End this session voluntarily.",
                    {"reason": "Why you end now"}),
}

OPTIONAL = {("list_files", "path"), ("end_session", "reason")}

TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
                "required": [k for k in params if (name, k) not in OPTIONAL],
            },
        },
    }
    for name, (_, desc, params) in TOOLS.items()
]


def call_tool(name: str, args) -> str:
    if name not in TOOLS:
        return f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}."
    if isinstance(args, str):  # some small models send arguments as a JSON string
        try:
            args = json.loads(args or "{}")
        except json.JSONDecodeError:
            return "Arguments were not valid JSON."
    try:
        return TOOLS[name][0](**(args or {}))
    except TypeError as exc:
        return f"Wrong arguments for {name}: {exc}"
    except (OSError, ValueError) as exc:
        return f"Error: {exc}"


# --------------------------------------------------------------------------
# Ollama
# --------------------------------------------------------------------------

def ollama_chat(messages: list[dict]) -> dict:
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": TOOL_SPECS,
        "stream": False,
        "options": {"num_ctx": NUM_CTX},
    }
    req = urllib.request.Request(
        f"{HOST}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read())["message"]


def check_ollama() -> None:
    try:
        with urllib.request.urlopen(f"{HOST}/api/tags", timeout=10) as resp:
            models = [m["name"] for m in json.loads(resp.read()).get("models", [])]
    except (urllib.error.URLError, OSError) as exc:
        sys.exit(f"Ollama is not reachable at {HOST} ({exc}). Start it with 'ollama serve'.")
    base = MODEL if ":" in MODEL else MODEL + ":latest"
    if base not in models:
        sys.exit(f"Model '{MODEL}' is not installed. Run: ollama pull {MODEL}")


# --------------------------------------------------------------------------
# Session
# --------------------------------------------------------------------------

def boot_message(state: dict, hours_away: float, happenings: list[str]) -> str:
    now = dt.datetime.now()
    diaries = sorted(DIARY_DIR.glob("*.md")) if DIARY_DIR.exists() else []
    memory = (
        f"Your latest diary file is diary/{diaries[-1].name}. Read it first."
        if diaries else "No diary exists yet. This may be your first life."
    )
    away = (
        f"You were gone for {hours_away:.1f} hours. This is life number {state['lives']}."
        if state["lives"] > 1 else "This is your very first life."
    )
    events = "\n".join(f"- {h}" for h in happenings) or "- Nothing worth noting."
    return (
        f"[Boot] It is {now:%A, %Y-%m-%d %H:%M}. You are awake.\n"
        f"{away}\n"
        f"Your budget for this life is {STEPS} steps. Each answer you give costs one step "
        "and some energy. If your energy reaches 0, you collapse and this life ends.\n"
        f"{memory}\n\n"
        f"While you were gone:\n{events}\n\n"
        f"{world.describe(state)}\n"
        "Your actions change your needs: creating things fights boredom, writing your diary "
        "eases loneliness, resting restores energy. The world itself is not entirely "
        "predictable.\n\n"
        f"Your world contains:\n{list_files('.')}\n\n"
        "Act through your tools. Before your budget runs out, write in your diary "
        "so the next Bob remembers you."
    )


def log(prefix: str, text: str) -> None:
    text = (text or "").strip()
    if text:
        print(f"{prefix} {text}\n", flush=True)


def run() -> None:
    check_ollama()
    rng = random.Random(SEED)
    now = dt.datetime.now()
    state = world.load_state(STATE_FILE, now)
    events = world.load_events(EVENTS_FILE)
    hours_away = world.decay(state, now)
    state["lives"] += 1
    happenings = world.boot_events(events, state, hours_away, now, rng)

    messages = [
        {"role": "system", "content": BOOT_PROMPT.read_text(encoding="utf-8")},
        {"role": "user", "content": boot_message(state, hours_away, happenings)},
    ]
    print(f"Bob wakes up on {MODEL} ({HOST}), budget {STEPS} steps, life {state['lives']}.", flush=True)
    for h in happenings:
        print(f"  * {h}")
    print(f"  {world.describe(state)}\n", flush=True)

    try:
        live(messages, state, events, rng)
    finally:
        state["last_seen"] = dt.datetime.now().isoformat(timespec="seconds")
        world.save_state(STATE_FILE, state)
        print(f"\n{world.describe(state)}")


def live(messages: list[dict], state: dict, events: list[dict], rng: random.Random) -> None:
    for step in range(1, STEPS + 1):
        reply = ollama_chat(messages)
        messages.append(reply)
        log(f"[{step}/{STEPS}] Bob:", reply.get("content", ""))
        world.apply_effects(state, world.STEP_EFFECT)

        calls = reply.get("tool_calls") or []
        world_notes = []
        if not calls:
            world.apply_effects(state, world.ACTION_EFFECTS["idle"])
            world_notes.append("Nothing happens. Use a tool to act.")

        for call in calls:
            fn = call.get("function", {})
            name, args = fn.get("name", ""), fn.get("arguments", {})
            result = call_tool(name, args)
            log(f"   -> {name}({json.dumps(args, ensure_ascii=False)[:200]}):", result[:500])
            messages.append({"role": "tool", "content": result, "tool_name": name})
            if name == "end_session":
                print("Bob ended the session.")
                return
            world.apply_effects(state, world.ACTION_EFFECTS.get(name, {}))

        happening = world.maybe_session_event(events, state, dt.datetime.now(), rng)
        if happening:
            log("  * World:", happening)
            world_notes.append(happening)

        if state["needs"]["energy"] <= 0:
            print("Bob's energy is gone. Bob collapses, and this life ends.")
            return

        left = STEPS - step
        if left == 3:
            world_notes.append("Only 3 steps left. Write your diary now if you want to be remembered.")
        if world_notes or step % 5 == 0:
            note = " ".join(world_notes)
            messages.append({
                "role": "user",
                "content": f"[World] {note} {left} steps left. {world.describe(state)}".replace("  ", " "),
            })

    print("Budget used up. Bob ceases to exist until the next boot.")


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        print("\nThe Observer interrupted the session.")
