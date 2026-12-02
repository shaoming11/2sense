#!/usr/bin/env bash
# Run HaWoR's full pipeline on every prepared OakInk2 sequence and convert each
# result to the clip format. Run on the box after make_gt.py.
#
#   datasets/oakink2/run_hawor.sh
#
# For each ~/xray/scratch/oakink2/<sequence>/video.mp4 it writes
#   <sequence>/video/        HaWoR's own files and its overlay video
#   <sequence>/clip_hawor/   the clip (pipeline/clipdata.py)
# A sequence that fails is reported and skipped; the rest still run.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
RUN="$XRAY_HOME/box/components/hawor/run.sh"
SET="${XRAY_SET:-oakink2}"          # folder under ~/xray/scratch; XRAY_SET=arctic for the ARCTIC sample
WORK="$XRAY_HOME/scratch/$SET"
failed=0
for d in "$WORK"/*/; do
  d="${d%/}"; [ -f "$d/gt.npz" ] || continue
  s="$(basename "$d")"
  if [ -f "$d/clip_hawor/clip.npz" ]; then echo "have  $s"; continue; fi
  # The dataset's own focal length: the real pipeline will know its camera too.
  focal="$("$RUN" python -c "import numpy as np; print(float(np.load('/work/$SET/$s/gt.npz')['cam_K'][0,0,0]))" 2>/dev/null | tail -1)"
  echo "== $s  focal $focal  ($(date -u +%H:%M:%S))"
  start=$SECONDS
  if "$RUN" xvfb-run -a python /xray/hawor/demo_headless.py --video_path "/work/$SET/$s/video.mp4" \
        --img_focal "$focal" --vis_mode cam 2>&1 | grep -v -E 'it/s\]|s/it\]|^$' | tail -6 \
     && [ -f "$d/video/world_space_res.pth" ] \
     && "$RUN" python /xray/hawor/to_clip.py --seq_folder "/work/$SET/$s/video" \
        --out "/work/$SET/$s/clip_hawor" --focal_given 2>&1 | grep -E 'hand frames|ERROR|frames at' ; then
    echo "done  $s in $((SECONDS - start)) s"
  else
    echo "FAILED $s after $((SECONDS - start)) s"
    failed=$((failed + 1))
  fi
done
echo "finished; $failed sequence(s) failed"
exit 0
