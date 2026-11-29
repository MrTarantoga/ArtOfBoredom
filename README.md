# Maybe these are simply experiments with AI, exploring possibilities. Maybe they are a mirror.

Let’s jump down into the rabbit hole and see what we can pull out from the depths :)
## Waking Bob up

Bob runs exclusively on a small local model via [Ollama](https://ollama.com). No cloud API and no API key are involved, and the runner only needs Python 3.10+ and its standard library.

Install [Ollama](https://ollama.com/download), then:

```sh
./start.sh          # Linux / macOS
start.bat           # Windows
```

The start script launches Ollama if it is not running, downloads the model once and boots Bob. `./start.sh status` (or `python3 bob.py status`) shows the current state of the world.

**Model:** the default is `qwen3:0.6b`, about 520 MB on disk and well under 1 GB of RAM with the default 4096-token context. It is one of the smallest current models that can call tools, and it runs on a CPU. Its thinking mode is switched off to save time and memory. If Bob acts too confused, try `BOB_MODEL=qwen3:1.7b ./start.sh` (about 1.4 GB).

`Universe/Bob-1.md` becomes Bob's system prompt and `Universe/` is his world. His tools (`list_files`, `read_file`, `write_file`, `write_diary`, `rest`, `end_session`) cannot reach anything outside that folder, and `Bob-1.md` and the world files are read-only for him. Diary entries land in `Universe/diary/YYYY-MM-DD.md`; commit them so the next Bob remembers.

| Variable      | Default                  | Meaning                         |
|---------------|--------------------------|---------------------------------|
| `BOB_MODEL`   | `qwen3:0.6b`             | Any Ollama model with tool support, e.g. `qwen3:1.7b`, `llama3.2:1b` |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server                   |
| `OLLAMA_VULKAN` | `0` (set by `start.sh`) | `1` lets an Ollama started by `start.sh` use Vulkan GPUs; integrated GPUs often hang. A server you start yourself needs `GGML_VK_VISIBLE_DEVICES=-1 ollama serve` |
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
| `bob.py` | Command line and the life loop: boot, steps, end |
| `settings.py` | All paths and settings (environment variables) |
| `llm.py` | Minimal Ollama client |
| `tools.py` | Bob's tools; each `@tool` defines its description, parameters and effect on his needs |
| `world.py` | `World`: needs, time decay, random events, status view |
| `observer.py` | Your interventions before each step |

Run the tests with `python3 -m unittest discover -s tests`. GitHub Actions runs them on every push and pull request, plus a short smoke test of six steps against the real `qwen3:0.6b`.
