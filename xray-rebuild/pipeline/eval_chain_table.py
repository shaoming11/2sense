"""Put the scores.json of several run_clip.py runs side by side: one line per row, one column per clip, and the median.

    python pipeline/eval_chain_table.py <chain folder> [<chain folder> ...]

Each cell is the first number of that row's value in the clip's scores.json (eval_chain.py --json); the
full values stay in each file. The median is over the clips that have the row.
"""
import json, os, re, sys
import numpy as np

runs = [r.rstrip("/") for r in sys.argv[1:] if os.path.exists(r.rstrip("/") + "/scores.json")]
S = [json.load(open(r + "/scores.json")) for r in runs]; keys = []
for s in S:
    keys += [k for k in s if k not in keys]
print("%-96s %s  median" % ("row", " ".join("%7s" % os.path.basename(r)[6:13] for r in runs)))
for k in keys:
    v = []
    for s in S:
        m = re.search(r"[-+]?\d+\.?\d*", str(s.get(k, ""))); v.append(float(m.group()) if m else np.nan)
    print("%-96s %s  %7.1f" % (k[:96], " ".join("%7.1f" % x if np.isfinite(x) else "      -" for x in v), np.nanmedian(v) if np.isfinite(v).any() else np.nan))
