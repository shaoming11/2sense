#!/usr/bin/env bash
# Metric3D depth for every DexYCB video under ~/xray/scratch/dexycb_obj (two processes).
# Writes <video folder>/depth_metric3d.npz, half resolution, from the colour frames and that camera's intrinsics.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
RUN="$XRAY_HOME/box/components/hawor/run.sh"
"$RUN" python -c "
import glob, numpy as np
ds = sorted(glob.glob('/work/dexycb_obj/*/'))
for w in (0, 1):
    with open('/work/dexycb_depth_jobs_%d.txt' % w, 'w') as f:
        for d in ds[w::2]:
            k = np.load(d + 'gt.npz')['cam_K'][0]
            f.write('%s %r %r %r %r %sdepth_metric3d.npz\n' % (open(d + 'frames_dir.txt').read().strip(), k[0, 0], k[1, 1], k[0, 2], k[1, 2], d))
" 2>&1 | grep -iE "error|Traceback"
for w in 0 1; do
  "$RUN" python /xray/hawor/save_depth.py --list /work/dexycb_depth_jobs_$w.txt 2>&1 | grep -E "wrote|Error|error|Traceback" > "$XRAY_HOME/scratch/dexycb_depth_m3d_$w.log" &
  sleep 30
done
wait
echo "DEXYCB DEPTH DONE: $(ls "$XRAY_HOME"/scratch/dexycb_obj/*/depth_metric3d.npz 2>/dev/null | wc -l) videos"
