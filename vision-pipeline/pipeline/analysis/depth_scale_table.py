"""Table: the depth-scale step and the depth map's error, per clip, for one depth source. python hd_tab2.py <tag> <diag output file>"""
import re, glob, os, sys, numpy as np
tag, diag = sys.argv[1], open(sys.argv[2]).read(); OBJ = {}; HND = {}
for ln in diag.splitlines():
    m = re.match(r"(\S+) \| hand er7: L ([\d.na]+) .*? R ([\d.na]+) .*objects: .*?(?:\(median ([\d.na]+)|no truth)", ln)
    if m:
        HND[m.group(1)] = [float(m.group(2)), float(m.group(3))]; OBJ[m.group(1)] = float(m.group(4)) if m.group(4) else np.nan
rows = []
for f in sorted(glob.glob(os.path.expanduser("~/xray/scratch/chain/sweep3/*/hand_depth_%s.log" % tag))):
    s = f.split("/")[-2]; t = open(f).read(); key = s[6:22]
    if "applied" not in t: print(s, "FAILED:", t[-200:]); continue
    k = float(re.search(r"applied: left ([\d.]+)", t).group(1)); kk = [float(x) for x in re.findall(r"frames: median ([\d.]+)", t)]
    hv = [(float(a), float(b)) for a, b in re.findall(r"first half of the clip ([\d.]+), second half ([\d.]+)", t)]; e = {}
    for tg in ("before", "after"):
        m = re.findall(r"truth, %s, \w+ \((\d+) observed frames\): joint error mean (\d+) mm, median (\d+); distance / true ([\d.]+)" % tg, t)
        n = np.array([int(x[0]) for x in m]); e[tg] = (sum(int(x[1]) * int(x[0]) for x in m) / n.sum(), np.mean([float(x[3]) for x in m]))
    o = OBJ.get(key, np.nan); h = HND.get(key, [np.nan, np.nan])
    rows.append((k, max(abs(a - b) for a, b in hv), abs(kk[0] - kk[1]) if len(kk) == 2 else np.nan, e["before"][0], e["after"][0], e["before"][1], e["after"][1], o, o / k, np.nanmean(h)))
    print("%-18s k %.3f half-gap %.2f LR-gap %.2f | joint error %3.0f -> %3.0f mm | distance/true %.2f -> %.2f | depth/true at hands %.2f, at objects %.2f -> %.2f after /k" % ((s[6:],) + rows[-1][:7] + (rows[-1][9], o, o / k)))
r = np.array(rows, float)
print(tag, "clips", len(r), "| k %.2f-%.2f median %.2f | half-clip gap median %.2f max %.2f | LR gap median %.2f max %.2f" % (r[:, 0].min(), r[:, 0].max(), np.median(r[:, 0]), np.median(r[:, 1]), r[:, 1].max(), np.nanmedian(r[:, 2]), np.nanmax(r[:, 2])))
print("  joint error median over clips %.0f -> %.0f; better on %d, worse on %d | distance/true median %.2f -> %.2f, range %.2f-%.2f -> %.2f-%.2f" % (np.median(r[:, 3]), np.median(r[:, 4]), (r[:, 4] < r[:, 3]).sum(), (r[:, 4] > r[:, 3]).sum(), np.median(r[:, 5]), np.median(r[:, 6]), r[:, 5].min(), r[:, 5].max(), r[:, 6].min(), r[:, 6].max()))
print("  depth/true at hands (mean of L, R per clip): %.2f-%.2f median %.2f" % (np.nanmin(r[:, 9]), np.nanmax(r[:, 9]), np.nanmedian(r[:, 9])))
o = r[np.isfinite(r[:, 7])]
if len(o): print("  objects, %d clips: depth/true %.2f-%.2f median %.2f, within 7%%: %d, within 10%%: %d | after /k %.2f-%.2f median %.2f, within 7%%: %d, within 10%%: %d | median |log| %.3f -> %.3f" % (
    len(o), o[:, 7].min(), o[:, 7].max(), np.median(o[:, 7]), (np.abs(o[:, 7] - 1) <= 0.07).sum(), (np.abs(o[:, 7] - 1) <= 0.10).sum(), o[:, 8].min(), o[:, 8].max(), np.median(o[:, 8]), (np.abs(o[:, 8] - 1) <= 0.07).sum(), (np.abs(o[:, 8] - 1) <= 0.10).sum(), np.median(np.abs(np.log(o[:, 7]))), np.median(np.abs(np.log(o[:, 8])))))
