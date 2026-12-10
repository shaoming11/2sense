#!/usr/bin/env bash
# Download a sample of OakInk2 to the box's root disk (~/xray/datasets/oakink2).
#
#   datasets/oakink2/fetch.sh <file with one sequence name per line>
#
# Source: huggingface.co/datasets/kelvin34501/OakInk-v2 (open, CC-BY-SA-4.0, 2.1 TB
# in 627 per-sequence tarballs, so only a sample is taken). For each sequence it
# gets the image tarball and the annotation pickle. Safe to run again.
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
DEST="$XRAY_HOME/datasets/oakink2"
LIST="${1:?usage: fetch.sh <sequence list file>}"
LIST="$(cd "$(dirname "$LIST")" && pwd)/$(basename "$LIST")"   # absolute, before the cd below
BASE="https://huggingface.co/datasets/kelvin34501/OakInk-v2/resolve/main"
mkdir -p "$DEST/data" "$DEST/anno_preview"
cd "$DEST"

urlenc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }

while read -r seq; do
  [ -n "$seq" ] || continue
  q="$(urlenc "$seq")"
  if [ ! -s "anno_preview/$seq.pkl" ]; then
    curl -fsSL -o "anno_preview/$seq.pkl.part" "$BASE/anno_preview/$q.pkl"
    mv "anno_preview/$seq.pkl.part" "anno_preview/$seq.pkl"
  fi
  if [ -f "data/.done-$seq" ]; then echo "have  $seq"; continue; fi
  echo "fetch $seq  ($(date -u +%H:%M:%S))"
  curl -fsSL -o "data/$seq.tar.part" "$BASE/data/$q.tar"
  tar xf "data/$seq.tar.part" -C data
  rm -f "data/$seq.tar.part"
  touch "data/.done-$seq"
done < "$LIST"

du -sh "$DEST"
ls "$DEST/data"
