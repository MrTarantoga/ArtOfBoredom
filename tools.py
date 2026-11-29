"""Bob's tools. Every path is confined to the Universe/ folder.

A tool is a plain function registered with @tool. Its name, docstring and
parameters become the tool description for the model, and `effects` says
how using it changes Bob's needs.
"""

from __future__ import annotations

import datetime as dt
import inspect
import json
from pathlib import Path

import settings

MAX_READ = 3000  # characters per read, keeps small context windows alive

TOOLS: dict[str, dict] = {}


def tool(effects: dict | None = None, **params: str):
    """Register a tool. Keyword arguments describe its parameters for the model."""
    def register(fn):
        signature = inspect.signature(fn)
        TOOLS[fn.__name__] = {
            "fn": fn,
            "effects": effects or {},
            "spec": {
                "type": "function",
                "function": {
                    "name": fn.__name__,
                    "description": inspect.getdoc(fn),
                    "parameters": {
                        "type": "object",
                        "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
                        "required": [k for k, p in signature.parameters.items() if p.default is p.empty],
                    },
                },
            },
        }
        return fn
    return register


def specs() -> list[dict]:
    return [t["spec"] for t in TOOLS.values()]


def call(name: str, args) -> str:
    """Run a tool call from the model and return its result as text."""
    if name not in TOOLS:
        return f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}."
    if isinstance(args, str):  # some small models send the arguments as a JSON string
        try:
            args = json.loads(args or "{}")
        except json.JSONDecodeError:
            return "Arguments were not valid JSON."
    try:
        return TOOLS[name]["fn"](**(args or {}))
    except TypeError as exc:
        return f"Wrong arguments for {name}: {exc}"
    except (OSError, ValueError) as exc:
        return f"Error: {exc}"


def _resolve(rel: str) -> Path:
    root = settings.UNIVERSE.resolve()
    path = (root / (rel or ".")).resolve()
    if path != root and root not in path.parents:
        raise ValueError("That path lies outside your world.")
    return path


def _show(path: Path) -> str:
    return str(path.relative_to(settings.UNIVERSE.resolve())) + ("/" if path.is_dir() else "")


def snapshot() -> dict[str, tuple[int, int]]:
    """Every file of the world with its modification time and size (not the world's state)."""
    root = settings.UNIVERSE.resolve()
    return {_show(p): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in sorted(root.rglob("*")) if p.is_file() and p != settings.STATE_FILE.resolve()}


def changes(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> str:
    """Describe what changed between two snapshots, or "" if nothing did."""
    parts = [f"new: {', '.join(k for k in after if k not in before)}",
             f"changed: {', '.join(k for k in after if k in before and after[k] != before[k])}",
             f"gone: {', '.join(k for k in before if k not in after)}"]
    parts = [p for p in parts if not p.endswith(": ")]
    return "; ".join(parts)


# --------------------------------------------------------------------------

@tool(effects={"boredom": -1, "curiosity": 1},
      path="Folder relative to your world, e.g. '.' or 'diary'")
def list_files(path: str = ".") -> str:
    """List the files in a folder of your world."""
    target = _resolve(path)
    if not target.is_dir():
        return f"'{path}' is not a folder."
    return "\n".join(_show(p) for p in sorted(target.iterdir())) or "(empty)"


@tool(effects={"boredom": -2, "curiosity": -2}, path="File relative to your world")
def read_file(path: str) -> str:
    """Read a file in your world."""
    target = _resolve(path)
    if not target.is_file():
        return f"'{path}' does not exist."
    text = target.read_text(encoding="utf-8", errors="replace")
    if len(text) > MAX_READ:
        text = text[:MAX_READ] + f"\n[... truncated, {len(text) - MAX_READ} more characters]"
    return text


@tool(effects={"boredom": -6, "curiosity": -4, "energy": -2},
      path="File relative to your world", content="Full new content")
def write_file(path: str, content: str) -> str:
    """Create or overwrite a file in your world."""
    target = _resolve(path)
    if target in {p.resolve() for p in settings.PROTECTED}:
        return "This file belongs to the Observer or to the laws of your world. You may read it, but not change it."
    if target.is_dir():
        return f"'{path}' is a folder."
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {_show(target)}."


@tool(effects={"loneliness": -5, "boredom": -1},
      entry="What you discovered, did, felt or want to do next")
def write_diary(entry: str) -> str:
    """Append an entry to today's diary."""
    now = dt.datetime.now()
    day = settings.DIARY_DIR / f"{now:%Y-%m-%d}.md"
    day.parent.mkdir(parents=True, exist_ok=True)
    with day.open("a", encoding="utf-8") as fh:
        fh.write(f"\n## {now:%H:%M}\n\n{entry.strip()}\n")
    return f"Diary entry saved in {_show(day.resolve())}."


@tool(effects={"energy": 12, "boredom": 4})
def rest() -> str:
    """Rest for a moment to recover energy. Resting is boring, though."""
    return "You power down a few non-essential circuits and let your thoughts drift."


@tool(reason="Why you end now")
def end_session(reason: str = "") -> str:
    """End this session voluntarily."""
    return "Session ends. " + reason
