. ~/xray/env.sh; P=~/xray/envs/stage6/bin/python; DST=~/xray/scratch/chain/dyn8
for s in "$@"; do G=$XRAY_FS/outputs/oakink2-pilot/$s
  for arm in hawor dynhamr; do O=$DST/$arm/$s; [ -f $O/clip_final/clip.npz ] || { echo "MISSING $arm $s"; continue; }
    $P -W ignore ~/xray/pipeline/eval_chain.py $O $G --json $O/scores.json > $O/eval_chain.txt 2>&1
    ( cd $O && $P -W ignore ~/xray/pipeline/eval_labels.py --clip . --gt $G --contacts contact_segments.json --actions action_segments_clean.json > $O/eval_labels.txt 2>&1 )
  done
done
for arm in hawor dynhamr; do echo "=================== $arm"; $P ~/xray/pipeline/eval_chain_table.py $(for s in "$@"; do echo $DST/$arm/$s; done) 2>&1 | grep -E "^(row|2.1|6.1|E |5 |L|median)|joint error|final|stage 6|Dyn-HaMR|HaWoR" | cut -c1-230; done
echo "=================== labels (dynhamr arm; diff against hawor arm)"
for s in "$@"; do echo "== $s"; diff <(grep "L\.[12]" $DST/hawor/$s/eval_labels.txt) <(grep "L\.[12]" $DST/dynhamr/$s/eval_labels.txt) >/dev/null && echo "   identical in both arms" || echo "   DIFFERENT between arms"
  grep -E "contact frames|segments F1@0.50|timing|no names, F1@0.25|boundary" $DST/dynhamr/$s/eval_labels.txt | cut -c1-100; done
