#!/usr/bin/env bash
# Object 6D pose (FoundationPose, known meshes) on every OakInk2 pilot sequence.
#
#   run_objpose.sh <true|metric3d|none> [reinit]
#
# Writes <seq>/obj_pose_fp_<depth>[_reinit].npz and copies it to the filesystem.
# See components/foundationpose/run_pose.py for what each condition takes from the ground truth.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
DEPTH="$1"; RE="${2:-}"
SET="${XRAY_SET:-oakink2}"
MESH="${XRAY_MESH_ROOT:-/data/oakink2/_x_object_raw/object_raw/align_ds}"
OUT="obj_pose_fp_${DEPTH}${RE:+_reinit}.npz"
for d in "$XRAY_HOME/scratch/$SET"/*/; do
  s=$(basename "$d")
  [ -s "$d/obj_gt.npz" ] || continue
  [ -s "$d/$OUT" ] && { echo "have $s"; continue; }
  [ "$DEPTH" = metric3d ] && [ ! -s "$d/depth_metric3d.npz" ] && { echo "skip $s: no depth"; continue; }
  "$XRAY_HOME/box/components/foundationpose/run.sh" python /xray/foundationpose/run_pose.py --seq "/work/$SET/$s" \
     --mesh_root "$MESH" --depth "$DEPTH" --out "$OUT" ${RE:+--reinit} 2>&1 | grep -E "registrations|Error|Traceback|assert" 
  mkdir -p "$XRAY_FS/outputs/$SET-pilot/$s" && cp "$d/$OUT" "$XRAY_FS/outputs/$SET-pilot/$s/" 2>/dev/null
done
echo ALL DONE
