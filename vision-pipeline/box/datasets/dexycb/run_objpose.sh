#!/usr/bin/env bash
# Object 6D pose (FoundationPose, YCB meshes) on the DexYCB videos under ~/xray/scratch/dexycb_obj.
#
#   run_objpose.sh <true|sensor|metric3d|none> [workers]
#   XRAY_POSE_TAG=lost_through XRAY_POSE_ARGS="--lost through --lost_thr 0.3" run_objpose.sh sensor 6
#       extra run_pose.py arguments, written to obj_pose_fp_<depth>_<tag>.npz
#   XRAY_POSE_ONLY=subject-04 ...   only the video folders whose name matches (grep -E)
#
# The videos are dealt out to `workers` processes (default 4), each loading the networks once.
# Writes <video folder>/obj_pose_fp_<depth>.npz. One registration per object, no re-registration:
# the clips are 72 frames from a fixed camera.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
DEPTH="$1"; N="${2:-4}"
TAG="${XRAY_POSE_TAG:+_$XRAY_POSE_TAG}"; EXTRA="${XRAY_POSE_ARGS:-}"; ONLY="${XRAY_POSE_ONLY:-.}"
cd "$XRAY_HOME/scratch/dexycb_obj"
for w in $(seq 0 $((N - 1))); do
  # 16 videos per process: run_pose.py grows by about 0.8 GB of RAM per video (a leak not yet found),
  # and four processes of 80 videos each were killed by the kernel for it.
  ( ls -d */ | grep -E "$ONLY" | awk -v n="$N" -v w="$w" 'NR % n == w {print "/work/dexycb_obj/" $1}' | xargs -n 16 \
      "$XRAY_HOME/box/components/foundationpose/run.sh" python /xray/foundationpose/run_pose.py \
      --mesh_root /work/dexycb_meshes --depth "$DEPTH" --min_bright 0 --out "obj_pose_fp_${DEPTH}${TAG}.npz" $EXTRA --seq 2>&1 \
     | grep -E "registrations|Error|Traceback|assert" >> "$XRAY_HOME/scratch/dexycb_objpose_${DEPTH}${TAG}_$w.log" ) &
  sleep 25   # six starting together ran one out of GPU memory on ARCTIC
done
wait
echo "DEXYCB $DEPTH$TAG DONE: $(ls */obj_pose_fp_${DEPTH}${TAG}.npz 2>/dev/null | wc -l) of $(ls -d */ | wc -l) videos"
