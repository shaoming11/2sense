#!/bin/bash
# Dyn-HaMR with its HMP motion prior on one runner clip folder; the runner's "dynhamr" step (row 2.1).
#   run_clip.sh <clip folder> [out clip name]
# The clip folder must hold video.mp4, video/extracted_images/*.jpg and clip_hawor (its camera goes in as cameras.npz,
# so Dyn-HaMR's own SLAM is not run). Writes <clip folder>/<out> (default clip_dynhamr_raw): every frame Dyn-HaMR
# gives a hand, after the prior, in the clip's world. Steps already done (smooth_fit, prior) are reused.
set -e
CLIP=$(cd "$1" && pwd); OUT=${2:-clip_dynhamr_raw}
export XRAY_FS=${XRAY_FS:-/lambda/nfs/shao/xray}
HERE=$(cd "$(dirname "$0")" && pwd); PIPE=$(cd "$HERE/../../../pipeline" && pwd)
D=$XRAY_FS/work/dynhamr; DYN=$XRAY_FS/src/Dyn-HaMR/dyn-hamr; LOGS=$XRAY_FS/src/Dyn-HaMR/outputs/logs/video-custom
P=${XRAY_PY:-$HOME/xray/envs/stage6/bin/python}
S=$(basename "$CLIP")_$(echo "$CLIP" | md5sum | cut -c1-6)          # unique per folder: two sweeps may share a clip name
mkdir -p "$D/images/$S" "$D/dynhamr/cameras/$S/shot-0" "$D/videos"
[ "$(ls "$D/images/$S" | wc -l)" -gt 0 ] || cp "$CLIP"/video/extracted_images/*.jpg "$D/images/$S/"
ln -sf "$CLIP/video.mp4" "$D/videos/$S.mp4"
$P -W ignore - "$CLIP/clip_hawor" "$D/dynhamr/cameras/$S/shot-0/cameras.npz" <<EOF
import sys; sys.path.insert(0, "$PIPE")
import numpy as np, clipdata
m, c = clipdata.load(sys.argv[1]); K = np.asarray(c["cam_K"]); w2c = np.linalg.inv(c["cam_T_world_cam"])
Kf = K if K.ndim == 3 else np.repeat(K[None], len(w2c), 0); intr = np.stack([Kf[:, 0, 0], Kf[:, 1, 1], Kf[:, 0, 2], Kf[:, 1, 2]], 1).astype(np.float32)
W, H = m["image_size"]; np.savez(sys.argv[2], height=H, width=W, focal=float(intr[:, :2].mean()), intrins=intr, w2c=w2c.astype(np.float32))
EOF
L="$LOGS/runner/$S-all-shot-0-0--1"
(
  . "$XRAY_FS/envs/dynhamr/bin/activate"; export PYOPENGL_PLATFORM=egl; cd "$DYN"
  if [ ! -f "$L/smooth_fit_params.pth" ]; then
    python -u run_opt.py data=video_xray data.seq=$S run_opt=True run_vis=False is_static=False exp_name=runner > "$D/runner_$S.log" 2>&1
  fi
  if ! ls "$L"/prior/*_000000_world_results.npz >/dev/null 2>&1; then
    rm -rf "$L/prior"
    python -u "$HERE/run_prior_win.py" data=video_xray data.seq=$S run_opt=True run_vis=False is_static=False exp_name=runner run_prior=True > "$D/runner_prior_$S.log" 2>&1
    grep -q PRIOR_STITCHED "$D/runner_prior_$S.log"
  fi
  rm -rf "$CLIP/$OUT"
  DYN=$DYN PHASE=prior python -W ignore "$HERE/to_clip.py" "$L" "$CLIP/$OUT" "$CLIP/clip_hawor" | grep -E "wrote|Error"
)
