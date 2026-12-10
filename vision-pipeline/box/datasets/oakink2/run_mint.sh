#!/usr/bin/env bash
# Run MINT on every prepared OakInk2 sequence and convert each result to the clip format.
# Run on the box after make_gt.py.
#
#   datasets/oakink2/run_mint.sh
#
# For each ~/xray/scratch/oakink2/<sequence>/video.mp4 it writes
#   <sequence>/mint/         MINT's prediction.npz, summary.json and overlay video
#   <sequence>/clip_mint/    the clip (pipeline/clipdata.py)
# MINT is given the video and nothing else: it predicts its own camera and field of view.
# Options that differ from MINT's CLI defaults, and why:
#   --target-fps 30 --max-frames 100000   every frame of the clip (defaults: 15 fps, 160 frames)
#   --hand-mode hard                      no smoothing; that is stage 6's job (default: smooth)
#
# MINT stretches every frame to 518x378 (aspect 1.37) and its camera head assumes square
# pixels, so a 16:9 clip reaches it distorted [bench: 2 Dec 2026, fx/fy came out 1.33 apart].
# A variant gives it frames in its own shape instead:
#   datasets/oakink2/run_mint.sh           the clip as it is (stretched by MINT)   -> clip_mint
#   datasets/oakink2/run_mint.sh crop      centre crop to 658x480, loses the sides  -> clip_mint_crop
#   datasets/oakink2/run_mint.sh pad       black bars to 848x620, loses nothing     -> clip_mint_pad
set -uo pipefail
VARIANT="${1:-}"
case "$VARIANT" in
  "")   SUF="";      VF="";                              OFF="0 0" ;;
  crop) SUF="_crop"; VF="crop=658:480:95:0";             OFF="95 0" ;;
  pad)  SUF="_pad";  VF="pad=848:620:0:70:black";        OFF="0 -70" ;;
  *) echo "unknown variant: $VARIANT" >&2; exit 2 ;;
esac
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
RUN="$XRAY_HOME/box/components/mint/run.sh"
SET="${XRAY_SET:-oakink2}"          # folder under ~/xray/scratch; XRAY_SET=arctic for the ARCTIC sample
WORK="$XRAY_HOME/scratch/$SET"
failed=0
for d in "$WORK"/*/; do
  d="${d%/}"; [ -f "$d/gt.npz" ] || continue
  s="$(basename "$d")"
  if [ -f "$d/clip_mint$SUF/clip.npz" ] && [ -f "$d/mint$SUF/prediction.mp4" ]; then echo "have  $s"; continue; fi
  echo "== $s $VARIANT ($(date -u +%H:%M:%S))"
  start=$SECONDS
  if [ -n "$VF" ] && [ ! -f "$d/video$SUF.mp4" ]; then
    # The scratch folder holds root-owned files from the containers, so ffmpeg runs in one too.
    "$RUN" ffmpeg -v error -y -i "/work/$SET/$s/video.mp4" -vf "$VF" -c:v libx264 -crf 12 -pix_fmt yuv420p \
        "/work/$SET/$s/video$SUF.mp4"
  fi
  if "$RUN" python -m mint infer --input "/work/$SET/$s/video$SUF.mp4" --checkpoint checkpoints/model.safetensors \
        --output "/work/$SET/$s/mint$SUF" --max-frames 100000 --target-fps 30 --hand-mode hard 2>&1 | grep -v '^$' | tail -3 \
     && "$RUN" python /xray/mint/to_clip.py --pred "/work/$SET/$s/mint$SUF/prediction.npz" \
        --video "/work/$SET/$s/video$SUF.mp4" --orig_size ${XRAY_SIZE:-848 480} --offset $OFF \
        --out "/work/$SET/$s/clip_mint$SUF" 2>&1 | grep -E 'hand frames|ERROR|frames at' ; then
    echo "done  $s in $((SECONDS - start)) s"
  else
    echo "FAILED $s after $((SECONDS - start)) s"
    failed=$((failed + 1))
  fi
done
echo "finished; $failed sequence(s) failed"
exit 0
