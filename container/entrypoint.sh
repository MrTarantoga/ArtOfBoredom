#!/bin/sh
# Inside Bob's container: start Ollama on the container's own loopback, then boot Bob.
set -eu

if [ "${1:-}" != "status" ]; then
  ollama serve >/tmp/ollama.log 2>&1 &
  i=0
  until ollama list >/dev/null 2>&1; do
    i=$((i + 1))
    if [ "$i" -ge 60 ]; then
      echo "Ollama did not start inside the container:" >&2
      cat /tmp/ollama.log >&2
      exit 1
    fi
    sleep 1
  done
fi

exec python3 /app/bob.py "$@"
