"""The Observer's console: intervene in Bob's world between two steps.

Before every step you get a few seconds (BOB_WAIT, default 3). Press
Enter to open the menu, or type a command and press Enter right away.
Without input the step runs on its own.

Commands:
    <number> or <id>   trigger an intervention or any event from events.json
    s                  show the full state of the world
    ! <text>           describe your own situation, Bob experiences it
    q                  end this life
    (empty)            continue
"""

from __future__ import annotations

import datetime as dt
import os
import sys
from dataclasses import dataclass, field

import world


@dataclass
class Action:
    notes: list[str] = field(default_factory=list)
    end: bool = False


def interventions(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("phase") == "observer"]


def menu(events: list[dict]) -> str:
    lines = ["Interventions:"]
    for i, e in enumerate(interventions(events), 1):
        lines.append(f"  {i:>2}  {e['id']:<18} {e.get('label', '')}")
    lines.append("Any other event id from events.json works too.")
    lines.append("  s = status   ! <text> = your own situation   q = end life   Enter = continue")
    return "\n".join(lines)


def trigger(event: dict, state: dict, llm: dict) -> str:
    text = world.happen(event, state, dt.datetime.now())
    for key, value in event.get("llm", {}).items():
        llm[key] = value
    return text


def apply_command(cmd: str, events: list[dict], state: dict, llm: dict) -> tuple[Action, str]:
    """Apply one command. Returns the action for Bob and feedback for the Observer."""
    cmd = cmd.strip()
    if not cmd:
        return Action(), ""
    if cmd.lower() == "q":
        return Action(end=True), "Ending this life."
    if cmd.lower() == "s":
        return Action(), world.status_report(state, now=None)
    if cmd.startswith("!"):
        text = cmd[1:].strip()
        if not text:
            return Action(), "Describe the situation after the '!'."
        state["history"].append({"at": dt.datetime.now().isoformat(timespec="seconds"),
                                 "event": "observer: " + text[:60]})
        return Action(notes=[text]), f"Bob will experience: {text}"

    pool = interventions(events)
    event = None
    if cmd.isdigit() and 1 <= int(cmd) <= len(pool):
        event = pool[int(cmd) - 1]
    else:
        event = next((e for e in events if e["id"] == cmd), None)
    if event is None:
        return Action(), f"Unknown command '{cmd}'.\n{menu(events)}"
    text = trigger(event, state, llm)
    extra = f" [LLM: {', '.join(f'{k}={v}' for k, v in event['llm'].items())}]" if event.get("llm") else ""
    return Action(notes=[text]), f"Triggered {event['id']}: {text}{extra}"


# --------------------------------------------------------------------------
# Input with timeout
# --------------------------------------------------------------------------

def _read_line_with_timeout(timeout: float) -> str | None:
    """Return a line typed within the timeout, or None if nothing was typed."""
    if os.name == "nt":
        import msvcrt
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                return input()  # someone is typing: wait for Enter
            time.sleep(0.05)
        return None

    import select

    ready, _, _ = select.select([sys.stdin], [], [], timeout)
    if not ready:
        return None
    line = sys.stdin.readline()
    return line if line else None


def intervene(wait: float, events: list[dict], state: dict, llm: dict) -> Action:
    if wait <= 0 or not sys.stdin.isatty():
        return Action()
    print(f"  Observer: Enter = menu, or type a command ({wait:g}s) ... ", end="", flush=True)
    line = _read_line_with_timeout(wait)
    if line is None:
        print("(no input, continuing)")
        return Action()

    combined = Action()
    if not line.strip():  # Enter alone opens the menu and waits without timeout
        print(menu(events))
        line = input("  observer> ")
    while True:
        action, feedback = apply_command(line, events, state, llm)
        if feedback:
            print("  " + feedback.replace("\n", "\n  "))
        combined.notes += action.notes
        if action.end:
            combined.end = True
            return combined
        if not line.strip():
            return combined
        line = input("  observer> (Enter = continue) ")
