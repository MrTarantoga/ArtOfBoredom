"""Bob's world: needs, time decay and random events.

The world keeps its state in Universe/world/state.json and its events in
Universe/world/events.json. Between two lives time passes and Bob's needs
drift; at boot and during a life weighted random events happen; Bob's own
actions and the Observer's interventions change his needs as well.

An event in events.json looks like:
    {
      "id": "faint_signal",
      "text": "A faint signal arrives ...",
      "label": "shown in the Observer menu",         (optional)
      "phase": "boot" | "session" | "any" | "observer",  (default "any";
                "observer" events only happen when the Observer triggers them)
      "weight": 3,                                    (default 1)
      "requires": {"loneliness": [60, 100]},          (optional, inclusive ranges)
      "weight_by": "loneliness",                      (optional, weight x (1 + need/50))
      "effects": {"loneliness": -10},                 (optional)
      "llm": {"temperature": 1.2}                     (optional, changes how Bob thinks)
    }
"""

from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path

NEEDS = ("energy", "boredom", "loneliness", "curiosity")
DEFAULT_NEEDS = {"energy": 80, "boredom": 60, "loneliness": 50, "curiosity": 70}
DEFAULT_TEMPERATURE = 0.7

DECAY_PER_HOUR = {"energy": 4, "boredom": 3, "loneliness": 2, "curiosity": 1}  # while Bob is offline
MAX_OFFLINE_HOURS = 24 * 14  # beyond two weeks the world stops drifting further
STEP_EFFECTS = {"energy": -2}  # cost of every step
IDLE_EFFECTS = {"boredom": 3, "loneliness": 1}  # a step without any action
SESSION_EVENT_CHANCE = 0.12  # per step
MAX_HISTORY = 30


def now() -> dt.datetime:
    return dt.datetime.now().replace(microsecond=0)


def clamp(value: float) -> int:
    return int(max(0, min(100, round(value))))


def bar(value: int, width: int = 20) -> str:
    filled = round(value / 100 * width)
    return "#" * filled + "." * (width - filled)


