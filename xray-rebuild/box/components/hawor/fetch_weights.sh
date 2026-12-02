#!/usr/bin/env bash
# Download HaWoR's public weights to the persistent filesystem. Skips files that
# are already there. Sources are the ones HaWoR's README gives.
#
# Not downloaded here: the MANO hand model. It is licensed and needs your own
# MANO account. Put the two files at
#   $XRAY_FS/licensed/mano/MANO_RIGHT.pkl
#   $XRAY_FS/licensed/mano/MANO_LEFT.pkl
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"

W="$XRAY_FS/weights/hawor"
mkdir -p "$W/weights/external" "$W/weights/hawor/checkpoints" "$W/metric3d" "$XRAY_FS/licensed/mano"

get_url() {  # get_url <url> <dest file>
  if [ -s "$2" ]; then echo "have  $2"; return; fi
  echo "fetch $2"
  wget -nv -O "$2.part" "$1"
  mv "$2.part" "$2"
}
get_gdrive() {  # get_gdrive <file id> <dest file>
  if [ -s "$2" ]; then echo "have  $2"; return; fi
  echo "fetch $2"
  gdown --id "$1" -O "$2.part" 2>/dev/null || gdown "$1" -O "$2.part"
  mv "$2.part" "$2"
}

get_url https://huggingface.co/spaces/rolpotamias/WiLoR/resolve/main/pretrained_models/detector.pt \
        "$W/weights/external/detector.pt"
get_url https://huggingface.co/ThunderVVV/HaWoR/resolve/main/hawor/checkpoints/hawor.ckpt \
        "$W/weights/hawor/checkpoints/hawor.ckpt"
get_url https://huggingface.co/ThunderVVV/HaWoR/resolve/main/hawor/checkpoints/infiller.pt \
        "$W/weights/hawor/checkpoints/infiller.pt"
get_url https://huggingface.co/ThunderVVV/HaWoR/resolve/main/hawor/model_config.yaml \
        "$W/weights/hawor/model_config.yaml"
# DROID-SLAM's official weights and Metric3D's ViT-large checkpoint (Google Drive).
get_gdrive 1PpqVt1H4maBa_GbPJp4NwxRsd9jk-elh "$W/weights/external/droid.pth"
get_gdrive 1eT2gG-kwsVzNy5nJrbm4KC-9DbNKyLnr "$W/metric3d/metric_depth_vit_large_800k.pth"

echo
du -sh "$W"
find "$W" -type f -printf '%10s  %p\n'
for f in MANO_RIGHT.pkl MANO_LEFT.pkl; do
  [ -s "$XRAY_FS/licensed/mano/$f" ] && echo "have  licensed/mano/$f" || echo "MISSING licensed/mano/$f (needs your MANO account)"
done
