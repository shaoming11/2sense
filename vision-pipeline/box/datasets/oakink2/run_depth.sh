#!/usr/bin/env bash
# Metric depth per frame for every pilot sequence of a dataset (XRAY_SET, default oakink2) that HaWoR has already been run on
# (it reuses HaWoR's extracted frames). Writes ~/xray/scratch/oakink2/<seq>/depth_metric3d.npz
# and copies it to the filesystem.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
RUN="$XRAY_HOME/box/components/hawor/run.sh"
SET="${XRAY_SET:-oakink2}"
WORK="$XRAY_HOME/scratch/$SET"
for d in "$WORK"/*/; do
  s=$(basename "$d")
  [ -d "$d/video/extracted_images" ] || { echo "skip $s: no frames"; continue; }
  [ -s "$d/depth_metric3d.npz" ] && { echo "have $s"; continue; }
  K=$("$RUN" python -c "import numpy as np;k=np.load('/work/$SET/$s/gt.npz')['cam_K'][0];print(k[0,0],k[1,1],k[0,2],k[1,2])" 2>/dev/null | tail -1)
  "$RUN" python /xray/hawor/save_depth.py --frames "/work/$SET/$s/video/extracted_images" --K $K --out "/work/$SET/$s/depth_metric3d.npz" 2>&1 | grep -E "median depth|wrote|Error|error" 
  mkdir -p "$XRAY_FS/outputs/$SET-pilot/$s" && cp "$d/depth_metric3d.npz" "$XRAY_FS/outputs/$SET-pilot/$s/" 2>/dev/null
done
echo ALL DONE
