"""Bob's world engine: needs, time decay and random events.

The world keeps its own state in Universe/world/state.json. Between two
sessions time passes and Bob's needs drift. At boot and during a session
the world rolls weighted random events from Universe/world/events.json,
and Bob's own actions feed his needs back.

Only the Python standard library is used. Everything here is
deterministic for a given random.Random, so it can be tested.
"""

from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path

NEEDS = ("energy", "boredom", "loneliness", "curiosity")

DEFAULT_NEEDS = {"energy": 80, "boredom": 60, "loneliness": 50, "curiosity": 70}

# Change per hour while Bob does not exist (between sessions).
DECAY_PER_HOUR = {"energy": 4, "boredom": 3, "loneliness": 2, "curiosity": 1}
MAX_OFFLINE_HOURS = 24 * 14  # beyond two weeks the world stops drifting further

# Cost of one step of thinking inside a session.
STEP_EFFECT = {"energy": -2}

# What Bob's actions do to him.
ACTION_EFFECTS = {
    "list_files": {"boredom": -1, "curiosity": 1},
    "read_file": {"boredom": -2, "curiosity": -2},
    "write_file": {"boredom": -6, "curiosity": -4, "energy": -2},
    "write_diary": {"loneliness": -5, "boredom": -1},
    "rest": {"energy": 12, "boredom": 4},
    "idle": {"boredom": 3, "loneliness": 1},
}

SESSION_EVENT_CHANCE = 0.12  # per step
MAX_HISTORY = 30


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------

def clamp(value: float) -> int:
    return int(max(0, min(100, round(value))))


def new_state(now: dt.datetime) -> dict:
    return {
        "needs": dict(DEFAULT_NEEDS),
        "last_seen": now.isoformat(timespec="seconds"),
        "lives": 0,
        "history": [],
    }


def load_state(path: Path, now: dt.datetime) -> dict:
    if not path.exists():
        return new_state(now)
    state = json.loads(path.read_text(encoding="utf-8"))
    needs = state.setdefault("needs", {})
    for need, default in DEFAULT_NEEDS.items():
        needs[need] = clamp(needs.get(need, default))
    state.setdefault("last_seen", now.isoformat(timespec="seconds"))
    state.setdefault("lives", 0)
    state.setdefault("history", [])
    return state


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    state["history"] = state["history"][-MAX_HISTORY:]
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def apply_effects(state: dict, effects: dict) -> dict:
    """Apply need changes, return the changes that actually happened."""
    changed = {}
    for need, delta in effects.items():
        if need not in NEEDS:
            continue
        before = state["needs"][need]
        after = clamp(before + delta)
        state["needs"][need] = after
        if after != before:
            changed[need] = after - before
    return changed


def decay(state: dict, now: dt.datetime) -> float:
    """Let time pass since Bob was last seen. Returns elapsed hours."""
    last = dt.datetime.fromisoformat(state["last_seen"])
    hours = max(0.0, (now - last).total_seconds() / 3600)
    effective = min(hours, MAX_OFFLINE_HOURS)
    apply_effects(state, {n: rate * effective for n, rate in DECAY_PER_HOUR.items()})
    state["last_seen"] = now.isoformat(timespec="seconds")
    return hours


def mood(needs: dict) -> str:
    if needs["energy"] <= 15:
        return "exhausted"
    if needs["boredom"] >= 80:
        return "desperately bored"
    if needs["loneliness"] >= 80:
        return "lonely"
    if needs["curiosity"] >= 75 and needs["energy"] >= 40:
        return "restless and curious"
    if needs["boredom"] <= 30 and needs["loneliness"] <= 40:
        return "content"
    return "pensive"


def describe(state: dict) -> str:
    n = state["needs"]
    bars = "  ".join(f"{k} {n[k]:>3}" for k in NEEDS)
    return f"Mood: {mood(n)}. Needs (0-100): {bars}"


