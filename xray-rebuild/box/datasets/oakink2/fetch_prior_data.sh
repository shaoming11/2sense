#!/usr/bin/env bash
# Build the motion prior's OakInk2 training data from the annotation pickles only (36 GB over 627 files; images not fetched).
#
#   box/datasets/oakink2/fetch_prior_data.sh [batch size, default 16]
#
# Downloads a batch of pickles to ~/xray/scratch/oak_anno/pkl, converts them with make_prior_data.py in the HaWoR
# container, deletes the pickles, and goes on. Output: ~/xray/scratch/prior_data/oakink2/<short name>.npz.
# Source: huggingface.co/datasets/kelvin34501/OakInk-v2 (open, CC-BY-SA-4.0). Safe to run again.
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; [ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
N="${1:-16}"; W="$XRAY_HOME/scratch/oak_anno"; OUT="$XRAY_HOME/scratch/prior_data/oakink2"; mkdir -p "$W/pkl" "$OUT"
BASE="https://huggingface.co/datasets/kelvin34501/OakInk-v2/resolve/main"
curl -fsSL "https://huggingface.co/api/datasets/kelvin34501/OakInk-v2/tree/main/anno_preview?limit=1000" -o "$W/list.json"
python3 - "$W/list.json" "$OUT" > "$W/todo.txt" <<'P'
import json, os, sys
for x in json.load(open(sys.argv[1])):
    seq = os.path.basename(x["path"])[:-4]; short = seq.split("++")[0] + "_" + seq.split("__")[2][:8]
    if not (os.path.exists("%s/%s.npz" % (sys.argv[2], short)) or os.path.exists("%s/%s.npz.skip.npz" % (sys.argv[2], short))):
        print(seq)
P
echo "$(wc -l < "$W/todo.txt") pickles to do"
convert() { XRAY_PYTHONPATH=/src/manotorch "$XRAY_HOME/box/components/hawor/run.sh" python /xray/box/datasets/oakink2/make_prior_data.py \
              --anno /work/oak_anno/pkl --mano /licensed/mano_v1_2 --out /work/prior_data/oakink2 < /dev/null 2>&1 | grep -E "^(wrote|skip|FAILED)"; rm -f "$W"/pkl/*.pkl; }
i=0
while read -r seq; do
  q="$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$seq")"
  curl -fsSL -o "$W/pkl/$seq.pkl" "$BASE/anno_preview/$q.pkl" || { echo "download failed: $seq"; rm -f "$W/pkl/$seq.pkl"; continue; }
  i=$((i + 1)); [ $((i % N)) -eq 0 ] && convert
done < "$W/todo.txt"
convert
echo "PRIOR DATA DONE: $(ls "$OUT"/*.npz | grep -v skip | wc -l) sequences"
