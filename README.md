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
