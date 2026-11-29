#!/usr/bin/env bash
# Start Bob in his Podman container (Ollama and the model inside, CPU only, no network).
# The repository is mounted read-only at /app, Universe/ is writable.
#   ./start.sh           run one life
#   ./start.sh status    show the state of the world
# Settings come from the environment, e.g. BOB_MODEL=qwen3:1.7b BOB_STEPS=10 ./start.sh
# The image is built with ./build.sh; start.sh builds it once if it is missing.
set -euo pipefail
cd "$(dirname "$0")"
source container/podman.sh

if ! "${PODMAN[@]}" image exists "$IMAGE"; then
  echo "No container image for $MODEL yet, building it once ..."
  ./build.sh
fi

U="$PWD/Universe"

run=(run --rm --init
     --network none                      # Bob and Ollama talk over the container's own loopback
     --userns keep-id                    # files Bob writes belong to you
     --read-only --cap-drop all --security-opt no-new-privileges
     -e HOME=/tmp
     -v "$PWD:/app:ro,z"                 # the whole repository, read-only: code runs from your checkout
     -v "$U:/app/Universe:z"             # his world, the only folder he can write to
     -v "$U/Bob-1.md:/app/Universe/Bob-1.md:ro,z"
     -v "$U/world/events.json:/app/Universe/world/events.json:ro,z")

# Bob lives in your time zone, not UTC: diary times and his time away depend on it.
[ -e /etc/localtime ] && run+=(-v /etc/localtime:/etc/localtime:ro)

# Pass Bob's settings through (BOB_MODEL is fixed by the image).
for var in BOB_STEPS BOB_NUM_CTX BOB_WAIT BOB_SEED BOB_THINK; do
  [ -n "${!var:-}" ] && run+=(-e "$var=${!var}")
done

# The Observer prompt needs a terminal.
[ -t 0 ] && [ -t 1 ] && run+=(-it)

exec "${PODMAN[@]}" "${run[@]}" "$IMAGE" "$@"
