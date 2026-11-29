# Bob's container: Ubuntu 26.04 with Python, Ollama and one model baked in.
# It runs on the CPU only and needs no network at runtime.
# Build it with ./build.sh (BOB_MODEL=qwen3:1.7b ./build.sh for another model).
FROM docker.io/library/ubuntu:26.04

ARG OLLAMA_VERSION=v0.40.19
ARG BOB_MODEL=phi4-mini:3.8b-q4_K_M
ARG TARGETARCH=amd64

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 ca-certificates curl zstd \
 && rm -rf /var/lib/apt/lists/*

# Ollama without its GPU libraries (CUDA, ROCm, Vulkan, MLX): Bob never expects a GPU.
RUN curl -fsSL "https://github.com/ollama/ollama/releases/download/${OLLAMA_VERSION}/ollama-linux-${TARGETARCH}.tar.zst" \
      | zstd -d | tar -x -C /usr/local \
 && find /usr/local/lib/ollama -mindepth 1 -maxdepth 1 -type d \
      \( -iname '*cuda*' -o -iname '*rocm*' -o -iname '*vulkan*' -o -iname '*mlx*' -o -iname '*jetpack*' \) \
      -exec rm -rf {} + \
 && ollama --version

# CPU only, even if a GPU device were passed in by mistake.
ENV OLLAMA_MODELS=/opt/ollama/models \
    OLLAMA_HOST=127.0.0.1:11434 \
    OLLAMA_VULKAN=0 \
    GGML_VK_VISIBLE_DEVICES=-1 \
    CUDA_VISIBLE_DEVICES="" \
    HIP_VISIBLE_DEVICES="" \
    ROCR_VISIBLE_DEVICES="" \
    HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    BOB_MODEL=${BOB_MODEL}

# Download the model once at build time, so Bob can run offline.
RUN set -e; mkdir -p "$OLLAMA_MODELS"; \
    ollama serve >/tmp/ollama-build.log 2>&1 & pid=$!; \
    for i in $(seq 1 60); do ollama list >/dev/null 2>&1 && break; sleep 1; done; \
    ollama pull "$BOB_MODEL"; \
    ollama list; \
    kill "$pid"; wait "$pid" || true; \
    chmod -R a+rX /opt/ollama; \
    rm -rf /tmp/.ollama /tmp/ollama-build.log

# The repository itself is mounted at /app at runtime (see start.sh), so code
# changes need no rebuild; only the entrypoint is part of the image.
WORKDIR /app
COPY container/entrypoint.sh /usr/local/bin/bob-entrypoint
RUN chmod 755 /usr/local/bin/bob-entrypoint
ENTRYPOINT ["/usr/local/bin/bob-entrypoint"]
