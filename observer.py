"""The Observer's console: intervene in Bob's world between two steps.

Before every step you get a few seconds (BOB_WAIT, default 3). Press Enter
to open the menu, or type a command and press Enter right away. Without
input the step runs on its own.

Commands:
    <number> or <id>   trigger an intervention, or any event from events.json
    ! <text>           describe your own situation, Bob experiences it
    s                  show the full state of the world
    q                  end this life
    (empty)            continue
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

from world import World


@dataclass
class Action:
    notes: list[str] = field(default_factory=list)  # what Bob experiences
    end: bool = False


def menu(world: World) -> str:
    lines = ["Interventions:"]
    lines += [f"  {i:>2}  {e['id']:<18} {e.get('label', '')}"
              for i, e in enumerate(world.interventions(), 1)]
    lines += ["Any other event id from events.json works too.",
              "  s = status   ! <text> = your own situation   q = end life   Enter = continue"]
    return "\n".join(lines)


def apply_command(cmd: str, world: World) -> tuple[Action, str]:
    """Apply one command. Returns the action for Bob and feedback for the Observer."""
    cmd = cmd.strip()
    if not cmd:
        return Action(), ""
    if cmd.lower() == "q":
        return Action(end=True), "Ending this life."
    if cmd.lower() == "s":
        return Action(), world.report()
    if cmd.startswith("!"):
        text = cmd[1:].strip()
        if not text:
            return Action(), "Describe the situation after the '!'."
        world.remember("observer: " + text[:60])
        return Action(notes=[text]), f"Bob will experience: {text}"
    event = world.find(cmd)
    if event is None:
        return Action(), f"Unknown command '{cmd}'.\n{menu(world)}"
    text = world.happen(event)
    llm = f" [temperature now {world.temperature}]" if "llm" in event else ""
    return Action(notes=[text]), f"Triggered {event['id']}: {text}{llm}"


def _read_line(timeout: float) -> str | None:
    """A line typed within the timeout, or None if nothing was typed."""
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

    if not select.select([sys.stdin], [], [], timeout)[0]:
        return None
    return sys.stdin.readline() or None


def intervene(world: World, wait: float) -> Action:
    """Give the Observer `wait` seconds to intervene before the next step."""
    if wait <= 0 or not sys.stdin.isatty():
        return Action()
    print(f"  Observer: Enter = menu, or type a command ({wait:g}s) ... ", end="", flush=True)
    line = _read_line(wait)
    if line is None:
        print("(no input, continuing)")
        return Action()
    if not line.strip():  # Enter alone opens the menu and waits without a timeout
        print(menu(world))
        line = input("  observer> ")

    result = Action()
    while line.strip():
        action, feedback = apply_command(line, world)
        print("  " + feedback.replace("\n", "\n  "))
        result.notes += action.notes
        if action.end:
            result.end = True
            break
        line = input("  observer> (Enter = continue) ")
    return result
