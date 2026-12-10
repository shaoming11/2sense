#!/usr/bin/env bash
# Run a command inside the HaWoR container with the GPU, the weights and the MANO
# files mounted. With no command it opens a shell.
#
#   components/hawor/run.sh xvfb-run -a python /xray/hawor/demo_headless.py --video_path /work/clip.mp4 --vis_mode cam
#   components/hawor/run.sh                      # interactive shell
#
# Inside the container:
#   /opt/HaWoR     the code (working directory)
#   /work          ~/xray/scratch on the box (root disk)
#   /out           the filesystem's outputs/hawor folder (persistent)
#   /xray/hawor    this folder, read-only (demo_headless.py, to_clip.py)
#   /xray/pipeline the clip format and checks (pipeline/ in the repo), read-only
#   /xray/box      all the box scripts, read-only
#   /data          ~/xray/datasets on the box (root disk), read-only
#   /src           ~/xray/src on the box (other repos' checkouts), read-only
#   /licensed      the filesystem's licensed/ folder (MANO and so on), read-only
#   /licensed_local  ~/xray/licensed_local on the box's own disk (SMPL-H, SMPL-X), read-only
# XRAY_PYTHONPATH, if set, becomes PYTHONPATH inside the container.
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W="$XRAY_FS/weights/hawor"
MANO="$XRAY_FS/licensed/mano"
mkdir -p "$XRAY_FS/outputs/hawor" "$XRAY_HOME/scratch" "$XRAY_HOME/licensed_local"

mounts=(
  -v "$W/weights:/opt/HaWoR/weights"
  -v "$W/metric3d:/opt/HaWoR/thirdparty/Metric3D/weights"
  -v "$XRAY_HOME/scratch:/work"
  -v "$XRAY_FS/outputs/hawor:/out"
  -v "$HERE:/xray/hawor:ro"
  -v "$XRAY_HOME/pipeline:/xray/pipeline:ro"
  -v "$XRAY_HOME/box:/xray/box:ro"
  -v "$XRAY_HOME/datasets:/data:ro"
  -v "$XRAY_HOME/src:/src:ro"
  -v "$XRAY_FS/licensed:/licensed:ro"
  -v "$XRAY_HOME/licensed_local:/licensed_local:ro"
  -e PYTHONPATH="${XRAY_PYTHONPATH:-}"
  -e TQDM_DISABLE=1
)
# The MANO files are mounted one by one so the repo's own files in _DATA stay visible.
if [ -s "$MANO/MANO_RIGHT.pkl" ]; then
  mounts+=( -v "$MANO/MANO_RIGHT.pkl:/opt/HaWoR/_DATA/data/mano/MANO_RIGHT.pkl:ro" )
else
  echo "note: $MANO/MANO_RIGHT.pkl is missing; anything that loads MANO will fail." >&2
fi
if [ -s "$MANO/MANO_LEFT.pkl" ]; then
  mounts+=( -v "$MANO/MANO_LEFT.pkl:/opt/HaWoR/_DATA/data_left/mano_left/MANO_LEFT.pkl:ro" )
else
  echo "note: $MANO/MANO_LEFT.pkl is missing; anything that loads MANO will fail." >&2
fi

# Terminal: interactive. Piped input (a heredoc): keep stdin open. A terminal on
# stdin with output going to a log (run_job.sh inside tmux): attach neither, or
# the docker client spins on the unused terminal.
if [ -t 0 ] && [ -t 1 ]; then tty_flags=(-it)
elif [ -t 0 ]; then tty_flags=()
else tty_flags=(-i)
fi

if [ "$#" -eq 0 ]; then set -- bash; fi
# NVIDIA_DRIVER_CAPABILITIES=all would pass the host's graphics libraries through,
# but this host image has none (headless driver), so rendering is in software
# under xvfb-run. Kept so a host that does have them needs no change here.
# --init: xvfb-run hangs forever when it is the container's first process,
# waiting for a signal that process 1 never gets [bench: 1 Dec 2026].
exec sudo docker run --rm --init "${tty_flags[@]}" --gpus all --ipc=host \
  -e NVIDIA_DRIVER_CAPABILITIES=all \
  "${mounts[@]}" xray/hawor:latest "$@"
