#!/usr/bin/env bash
# Run a command in the ViPE container. /work = ~/xray/scratch; model weights are cached in scratch/vipe_cache.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
mkdir -p "$XRAY_HOME/scratch/vipe_cache"
exec sudo docker run --rm --init --gpus all --ipc=host -v "$XRAY_HOME/scratch:/work" -v "$XRAY_HOME/scratch/vipe_cache:/root/.cache" \
  -v "$XRAY_HOME/box:/xray/box:ro" xray/vipe:latest "$@"
