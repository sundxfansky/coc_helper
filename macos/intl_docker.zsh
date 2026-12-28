# Source from the repository root.
export PATH="$PWD/.tools/docker-local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export COLIMA_HOME="$HOME/.local/share/cochelper/vm"
export DOCKER_CONFIG="$PWD/.tools/docker-local/config"
unset DOCKER_CONTEXT DOCKER_HOST
# Colima falls back to ~/.colima when COLIMA_HOME does not exist.
mkdir -p "$COLIMA_HOME"
if [[ ${1:-} == stop ]]; then
    exec colima stop
fi
if ! colima status >/dev/null 2>&1; then
    colima start --runtime docker --vm-type vz --cpu 2 --memory 2 --disk 12 --binfmt=true \
      --mount "$PWD/.tools/intl-inputs/190032019/lib/x86_64" --mount "$PWD/.tools/intl-inputs/190032019/assets" \
      --mount "$PWD/macos/builds/nathannt" --mount "$PWD/.tools/docker-probe/bin" \
      --ssh-config=false --activate=false --port-forwarder none
fi
export DOCKER_HOST="unix://$COLIMA_HOME/default/docker.sock"
