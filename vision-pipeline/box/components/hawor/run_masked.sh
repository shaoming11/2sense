#!/usr/bin/env bash
# Stage 0b.3: rerun HaWoR's SLAM, scale and world hands with the wider masks of slam_masks.py.
#   box/components/hawor/run_masked.sh <clip folder under ~/xray/scratch> <focal px> [--obj masks.npz]
# Needs the first HaWoR run's <clip>/video/. Writes <clip>/video_m/ and <clip>/clip_hawor_m/.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
d="$(realpath "$1")"; focal="$2"; wp="/work/${d#"$(realpath "$XRAY_HOME/scratch")"/}"; RUN="$XRAY_HOME/box/components/hawor/run.sh"
sudo chown -R "$(id -un):$(id -gn)" "$d/video" 2>/dev/null || true
"$XRAY_HOME/envs/sam2/bin/python" "$XRAY_HOME/box/components/hawor/slam_masks.py" "$d" "${@:3}"
"$RUN" xvfb-run -a python /xray/hawor/demo_headless.py --video_path "$wp/video_m.mp4" --img_focal "$focal" --vis_mode cam 2>&1 | grep -v -E 'it/s\]|s/it\]|^$' | tail -8
"$RUN" python /xray/hawor/to_clip.py --seq_folder "$wp/video_m" --out "$wp/clip_hawor_m" --focal_given 2>&1 | grep -E 'hand frames|ERROR|frames at'
sudo chown -R "$(id -un):$(id -gn)" "$d/video_m" "$d/clip_hawor_m" 2>/dev/null || true