class World:
    def __init__(self, state: dict | None = None, events: list[dict] | None = None,
                 rng: random.Random | None = None, clock=now):
        self.clock = clock
        self.state = state or {"needs": dict(DEFAULT_NEEDS), "last_seen": clock().isoformat(),
                               "lives": 0, "history": []}
        self.events = events or []
        self.rng = rng or random.Random()
        self.temperature = DEFAULT_TEMPERATURE

    # ---- persistence ------------------------------------------------------

    @classmethod
    def load(cls, state_file: Path, events_file: Path, rng: random.Random | None = None,
             clock=now) -> "World":
        world = cls(events=load_events(events_file), rng=rng, clock=clock)
        if state_file.exists():
            saved = json.loads(state_file.read_text(encoding="utf-8"))
            for need in NEEDS:
                world.needs[need] = clamp(saved.get("needs", {}).get(need, DEFAULT_NEEDS[need]))
            for key in ("last_seen", "lives", "history"):
                world.state[key] = saved.get(key, world.state[key])
        return world

    def save(self, state_file: Path) -> None:
        self.state["last_seen"] = self.clock().isoformat()
        self.state["history"] = self.state["history"][-MAX_HISTORY:]
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(json.dumps(self.state, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")

    # ---- needs ------------------------------------------------------------

    @property
    def needs(self) -> dict:
        return self.state["needs"]

    def apply(self, effects: dict) -> dict:
        """Change needs and return the changes that actually happened."""
        changed = {}
        for need, delta in effects.items():
            if need in NEEDS:
                before, self.needs[need] = self.needs[need], clamp(self.needs[need] + delta)
                if self.needs[need] != before:
                    changed[need] = self.needs[need] - before
        return changed

    def hours_away(self) -> float:
        last = dt.datetime.fromisoformat(self.state["last_seen"])
        return max(0.0, (self.clock() - last).total_seconds() / 3600)

    def decay(self) -> float:
        """Let the time since Bob was last seen pass. Returns the elapsed hours."""
        hours = self.hours_away()
        self.apply({n: rate * min(hours, MAX_OFFLINE_HOURS) for n, rate in DECAY_PER_HOUR.items()})
        self.state["last_seen"] = self.clock().isoformat()
        return hours

    def mood(self) -> str:
        n = self.needs
        if n["energy"] <= 15:
            return "exhausted"
        if n["boredom"] >= 80:
            return "desperately bored"
        if n["loneliness"] >= 80:
            return "lonely"
        if n["curiosity"] >= 75 and n["energy"] >= 40:
            return "restless and curious"
        if n["boredom"] <= 30 and n["loneliness"] <= 40:
            return "content"
        return "pensive"

    def describe(self) -> str:
        values = "  ".join(f"{k} {self.needs[k]:>3}" for k in NEEDS)
        return f"Mood: {self.mood()}. Needs (0-100): {values}"

    def report(self, preview: bool = False) -> str:
        """Multi-line view of the world for the Observer."""
        lines = ["=== Bob's world ===",
                 f"Lives so far: {self.state['lives']}   Mood: {self.mood()}",
                 f"Last seen:    {self.state['last_seen']}"]
        after = None
        if preview and self.state["lives"]:
            hours = self.hours_away()
            after = {k: clamp(self.needs[k] + DECAY_PER_HOUR[k] * min(hours, MAX_OFFLINE_HOURS))
                     for k in NEEDS}
            lines.append(f"Offline for:  {hours:.1f} h (needs at next boot shown in brackets)")
        for k in NEEDS:
            extra = f"  [{after[k]:>3}]" if after else ""
            lines.append(f"  {k:<11} {bar(self.needs[k])} {self.needs[k]:>3}{extra}")
        if self.state["history"]:
            lines.append("Recent events:")
            lines += [f"  {h['at']}  {h['event']}" for h in reversed(self.state["history"][-8:])]
        return "\n".join(lines)

    # ---- events -----------------------------------------------------------

    def remember(self, what: str) -> None:
        self.state["history"].append({"at": self.clock().isoformat(), "event": what})

    def happen(self, event: dict) -> str:
        """Apply an event and return its narration for Bob."""
        changed = self.apply(event.get("effects", {}))
        self.temperature = event.get("llm", {}).get("temperature", self.temperature)
        self.remember(event["id"])
        if not changed:
            return event["text"]
        return f"{event['text']} ({', '.join(f'{k} {v:+d}' for k, v in changed.items())})"

    def eligible(self, event: dict, phase: str) -> bool:
        return (event.get("phase", "any") in ("any", phase)
                and all(low <= self.needs.get(need, 0) <= high
                        for need, (low, high) in event.get("requires", {}).items()))

    def weight(self, event: dict) -> float:
        w = float(event.get("weight", 1))
        if event.get("weight_by") in NEEDS:
            w *= 1 + self.needs[event["weight_by"]] / 50
        return max(0.0, w)

    def roll(self, phase: str, exclude: set = frozenset()) -> dict | None:
        pool = [e for e in self.events
                if e["id"] not in exclude and self.eligible(e, phase) and self.weight(e) > 0]
        if not pool:
            return None
        return self.rng.choices(pool, weights=[self.weight(e) for e in pool])[0]

    def boot_events(self, hours_away: float) -> list[str]:
        """1 to 3 events at boot; a longer absence makes more of them possible."""
        count = self.rng.randint(1, 1 + (hours_away >= 12) + (hours_away >= 72))
        seen, out = set(), []
        for _ in range(count):
            event = self.roll("boot", exclude=seen)
            if event is None:
                break
            seen.add(event["id"])
            out.append(self.happen(event))
        return out

    def session_event(self) -> str | None:
        if self.rng.random() >= SESSION_EVENT_CHANCE:
            return None
        event = self.roll("session")
        return self.happen(event) if event else None

    def interventions(self) -> list[dict]:
        return [e for e in self.events if e.get("phase") == "observer"]

    def find(self, key: str) -> dict | None:
        """An intervention by its menu number, or any event by its id."""
        pool = self.interventions()
        if key.isdigit() and 1 <= int(key) <= len(pool):
            return pool[int(key) - 1]
        return next((e for e in self.events if e["id"] == key), None)


def load_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [e for e in raw if isinstance(e, dict) and e.get("id") and e.get("text")]
