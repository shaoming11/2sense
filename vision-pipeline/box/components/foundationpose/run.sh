#!/usr/bin/env bash
# Run a command inside the FoundationPose container with the GPU and its weights mounted.
#
# Inside the container:
#   /opt/FoundationPose    the code (working directory); weights/ is mounted
#   /work                  ~/xray/scratch on the box (root disk)
#   /data                  ~/xray/datasets, read-only
#   /xray/foundationpose   this folder, read-only
#   /xray/pipeline         pipeline/ in the repo, read-only
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mounts=(
  -v "$XRAY_FS/weights/foundationpose/weights:/opt/FoundationPose/weights:ro"
  -v "$XRAY_HOME/scratch:/work"
  -v "$XRAY_HOME/datasets:/data:ro"
  -v "$HERE:/xray/foundationpose:ro"
  -v "$XRAY_HOME/pipeline:/xray/pipeline:ro"
  -v "$XRAY_HOME/box:/xray/box:ro"
)
if [ -t 0 ] && [ -t 1 ]; then tty_flags=(-it); elif [ -t 0 ]; then tty_flags=(); else tty_flags=(-i); fi
if [ "$#" -eq 0 ]; then set -- bash; fi
exec sudo docker run --rm --init "${tty_flags[@]}" --gpus all --ipc=host -e TQDM_DISABLE=1 \
  "${mounts[@]}" xray/foundationpose:latest "$@"
