#!/usr/bin/env bash
# Build the HaWoR image on the box, or load it from the persistent filesystem if
# an earlier box already built it.
#
#   components/hawor/build.sh            # load from the filesystem if saved, else build
#   components/hawor/build.sh --rebuild  # always build
#   components/hawor/build.sh --save     # after building, save the image to the filesystem
#
# Long: run it through the job wrapper inside tmux.
#   tmux new -d -s hawor-build "~/xray/box/run_job.sh hawor-build -- ~/xray/box/components/hawor/build.sh --save"
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

COMMIT="$(sed -n 's/^ARG HAWOR_COMMIT=//p' "$HERE/Dockerfile")"
TAG="xray/hawor:${COMMIT:0:7}"
SAVED="$XRAY_FS/images/xray-hawor-${COMMIT:0:7}.tar.zst"

rebuild=0; save=0
for a in "$@"; do
  case "$a" in
    --rebuild) rebuild=1 ;;
    --save) save=1 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

if [ "$rebuild" = 0 ] && sudo docker image inspect "$TAG" >/dev/null 2>&1; then
  echo "$TAG is already on this box."
elif [ "$rebuild" = 0 ] && [ -f "$SAVED" ]; then
  echo "loading $TAG from $SAVED"
  zstd -dc "$SAVED" | sudo docker load
else
  echo "building $TAG"
  sudo docker build -t "$TAG" -t xray/hawor:latest "$HERE"
fi
sudo docker tag "$TAG" xray/hawor:latest

# After --rebuild the saved copy is stale, so it is written again.
if [ "$save" = 1 ] && { [ ! -f "$SAVED" ] || [ "$rebuild" = 1 ]; }; then
  echo "saving $TAG to $SAVED"
  mkdir -p "$(dirname "$SAVED")"
  sudo docker save "$TAG" | zstd -T0 -3 -o "$SAVED.part"
  mv "$SAVED.part" "$SAVED"
  ls -lh "$SAVED"
fi
sudo docker image ls xray/hawor
