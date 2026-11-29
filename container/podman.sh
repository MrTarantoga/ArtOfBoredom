# Shared by build.sh and start.sh: find Podman and name the image for a model.
# Inside a Fedora toolbox Podman lives on the host, so it is called through flatpak-spawn.

if command -v podman >/dev/null 2>&1; then
  PODMAN=(podman)
elif [ -f /run/.toolboxenv ] && command -v flatpak-spawn >/dev/null 2>&1; then
  PODMAN=(flatpak-spawn --host podman)
else
  echo "Podman is missing. Install it from https://podman.io/docs/installation"
  exit 1
fi

MODEL="${BOB_MODEL:-phi4-mini:3.8b-q4_K_M}"
IMAGE="localhost/artofboredom-bob:$(printf '%s' "$MODEL" | tr ':/' '--')"
