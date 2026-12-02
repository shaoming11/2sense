#!/usr/bin/env bash
# Run OmniEgoCap on every prepared input under ~/xray/scratch/body_in/<sequence>/<condition>/
# (written by pipeline/body_inputs.py) and save its body joints.
#   <...>/seq_input.npz   the candidate's own input file
#   <...>/smplh.npz       its output
#   <...>/joints.npz      22 body joints per frame in the input's world (to_joints.py)
# A file seed.txt in the folder sets the sampling seed (default 42, the candidate's own default).
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
RUN="$XRAY_HOME/box/components/omniegocap/run.sh"
[ -s "$XRAY_FS/weights/omniegocap/omniegocap.pt" ] || "$RUN" gdown 1DqF8a-aKGl_wih1jwcqcaZO0k_-1zF7f -O checkpoints/omniegocap.pt
"$RUN" bash -c '
for d in /work/body_in/*/*/; do
  [ -f "$d/traj.npz" ] || continue
  [ -f "$d/joints.npz" ] && continue
  echo "== $d ($(date -u +%H:%M:%S))"
  python scripts/prepare_input.py trajectory --trajectory "$d/traj.npz" --wrist "$d/wrist.npz" --cam_to_head "$d/cam_to_head.npy" \
      --wrist_frame world --output "$d/seq_input.npz" 2>&1 | tail -2
  seed=42; [ -f "$d/seed.txt" ] && seed=$(cat "$d/seed.txt")
  python scripts/sample.py --input "$d/seq_input.npz" --output "$d/smplh.npz" --seed "$seed" 2>&1 | grep -v "it/s\|s/it" | tail -3
  python /xray/omniegocap/to_joints.py "$d/smplh.npz" "$d/joints.npz" 2>&1 | tail -1
done'
echo ALL DONE
