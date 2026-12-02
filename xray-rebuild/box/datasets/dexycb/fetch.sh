#!/usr/bin/env bash
# Download DexYCB to the box's root disk (~/xray/datasets/dexycb) and unpack it.
#
#   datasets/dexycb/fetch.sh            # what the s0 test split needs: subjects 03 to 10
#   datasets/dexycb/fetch.sh all        # all ten subjects
#
# Source: the Google Drive links on https://dex-ycb.github.io (file names and IDs
# read from that page, 1 Dec 2026). Open download, no account. Licence CC BY-NC 4.0.
#
# Depth images are not unpacked: nothing here reads them, and they are about half
# the files. Each archive is deleted once unpacked. Safe to run again: a part that
# is already unpacked is skipped.
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
DEST="$XRAY_HOME/datasets/dexycb"
mkdir -p "$DEST"
cd "$DEST"

# name  drive-id
SMALL="calibration 1UAwVKT4Rgb1fLcFoa1o71_-0NtSvvLAQ
models 1cAzlQBpcTatI5ykYQ8ziQiHLUG_a_UpM"
SUBJECTS="20200709-subject-01 1Ehh92wDE3CWAiKG7E9E73HjN2Xk2XfEk
20200813-subject-02 1Uo7MLqTbXEa-8s7YQZ3duugJ1nXFEo62
20200820-subject-03 1FkUxas8sv8UcVGgAzmSZlJw1eI5W5CXq
20200903-subject-04 14up6qsTpvgEyqOQ5hir-QbjMB_dHfdpA
20200908-subject-05 1NBA_FPyGWOQF5-X9ueAat5g8lDMz-EmS
20200918-subject-06 1UWIN2-wOBZX2T0dkAi4ctAAW8KffkXMQ
20200928-subject-07 1oWEYD_o3PVh39pLzMlJcArkDtMj4nzI0
20201002-subject-08 1GTNZwhWbs7Mfez0krTgXwLPndvrw1Ztv
20201015-subject-09 1j0BLkaCjIuwjakmywKdOO9vynHTWR0UH
20201022-subject-10 1FvFlRfX-p5a5sAWoKEGc17zKJWwKaSB-"

if [ "${1:-test}" = "all" ]; then
  WANT="$SUBJECTS"
else
  # s0 test uses subjects 03 to 10 (dex_ycb.py: subject_ind 2..9).
  WANT="$(printf '%s\n' "$SUBJECTS" | tail -n +3)"
fi

fetch_one() {  # fetch_one <name> <drive id>
  local name="$1" id="$2"
  if [ -f ".done-$name" ]; then echo "have  $name"; return; fi
  echo "fetch $name  ($(date -u +%H:%M:%S))"
  rm -rf "$name" "$name.tar.gz"
  gdown "$id" -O "$name.tar.gz" 2>&1 | grep -v -E '%\|' | tail -4
  # A quota error from Drive saves a small HTML page instead of the archive.
  if ! gzip -t "$name.tar.gz" 2>/dev/null; then
    echo "ERROR: $name.tar.gz is not a valid archive ($(du -h "$name.tar.gz" | cut -f1)). Drive quota?" >&2
    return 1
  fi
  echo "unpack $name ($(du -h "$name.tar.gz" | cut -f1))"
  tar xzf "$name.tar.gz" --exclude='*aligned_depth_to_color*'
  rm -f "$name.tar.gz"
  touch ".done-$name"
}

status=0
while read -r name id; do
  [ -n "$name" ] || continue
  fetch_one "$name" "$id" || status=1
done <<LIST
$SMALL
$WANT
LIST

echo
du -sh "$DEST"
ls "$DEST"
exit "$status"
