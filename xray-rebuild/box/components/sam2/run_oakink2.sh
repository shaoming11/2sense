#!/usr/bin/env bash
# Hand masks for every sequence that has boxes under ~/xray/scratch/handmasks/<seq>/hawor_det_boxes.npz.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
for d in "$XRAY_HOME"/scratch/handmasks/*/; do
  s=$(basename "$d")
  [ -s "$d/hand_masks.npz" ] && { echo "have $s"; continue; }
  "$XRAY_HOME/envs/sam2/bin/python" "$XRAY_HOME/box/components/sam2/hand_masks.py" --frames "$XRAY_HOME/scratch/oakink2/$s/video/extracted_images" \
     --boxes "$d/hawor_det_boxes.npz" --out "$d/hand_masks.npz" 2>&1 | grep -E "wrote|Error|Traceback"
done
echo MASKS DONE
