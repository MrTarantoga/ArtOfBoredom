# Maybe these are simply experiments with AI, exploring possibilities. Maybe they are a mirror.

Let’s jump down into the rabbit hole and see what we can pull out from the depths :)
## Waking Bob up

Bob runs exclusively on a small local model via [Ollama](https://ollama.com). No cloud API and no API key are involved. He lives in a [Podman](https://podman.io/docs/installation) container: Ubuntu 26.04 with Python, Ollama and the model inside. It runs on the CPU only (Ollama's GPU libraries are removed) and has no network at runtime. The repository is mounted read-only at `/app`, so Bob runs the code of your checkout without a rebuild. Only `Universe/` is writable, with `Bob-1.md` and `events.json` read-only.

```sh
./build.sh          # build the image once (downloads Ollama and the model, about 4 GB)
./start.sh          # run one life of Bob in the container
./start.sh status   # show the current state of the world
```

`start.sh` builds the image itself if it is missing. Each model gets its own image, e.g. `BOB_MODEL=qwen3:1.7b ./build.sh` and then `BOB_MODEL=qwen3:1.7b ./start.sh`. Inside a Fedora toolbox both scripts use the host's Podman through `flatpak-spawn`.

**Model:** the default is `phi4-mini:3.8b-q4_K_M`, Microsoft's Phi-4-mini with 3.8 billion parameters in Q4_K_M quantisation. It takes about 2.3 GB on disk and roughly 3 to 4 GB of RAM with the default 4096-token context, supports tool calling and runs on a CPU. Smaller and faster alternatives are `qwen3:1.7b` (about 1.4 GB) and `qwen3:0.6b` (about 520 MB); for Qwen 3 models the thinking mode is switched off to save time and memory. Phi-4-mini writes its tool calls as JSON text instead of real tool calls, so for it Bob's system prompt gets a short example of the format and `llm.py` turns such text into tool calls.

`Universe/Bob-1.md` becomes Bob's system prompt and `Universe/` is his world. His tools (`list_files`, `read_file`, `write_file`, `write_diary`, `rest`, `end_session`) cannot reach anything outside that folder, and `Bob-1.md` and the world files are read-only for him. Diary entries land in `Universe/diary/YYYY-MM-DD.md`; commit them so the next Bob remembers.

| Variable      | Default                  | Meaning                         |
|---------------|--------------------------|---------------------------------|
| `BOB_MODEL`   | `phi4-mini:3.8b-q4_K_M`  | Any Ollama model with tool support, e.g. `qwen3:1.7b`, `llama3.2:1b`; picks the image to build and run |
| `OLLAMA_VERSION` | `v0.40.19`            | Ollama release baked into the image by `build.sh` |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server, only when running `bob.py` without the container |
| `BOB_STEPS`   | `25`                     | Bob's budget: answers per life  |
| `BOB_NUM_CTX` | `4096`                   | Context window in tokens (more costs RAM) |
| `BOB_WAIT`    | `3`                      | Seconds the Observer gets before each step, `0` = never ask |
| `BOB_SEED`    | random                   | Seed for the world's dice, for reproducible lives |
| `BOB_THINK`   | off                      | `1` lets thinking models think (slower) |

## Intervening as the Observer

Before every step Bob's needs are shown and you get 3 seconds. Without input the step runs on its own.

- **Enter** opens the menu of interventions and waits for you.
- **A number or event id** (typed right away or in the menu) triggers it: catastrophes like `power_outage` or `solar_storm`, problems like `overheating` or `visitor`, or mood changes like `mood_melancholy`, `mood_euphoria`, `mood_paranoia` and `mood_serenity`. Mood changes also change how the model thinks (its sampling temperature), not just what Bob is told. Any other event id from `events.json` works as well.
- **`! <text>`** lets Bob experience a situation you describe yourself.
- **`s`** shows the full state, **`q`** ends this life.

You can also drop files into `Universe/` (or change or delete them) while Bob runs, for example a letter in `Universe/world/`. Before his next step Bob is told what changed that he did not do himself.

Interventions live in `Universe/world/events.json` with `"phase": "observer"`, so you can add your own (optionally with `"llm": {"temperature": 1.2}`).

## Bob's needs and the world's moods

Bob is a bit like a Tamagotchi now. `world.py` keeps his state in `Universe/world/state.json` (created on first boot):

- **Needs** from 0 to 100: `energy`, `boredom`, `loneliness`, `curiosity`. They drift while Bob does not exist: per hour offline he regains 4 energy and gains 3 boredom, 2 loneliness and 1 curiosity (capped at two weeks).
- **His actions feed back**: every step costs 2 energy, writing files fights boredom, the diary eases loneliness, the new `rest` tool restores energy but is boring, doing nothing makes it worse. At 0 energy Bob collapses and the life ends early.
- **Random events** come from `Universe/world/events.json`: 1 to 3 at boot (more after a long absence) and a 12 % chance per step during a session. Each event has a `phase` (`boot`, `session`, `any`, or `observer` for manual interventions), a `weight`, optional `requires` ranges and a `weight_by` need that makes it likelier, plus `effects` on his needs. Add your own events there.
- Bob sees his mood and needs at boot and every few steps. He can read the state and the catalog but cannot change them.

## Code layout

| File | Purpose |
|------|---------|
| `build.sh`, `start.sh` | Build and run Bob's container (`Containerfile`, `container/`) |
| `bob.py` | Command line and the life loop: boot, steps, end |
| `settings.py` | All paths and settings (environment variables) |
| `llm.py` | Minimal Ollama client |
| `tools.py` | Bob's tools; each `@tool` defines its description, parameters and effect on his needs |
| `world.py` | `World`: needs, time decay, random events, status view |
| `observer.py` | Your interventions before each step |

Run the tests with `python3 -m unittest discover -s tests`. GitHub Actions runs them on every push and pull request, plus a short smoke test of six steps against the real `phi4-mini:3.8b-q4_K_M` in the container.
