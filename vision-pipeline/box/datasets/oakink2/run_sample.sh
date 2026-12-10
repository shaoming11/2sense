#!/usr/bin/env bash
# The whole OakInk2 chain for a sequence list: fetch, ground truth, HaWoR, MINT, depth,
# then copy the small results to the filesystem. Each step skips what is already done.
#
#   datasets/oakink2/run_sample.sh <sequence list file>
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
HERE="$XRAY_HOME/box/datasets/oakink2"
LIST="${1:?usage: run_sample.sh <sequence list file>}"
echo "== fetch ($(date -u +%H:%M:%S))";  "$HERE/fetch.sh" "$LIST" | tail -3
echo "== ground truth ($(date -u +%H:%M:%S))"
XRAY_PYTHONPATH=/src/manotorch "$XRAY_HOME/box/components/hawor/run.sh" python /xray/box/datasets/oakink2/make_gt.py \
    --root /data/oakink2 --mano /licensed/mano_v1_2 --out /work/oakink2 2>&1 | tail -30
echo "== HaWoR ($(date -u +%H:%M:%S))";  "$HERE/run_hawor.sh"
echo "== MINT ($(date -u +%H:%M:%S))";   "$HERE/run_mint.sh"
echo "== depth ($(date -u +%H:%M:%S))";  "$HERE/run_depth.sh"
echo "== copy ($(date -u +%H:%M:%S))"
rsync -a --prune-empty-dirs --include="*/" --include="gt.npz" --include="video.mp4" --include="clip_hawor/***" \
    --include="clip_mint/***" --include="depth_metric3d.npz" --include="hawor_slam_w_scale_*.npz" --exclude="*" \
    "$XRAY_HOME/scratch/oakink2/" "$XRAY_FS/outputs/oakink2-pilot/"
echo "ALL DONE ($(date -u +%H:%M:%S))"
