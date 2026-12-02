#!/usr/bin/env bash
# Run a command inside the OmniEgoCap container with the GPU, its checkpoint and SMPL-H mounted.
#
# Inside the container:
#   /opt/OmniEgoCap   the code (working directory); checkpoints/ and data/smplh/ are mounted
#   /work             ~/xray/scratch on the box (root disk)
#   /xray/omniegocap  this folder, read-only
#   /xray/pipeline    the clip format and checks, read-only
# SMPL-H comes from ~/xray/licensed_local (the box's own disk, not the shared filesystem).
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W="$XRAY_FS/weights/omniegocap"
L="$XRAY_HOME/licensed_local"
mkdir -p "$W" "$XRAY_HOME/scratch"
mounts=(
  -v "$W:/opt/OmniEgoCap/checkpoints"
  -v "$XRAY_HOME/scratch:/work"
  -v "$HERE:/xray/omniegocap:ro"
  -v "$XRAY_HOME/pipeline:/xray/pipeline:ro"
  -v "$XRAY_HOME/box:/xray/box:ro"
  -v "$L/smplh/neutral/model.npz:/opt/OmniEgoCap/data/smplh/SMPLH_NEUTRAL.npz:ro"
  -v "$L/smplh/male/model.npz:/opt/OmniEgoCap/data/smplh/SMPLH_MALE.npz:ro"
  -v "$L/smplh/female/model.npz:/opt/OmniEgoCap/data/smplh/SMPLH_FEMALE.npz:ro"
  -v "$L:/licensed_local:ro"
)
if [ -t 0 ] && [ -t 1 ]; then tty_flags=(-it); elif [ -t 0 ]; then tty_flags=(); else tty_flags=(-i); fi
if [ "$#" -eq 0 ]; then set -- bash; fi
exec sudo docker run --rm --init "${tty_flags[@]}" --gpus all --ipc=host -e TQDM_DISABLE=1 \
  "${mounts[@]}" xray/omniegocap:latest "$@"
