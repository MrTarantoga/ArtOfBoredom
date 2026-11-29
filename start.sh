#!/usr/bin/env bash
# Start Bob: make sure Ollama runs and the model is there, then boot Bob.
#   ./start.sh           run one life
#   ./start.sh status    show the state of the world
# Settings come from the environment, e.g. BOB_MODEL=qwen3:1.7b ./start.sh
set -euo pipefail
cd "$(dirname "$0")"

MODEL="${BOB_MODEL:-qwen3:0.6b}"
export BOB_MODEL="$MODEL"
PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || { echo "Python 3 is missing. Install it from https://www.python.org/downloads/"; exit 1; }

if [ "${1:-}" = "status" ]; then
  exec "$PY" bob.py status
fi

command -v ollama >/dev/null || { echo "Ollama is missing. Install it from https://ollama.com/download"; exit 1; }

if ! ollama list >/dev/null 2>&1; then
  echo "Starting Ollama in the background (log: ${TMPDIR:-/tmp}/bob-ollama.log) ..."
  # Vulkan (integrated GPUs such as Intel Iris Xe) often hangs or returns garbage; CUDA/ROCm
  # are unaffected. OLLAMA_VULKAN=0 alone does not stop Ollama 0.24 from using Vulkan, hiding
  # the Vulkan devices does. Set OLLAMA_VULKAN=1 to try Vulkan anyway.
  if [ "${OLLAMA_VULKAN:-0}" = "1" ]; then
    nohup ollama serve >"${TMPDIR:-/tmp}/bob-ollama.log" 2>&1 &
  else
    OLLAMA_VULKAN=0 GGML_VK_VISIBLE_DEVICES=-1 nohup ollama serve >"${TMPDIR:-/tmp}/bob-ollama.log" 2>&1 &
  fi
  for _ in $(seq 1 30); do
    ollama list >/dev/null 2>&1 && break
    sleep 1
  done
  ollama list >/dev/null 2>&1 || { echo "Ollama did not start, see the log."; exit 1; }
fi

if ! ollama list | awk 'NR>1 {print $1}' | grep -qx "$MODEL"; then
  echo "Downloading $MODEL once ..."
  ollama pull "$MODEL"
fi

exec "$PY" bob.py "$@"
