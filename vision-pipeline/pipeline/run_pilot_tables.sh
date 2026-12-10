#!/usr/bin/env bash
# Every Mac-side step for a folder of scored sequences, then the tables. Skips what exists.
#
#   pipeline/run_pilot_tables.sh <work folder> <MANO folder> [python]
#
# Each sequence folder must hold video.mp4, gt.npz, clip_hawor/ and clip_mint/ (from the box).
# Tables go to <work>/tables.txt. TUNE is the one sequence settings were chosen on; rows
# marked "untuned" leave it out.
set -uo pipefail
W="${1:?work folder}"; MANO="${2:?MANO folder}"; P="${3:-python3}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TUNE="scene_03__A004_da60be61"
SEQS=$(for g in "$W"/*/gt.npz; do basename "$(dirname "$g")"; done)
for s in $SEQS; do
  d="$W/$s"
  [ -f "$d/clip_hawor/clip.npz" ] && [ -f "$d/clip_mint/clip.npz" ] || { echo "skip $s: clips missing"; continue; }
  [ -f "$d/kp2d_mediapipe.npz" ] || "$P" "$HERE/kp2d_mediapipe.py" --video "$d/video.mp4" --out "$d/kp2d_mediapipe.npz" 2>&1 | grep frames
  K=$("$P" -c "import numpy as np;k=np.load('$d/gt.npz')['cam_K'][0];print(k[0,0],k[1,1],k[0,2],k[1,2])")
  [ -f "$d/clip_mint_r/clip.npz" ] || "$P" "$HERE/refocus_clip.py" --clip "$d/clip_mint" --out "$d/clip_mint_r" --K $K
  for c in clip_hawor clip_mint_r; do
    [ -f "$d/${c}_s6/clip.npz" ] || "$P" "$HERE/stage6_hands.py" --clip "$d/$c" --kp2d "$d/kp2d_mediapipe.npz" --mano "$MANO" --out "$d/${c}_s6" 2>&1 | grep -E "ERROR|refus"
    [ -f "$d/${c}_interp/clip.npz" ] || "$P" "$HERE/fill_baselines.py" --clip "$d/$c" --mano "$MANO" --out_prefix "$d/$c"
  done
done
OTHERS=$(echo "$SEQS" | grep -v "$TUNE" | tr '\n' ' ')
{
  for c in clip_hawor clip_hawor_s6 clip_mint clip_mint_r clip_mint_r_s6 clip_hawor_hold clip_hawor_holdcam clip_hawor_interp \
           clip_mint_r_hold clip_mint_r_holdcam clip_mint_r_interp; do
    "$P" "$HERE/eval_clip_hands.py" --work "$W" --clip "$c" --out "$W/scores_$c.json" > "$W/scores_$c.txt"
    echo "== $c, all $(echo "$SEQS" | wc -w | tr -d ' ') sequences"; sed -n 1p "$W/scores_$c.txt"; grep -A3 "^ALL" "$W/scores_$c.txt"; grep "^coverage" "$W/scores_$c.txt"
    echo "-- $c, untuned only"; "$P" "$HERE/eval_clip_hands.py" --work "$W" --clip "$c" --only $OTHERS --out /dev/null | grep -A3 "^ALL"
  done
  echo "== same frames, HaWoR against MINT"
  "$P" "$HERE/compare_clips.py" --work "$W" --a clip_hawor --b clip_mint_r 2>&1 | tail -30
} > "$W/tables.txt" 2>&1
echo "wrote $W/tables.txt"
