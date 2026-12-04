#!/usr/bin/env bash
# Stage 0b.3: rerun HaWoR's SLAM, scale and world hands with the wider masks of slam_masks.py.
#   box/components/hawor/run_masked.sh <set> <sequence>      e.g. oakink2 scene_03__A004_da60be61
# Writes <sequence>/video_m/ and <sequence>/clip_hawor_m/.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
SET="$1"; s="$2"; d="$XRAY_HOME/scratch/$SET/$s"; RUN="$XRAY_HOME/box/components/hawor/run.sh"
sudo chown -R ubuntu:ubuntu "$d/video" 2>/dev/null || true
"$XRAY_HOME/envs/sam2/bin/python" "$XRAY_HOME/box/components/hawor/slam_masks.py" "$d" "${@:3}"
focal="$("$RUN" python -c "import numpy as np; print(float(np.load('/work/$SET/$s/gt.npz')['cam_K'][0,0,0]))" 2>/dev/null | tail -1)"
"$RUN" xvfb-run -a python /xray/hawor/demo_headless.py --video_path "/work/$SET/$s/video_m.mp4" --img_focal "$focal" --vis_mode cam 2>&1 | grep -v -E 'it/s\]|s/it\]|^$' | tail -8
"$RUN" python /xray/hawor/to_clip.py --seq_folder "/work/$SET/$s/video_m" --out "/work/$SET/$s/clip_hawor_m" --focal_given 2>&1 | grep -E 'hand frames|ERROR|frames at'
