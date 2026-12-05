"""Put the scores.json of several run_clip.py runs side by side: one line per row, one column per clip, and the median.

    python pipeline/eval_chain_table.py <chain folder> [<chain folder> ...]

Each cell is every number of that row's value in the clip's scores.json (eval_chain.py --json), joined by "/".
Frame counts in a row's name (they differ per clip) are dropped from the name so the clips share one line.
The median is taken per number position over the clips that have the row; a row whose clips have different
numbers of values (4.3 mesh size: one per matched object) gets the median of all its numbers.
"""
import json, os, re, sys
import numpy as np

NUM = r"[-+]?\d+\.?\d*"
runs = [r.rstrip("/") for r in sys.argv[1:] if os.path.exists(r.rstrip("/") + "/scores.json")]


def norm(k):
    return re.sub(r"\s*\(\d+[^)]*\)", "", k)


S = [{norm(k): v for k, v in json.load(open(r + "/scores.json")).items()} for r in runs]; keys = []
for s in S:
    keys += [k for k in s if k not in keys]
print("%-78s %s  median" % ("row", " ".join("%14s" % os.path.basename(r)[6:19] for r in runs)))
for k in keys:
    v = [[float(x) for x in re.findall(NUM, str(s[k]).split("  ")[0])] if k in s else [] for s in S]
    lens = {len(x) for x in v if x}
    if not lens:
        continue
    if len(lens) == 1:
        med = "/".join("%.4g" % np.median([x[i] for x in v if x]) for i in range(lens.pop()))
    else:
        med = "%.4g" % np.median(np.concatenate([x for x in v if x]))
    print("%-78s %s  %s" % (k[:78], " ".join("%14s" % ("/".join("%.4g" % y for y in x) if x else "-") for x in v), med))
