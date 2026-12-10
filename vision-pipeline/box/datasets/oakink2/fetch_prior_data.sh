#!/usr/bin/env bash
# Build the motion prior's OakInk2 training data from the annotation pickles only (36 GB over 627 files; images not fetched).
#
#   box/datasets/oakink2/fetch_prior_data.sh [batch size, default 16] [worker number] [number of workers]
#
# Downloads a batch of pickles to ~/xray/scratch/oak_anno/pkl, converts them with make_prior_data.py in the HaWoR
# container, deletes the pickles, and goes on. Output: ~/xray/scratch/prior_data/oakink2/<short name>.npz.
# Source: huggingface.co/datasets/kelvin34501/OakInk-v2 (open, CC-BY-SA-4.0). Safe to run again.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; [ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
N="${1:-16}"; PART="${2:-0}"; PARTS="${3:-1}"      # optional: this worker's number and how many workers share the list
W="$XRAY_HOME/scratch/oak_anno"; OUT="$XRAY_HOME/scratch/prior_data/oakink2"; PK="pkl$PART"; mkdir -p "$W/$PK" "$OUT"
BASE="https://huggingface.co/datasets/kelvin34501/OakInk-v2/resolve/main"
curl -fsSL "https://huggingface.co/api/datasets/kelvin34501/OakInk-v2/tree/main/anno_preview?limit=1000" -o "$W/list$PART.json"
python3 - "$W/list$PART.json" "$OUT" "$PART" "$PARTS" > "$W/todo$PART.txt" <<'P'
import json, os, sys
for n, x in enumerate(json.load(open(sys.argv[1]))):
    if n % int(sys.argv[4]) != int(sys.argv[3]):
        continue
    seq = os.path.basename(x["path"])[:-4]; short = seq.split("++")[0] + "_" + seq.split("__")[2][:8]
    if not (os.path.exists("%s/%s.npz" % (sys.argv[2], short)) or os.path.exists("%s/%s.npz.skip.npz" % (sys.argv[2], short))):
        print(seq)
P
echo "$(wc -l < "$W/todo$PART.txt") pickles to do"
convert() { XRAY_PYTHONPATH=/src/manotorch "$XRAY_HOME/box/components/hawor/run.sh" python /xray/box/datasets/oakink2/make_prior_data.py \
              --anno /work/oak_anno/$PK --mano /licensed/mano_v1_2 --out /work/prior_data/oakink2 < /dev/null 2>&1 | grep -E "^(wrote|skip|FAILED)"; rm -f "$W/$PK"/*.pkl; }
i=0
while read -r seq; do
  q="$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$seq")"
  curl -fsSL -o "$W/$PK/$seq.pkl" "$BASE/anno_preview/$q.pkl" || { echo "download failed: $seq"; rm -f "$W/$PK/$seq.pkl"; continue; }
  i=$((i + 1)); [ $((i % N)) -eq 0 ] && convert
done < "$W/todo$PART.txt"
convert
echo "PRIOR DATA DONE: $(ls "$OUT"/*.npz | grep -v skip | wc -l) sequences"
