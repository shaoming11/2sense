#!/usr/bin/env bash
# Build the FoundationPose image on the box (pulls the authors' base image, about 32 GB).
#
#   components/foundationpose/build.sh [--rebuild]
#
# Weights are not in the image. They come from the Google Drive folder the README links:
#   gdown --folder https://drive.google.com/drive/folders/1DFezOAD0oD1BblsXVxqDsl8fj0qzB82i \
#         -O $XRAY_FS/weights/foundationpose/weights
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMMIT="$(sed -n 's/^ARG FOUNDATIONPOSE_COMMIT=//p' "$HERE/Dockerfile")"
TAG="xray/foundationpose:${COMMIT:0:7}"
if [ "${1:-}" != "--rebuild" ] && sudo docker image inspect "$TAG" >/dev/null 2>&1; then
  echo "$TAG is already on this box."
else
  sudo docker build -t "$TAG" "$HERE"
fi
sudo docker tag "$TAG" xray/foundationpose:latest
sudo docker image ls xray/foundationpose
