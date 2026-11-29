# Maybe these are simply experiments with AI, exploring possibilities. Maybe they are a mirror.

Let’s jump down into the rabbit hole and see what we can pull out from the depths :)
## Waking Bob up

Bob runs exclusively on a small local model via [Ollama](https://ollama.com). No cloud API and no API key are involved, and the runner only needs the Python standard library.

```sh
ollama pull qwen2.5:1.5b   # ~1 GB, runs on CPU
python3 bob.py
```

`Universe/Bob-1.md` becomes Bob's system prompt and `Universe/` is his world. His tools (`list_files`, `read_file`, `write_file`, `write_diary`, `end_session`) cannot reach anything outside that folder, and the Observer's letter `Bob-1.md` is read-only for him. Diary entries land in `Universe/diary/YYYY-MM-DD.md`; commit them so the next Bob remembers.

| Variable      | Default                  | Meaning                         |
|---------------|--------------------------|---------------------------------|
| `BOB_MODEL`   | `qwen2.5:1.5b`           | Any Ollama model with tool support, e.g. `qwen2.5:3b`, `llama3.2:3b`, `qwen3:1.7b` |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server                   |
| `BOB_STEPS`   | `25`                     | Bob's budget: answers per life  |
| `BOB_NUM_CTX` | `8192`                   | Context window in tokens        |
| `BOB_SEED`    | random                   | Seed for the world's dice, for reproducible lives |

## Bob's needs and the world's moods

Bob is a bit like a Tamagotchi now. `world.py` keeps his state in `Universe/world/state.json` (created on first boot):

- **Needs** from 0 to 100: `energy`, `boredom`, `loneliness`, `curiosity`. They drift while Bob does not exist: per hour offline he regains 4 energy and gains 3 boredom, 2 loneliness and 1 curiosity (capped at two weeks).
- **His actions feed back**: every step costs 2 energy, writing files fights boredom, the diary eases loneliness, the new `rest` tool restores energy but is boring, doing nothing makes it worse. At 0 energy Bob collapses and the life ends early.
- **Random events** come from `Universe/world/events.json`: 1 to 3 at boot (more after a long absence) and a 12 % chance per step during a session. Each event has a `phase` (`boot`, `session`, `any`), a `weight`, optional `requires` ranges and a `weight_by` need that makes it likelier, plus `effects` on his needs. Add your own events there.
- Bob sees his mood and needs at boot and every few steps. He can read the state and the catalog but cannot change them.

Run the tests with `python3 -m unittest discover -s tests`.
