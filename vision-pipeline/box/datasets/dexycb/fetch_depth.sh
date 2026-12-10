#!/usr/bin/env bash
# Add DexYCB's sensor depth images (RealSense D415, aligned to the colour image) for some subjects.
# fetch.sh leaves them out; the object-pose test with sensor depth needs them.
#
#   datasets/dexycb/fetch_depth.sh 03 04
#
# Downloads each subject's archive again, unpacks only *aligned_depth_to_color*, deletes the archive.
# Drive IDs are the ones in fetch.sh. Safe to run again.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$XRAY_HOME/datasets/dexycb"
for n in "$@"; do
  line=$(grep -E "^2020[0-9]+-subject-$n " "$HERE/fetch.sh") || { echo "no subject $n in fetch.sh" >&2; exit 1; }
  name=${line% *}; id=${line#* }
  if [ -f ".done-depth-$name" ]; then echo "have  depth $name"; continue; fi
  echo "fetch $name  ($(date -u +%H:%M:%S))"
  rm -f "$name.tar.gz"
  gdown "$id" -O "$name.tar.gz" 2>&1 | grep -v -E '%\|' | tail -4
  if ! gzip -t "$name.tar.gz" 2>/dev/null; then
    echo "ERROR: $name.tar.gz is not a valid archive ($(du -h "$name.tar.gz" | cut -f1)). Drive quota?" >&2
    exit 1
  fi
  tar xzf "$name.tar.gz" --wildcards '*aligned_depth_to_color*'
  rm -f "$name.tar.gz"
  touch ".done-depth-$name"
  echo "done  $name: $(find "$name" -name 'aligned_depth_to_color_*' | wc -l) depth images"
done
echo DEPTH DONE
