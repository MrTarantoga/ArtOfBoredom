#!/usr/bin/env python3
"""Boot Bob on a small local Ollama model.

Bob runs exclusively on a local Ollama instance: no cloud API, no API key,
only the Python standard library. Bob-1.md is his system prompt and the
Universe/ folder is his world.

    ./start.sh                 start Ollama if needed, pull the model, run Bob
    python3 bob.py             run one life of Bob
    python3 bob.py status      show the current state of the world

Modules: settings (paths and environment), llm (Ollama client), tools
(what Bob can do), world (needs and events), observer (your interventions).
"""

from __future__ import annotations

import json
import random
import sys

import llm
import observer
import settings
import tools
from world import IDLE_EFFECTS, STEP_EFFECTS, World, now


def boot_message(world: World, hours_away: float, happenings: list[str]) -> str:
    diaries = sorted(settings.DIARY_DIR.glob("*.md"))
    memory = (f"Your latest diary file is diary/{diaries[-1].name}. Read it first."
              if diaries else "No diary exists yet. This may be your first life.")
    lives = world.state["lives"]
    away = (f"You were gone for {hours_away:.1f} hours. This is life number {lives}."
            if lives > 1 else "This is your very first life.")
    events = "\n".join(f"- {h}" for h in happenings) or "- Nothing worth noting."
    return (
        f"[Boot] It is {now():%A, %Y-%m-%d %H:%M}. You are awake.\n{away}\n"
        f"Your budget for this life is {settings.STEPS} steps. Each answer you give costs one step "
        "and some energy. If your energy reaches 0, you collapse and this life ends.\n"
        f"{memory}\n\n"
        f"While you were gone:\n{events}\n\n"
        f"{world.describe()}\n"
        "Your actions change your needs: creating things fights boredom, writing your diary "
        "eases loneliness, resting restores energy. The world itself is not entirely predictable.\n\n"
        f"Your world contains:\n{tools.list_files('.')}\n\n"
        "Act through your tools. Before your budget runs out, write in your diary "
        "so the next Bob remembers you."
    )


def say(prefix: str, text: str) -> None:
    if text and text.strip():
        print(f"{prefix} {text.strip()}\n", flush=True)


def live(world: World, messages: list[dict]) -> str:
    """Run one life step by step. Returns how it ended."""
    notes: list[str] = []  # what the world tells Bob before his next step
    seen = tools.snapshot()  # his world as Bob last left it
    external: list[str] = []  # changes Bob did not make, told before his next step
    for step in range(1, settings.STEPS + 1):
        print(f"[{step}/{settings.STEPS}] {world.describe()}", flush=True)
        action = observer.intervene(world, settings.WAIT)
        if action.end:
            return "The Observer ended this life."
        notes += action.notes
        external.append(tools.changes(seen, tools.snapshot()))  # e.g. files the Observer dropped in
        changed = "; ".join(c for c in external if c)
        external = []
        if changed:
            say("  * World:", f"Something changed that Bob did not do ({changed}).")
            notes.append(f"Something changed in your world that you did not do ({changed}). Have a look.")
        seen = tools.snapshot()
        if notes:
            messages.append({"role": "user", "content": "[World] " + " ".join(notes)})
            notes = []

        reply = llm.chat(messages, tools.specs(), world.temperature)
        external.append(tools.changes(seen, tools.snapshot()))  # changed while Bob was thinking
        messages.append(reply)
        say("Bob:", reply.get("content", ""))
        world.apply(STEP_EFFECTS)

        calls = reply.get("tool_calls") or []
        if not calls:
            world.apply(IDLE_EFFECTS)
            notes.append("Nothing happens. Use a tool to act.")
        for call in calls:
            name, args = call["function"].get("name", ""), call["function"].get("arguments", {})
            result = tools.call(name, args)
            say(f"   -> {name}({json.dumps(args, ensure_ascii=False)[:200]}):", result[:500])
            messages.append({"role": "tool", "content": result, "tool_name": name})
            if name == "end_session":
                return "Bob ended the session."
            world.apply(tools.TOOLS.get(name, {}).get("effects", {}))
        seen = tools.snapshot()

        happening = world.session_event()
        if happening:
            say("  * World:", happening)
            notes.append(happening)
        if world.needs["energy"] <= 0:
            return "Bob's energy is gone. Bob collapses, and this life ends."

        left = settings.STEPS - step
        if left == 3:
            notes.append("Only 3 steps left. Write your diary now if you want to be remembered.")
        if notes or step % 5 == 0:
            notes.append(f"{left} steps left. {world.describe()}")
    return "Budget used up. Bob ceases to exist until the next boot."


def run() -> None:
    llm.check()
    world = World.load(settings.STATE_FILE, settings.EVENTS_FILE, random.Random(settings.SEED))
    hours_away = world.decay()
    world.state["lives"] += 1
    happenings = world.boot_events(hours_away)

    print(f"Bob wakes up on {settings.MODEL} ({settings.HOST}), "
          f"budget {settings.STEPS} steps, life {world.state['lives']}.")
    for h in happenings:
        print(f"  * {h}")
    print(flush=True)

    messages = [
        {"role": "system", "content": settings.BOOT_PROMPT.read_text(encoding="utf-8")},
        {"role": "user", "content": boot_message(world, hours_away, happenings)},
    ]
    try:
        print(live(world, messages))
    except KeyboardInterrupt:
        print("\nThe Observer interrupted the session.")
    finally:
        world.save(settings.STATE_FILE)
        print("\n" + world.report())


def main(argv: list[str]) -> None:
    if argv == ["status"]:
        print(World.load(settings.STATE_FILE, settings.EVENTS_FILE).report(preview=True))
    elif argv:
        sys.exit("Usage: python3 bob.py [status]")
    else:
        run()


if __name__ == "__main__":
    main(sys.argv[1:])
