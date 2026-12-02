#!/usr/bin/env bash
# Run a command inside the MINT container with the GPU, the checkpoint and the MANO
# files mounted. With no command it opens a shell.
#
#   components/mint/run.sh python -m mint infer --input /work/clip.mp4 \
#       --checkpoint checkpoints/model.safetensors --output /work/mint-out
#
# Inside the container:
#   /opt/mint      the code (working directory)
#   /work          ~/xray/scratch on the box (root disk)
#   /out           the filesystem's outputs/mint folder (persistent)
#   /xray/mint     this folder, read-only
#   /xray/pipeline the clip format and checks, read-only
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

W="$XRAY_FS/weights/mint"
MANO="$XRAY_FS/licensed/mano"
mkdir -p "$XRAY_FS/outputs/mint" "$XRAY_HOME/scratch"

mounts=(
  -v "$W:/opt/mint/checkpoints:ro"
  -v "$XRAY_HOME/scratch:/work"
  -v "$XRAY_FS/outputs/mint:/out"
  -v "$HERE:/xray/mint:ro"
  -v "$XRAY_HOME/pipeline:/xray/pipeline:ro"
)
for pair in "MANO_RIGHT.pkl:mano_right" "MANO_LEFT.pkl:mano_left"; do
  f="${pair%%:*}"; d="${pair##*:}"
  if [ -s "$MANO/$f" ]; then
    mounts+=( -v "$MANO/$f:/opt/mint/assets/mano/$d/$f:ro" )
  else
    echo "note: $MANO/$f is missing; anything that loads MANO will fail." >&2
  fi
done

if [ -t 0 ] && [ -t 1 ]; then tty_flags=(-it)
elif [ -t 0 ]; then tty_flags=()
else tty_flags=(-i)
fi

if [ "$#" -eq 0 ]; then set -- bash; fi
exec sudo docker run --rm --init "${tty_flags[@]}" --gpus all --ipc=host \
  -e TQDM_DISABLE=1 \
  "${mounts[@]}" xray/mint:latest "$@"
