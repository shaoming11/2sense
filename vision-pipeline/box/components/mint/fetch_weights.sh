#!/usr/bin/env bash
# Download MINT's public checkpoint to the persistent filesystem, and check it
# against the SHA-256 the repo's own scripts/download_assets.sh expects.
# Source: huggingface.co/ZZJAsher/mint_v1 (not gated; no licence stated on the model card).
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"

W="$XRAY_FS/weights/mint"
URL="https://huggingface.co/ZZJAsher/mint_v1/resolve/main/model.safetensors"
SHA="7b2f0aa5dfd00c271bb2f12c841ccfcc70e81e4052d413eacb5fb42a1bcc36c8"
mkdir -p "$W"

if [ ! -s "$W/model.safetensors" ]; then
  echo "fetch $W/model.safetensors"
  curl -fL --retry 5 -C - -o "$W/model.safetensors.part" "$URL"
  mv "$W/model.safetensors.part" "$W/model.safetensors"
fi
printf '%s  %s\n' "$SHA" "$W/model.safetensors" | sha256sum --check
ls -lh "$W"
