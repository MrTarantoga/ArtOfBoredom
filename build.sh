#!/usr/bin/env bash
# Build Bob's container (Ubuntu 26.04, Ollama and the model inside, CPU only).
#   ./build.sh                          image with the default model phi4-mini:3.8b-q4_K_M
#   BOB_MODEL=qwen3:1.7b ./build.sh     image with another model
#   OLLAMA_VERSION=v0.40.19 ./build.sh  pin another Ollama release
set -euo pipefail
cd "$(dirname "$0")"
source container/podman.sh

args=(--build-arg "BOB_MODEL=$MODEL")
[ -n "${OLLAMA_VERSION:-}" ] && args+=(--build-arg "OLLAMA_VERSION=$OLLAMA_VERSION")

echo "Building $IMAGE (model $MODEL) ..."
"${PODMAN[@]}" build "${args[@]}" -t "$IMAGE" -f "$PWD/Containerfile" "$PWD"
echo "Done. Start Bob with: BOB_MODEL=$MODEL ./start.sh"