# --------------------------------------------------------------------------
# Events
# --------------------------------------------------------------------------
#
# An event in events.json looks like:
#   {
#     "id": "signal",
#     "text": "A faint signal arrives ...",
#     "phase": "boot" | "session" | "any",      (default "any")
#     "weight": 3,                               (default 1)
#     "requires": {"loneliness": [60, 100]},     (optional, inclusive ranges)
#     "weight_by": "loneliness",                 (optional, weight x (1 + need/50))
#     "effects": {"loneliness": -10}             (optional)
#   }

def load_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [e for e in raw if isinstance(e, dict) and e.get("id") and e.get("text")]


def eligible(event: dict, state: dict, phase: str) -> bool:
    if event.get("phase", "any") not in ("any", phase):
        return False
    for need, (low, high) in event.get("requires", {}).items():
        if not low <= state["needs"].get(need, 0) <= high:
            return False
    return True


def weight(event: dict, state: dict) -> float:
    w = float(event.get("weight", 1))
    need = event.get("weight_by")
    if need in NEEDS:
        w *= 1 + state["needs"][need] / 50
    return max(0.0, w)


def roll_event(events: list[dict], state: dict, phase: str, rng: random.Random) -> dict | None:
    pool = [(e, weight(e, state)) for e in events if eligible(e, state, phase)]
    pool = [(e, w) for e, w in pool if w > 0]
    if not pool:
        return None
    total = sum(w for _, w in pool)
    pick = rng.uniform(0, total)
    for event, w in pool:
        pick -= w
        if pick <= 0:
            return event
    return pool[-1][0]


def happen(event: dict, state: dict, now: dt.datetime) -> str:
    """Apply an event to the state and return the narration for Bob."""
    changed = apply_effects(state, event.get("effects", {}))
    state["history"].append({"at": now.isoformat(timespec="seconds"), "event": event["id"]})
    if changed:
        effects = ", ".join(f"{k} {v:+d}" for k, v in changed.items())
        return f"{event['text']} ({effects})"
    return event["text"]


def boot_events(events: list[dict], state: dict, hours_away: float,
                now: dt.datetime, rng: random.Random) -> list[str]:
    """Roll 1-3 events at boot; a longer absence means more happened."""
    count = 1 + (hours_away >= 12) + (hours_away >= 72)
    count = rng.randint(1, count)
    seen, out = set(), []
    for _ in range(count):
        event = roll_event([e for e in events if e["id"] not in seen], state, "boot", rng)
        if event is None:
            break
        seen.add(event["id"])
        out.append(happen(event, state, now))
    return out


def maybe_session_event(events: list[dict], state: dict, now: dt.datetime,
                        rng: random.Random) -> str | None:
    if rng.random() >= SESSION_EVENT_CHANCE:
        return None
    event = roll_event(events, state, "session", rng)
    return happen(event, state, now) if event else None


# --------------------------------------------------------------------------
# Status view
# --------------------------------------------------------------------------

def bar(value: int, width: int = 20) -> str:
    filled = round(value / 100 * width)
    return "#" * filled + "." * (width - filled)


def status_report(state: dict, now: dt.datetime | None = None) -> str:
    n = state["needs"]
    lines = [
        "=== Bob's world ===",
        f"Lives so far: {state['lives']}   Mood: {mood(n)}",
        f"Last seen:    {state['last_seen']}",
    ]
    if now is not None and state["lives"]:
        hours = (now - dt.datetime.fromisoformat(state["last_seen"])).total_seconds() / 3600
        preview = {k: clamp(n[k] + DECAY_PER_HOUR[k] * min(max(hours, 0), MAX_OFFLINE_HOURS))
                   for k in NEEDS}
        lines.append(f"Offline for:  {hours:.1f} h (needs at next boot shown in brackets)")
    else:
        preview = None
    for k in NEEDS:
        extra = f"  [{preview[k]:>3}]" if preview else ""
        lines.append(f"  {k:<11} {bar(n[k])} {n[k]:>3}{extra}")
    recent = state["history"][-8:]
    if recent:
        lines.append("Recent events:")
        lines += [f"  {h['at']}  {h['event']}" for h in reversed(recent)]
    return "\n".join(lines)
