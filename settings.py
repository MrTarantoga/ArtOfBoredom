"""All paths and settings in one place.

Every setting can be overridden with an environment variable:

    BOB_MODEL      Ollama model                      (default: phi4-mini:3.8b-q4_K_M)
    OLLAMA_HOST    Ollama server address             (default: http://localhost:11434)
    BOB_STEPS      Step budget for one life          (default: 25)
    BOB_NUM_CTX    Context window in tokens          (default: 4096)
    BOB_WAIT       Seconds to wait for the Observer  (default: 3, 0 = never ask)
    BOB_SEED       Seed for the world's dice         (default: random)
    BOB_THINK      "1" lets thinking models think    (default: off, saves time and memory)
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UNIVERSE = ROOT / "Universe"
BOOT_PROMPT = UNIVERSE / "Bob-1.md"
DIARY_DIR = UNIVERSE / "diary"
STATE_FILE = UNIVERSE / "world" / "state.json"
EVENTS_FILE = UNIVERSE / "world" / "events.json"

# Files Bob may read but never change: the Observer's letter and the laws of his world.
PROTECTED = {BOOT_PROMPT, STATE_FILE, EVENTS_FILE}

# phi4-mini:3.8b-q4_K_M: Phi-4-mini 3.8B, Q4_K_M quantised, about 2.3 GB on disk, runs on a CPU, supports tool calling.
MODEL = os.environ.get("BOB_MODEL", "phi4-mini:3.8b-q4_K_M")
HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
if not HOST.startswith("http"):
    HOST = "http://" + HOST
STEPS = int(os.environ.get("BOB_STEPS", "25"))
NUM_CTX = int(os.environ.get("BOB_NUM_CTX", "4096"))
WAIT = float(os.environ.get("BOB_WAIT", "3"))
SEED = os.environ.get("BOB_SEED")
THINK = os.environ.get("BOB_THINK") == "1"
