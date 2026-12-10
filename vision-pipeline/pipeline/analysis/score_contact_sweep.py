"""Score L.1 contact variants over a folder of clips. Runs on a Mac.

    python pipeline/analysis/score_contact_sweep.py <folder> [<folder> ...] --variant "name:args" [--variant ...]

Each clip folder holds contact_labels.npz, hands23.npz, video.mp4 and gt/labels_gt.json (make_label_gt.py). For each
variant, contact_segments.py runs with the given arguments into a scratch file, and the pooled numbers are printed:
frame precision / recall / F1 over both hands; segment F1 at IoU 0.5; grasp and release timing over segments matched
one-to-one (IoU 0.25 or more): median frames between matched starts, and between matched ends; and how many true
segments were matched. (Timing to the nearest estimated edge was dropped: it rewards fragmented contact.)
"""
import argparse, json, os, shlex, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from label_common import seg_f1, seg_iou  # noqa: E402


def score(folders, args):
    tp = fp = fn = 0; m50 = ne = nt = 0; gs, rs, f1s = [], [], []; mg, mr, nm = [], [], 0
    for F in folders:
        for c in sorted(os.listdir(F)):
            d = os.path.join(F, c)
            if not os.path.exists(os.path.join(d, "gt", "labels_gt.json")) or not os.path.exists(os.path.join(d, "hands23.npz")):
                continue
            subprocess.run([sys.executable, os.path.join(HERE, "..", "contact_segments.py"), d, "--out", "cs_sweep_tmp.json"] + args,
                           check=True, capture_output=True)
            E = json.load(open(os.path.join(d, "cs_sweep_tmp.json")))["contacts"]; G = json.load(open(os.path.join(d, "gt", "labels_gt.json")))
            T = G["n_frames"]; ctp = cfp = cfn = 0
            for h in ("left", "right"):
                e = [(s["start"], s["end"]) for s in E if s["hand"] == h]; t = [(s["start"], s["end"]) for s in G["contacts"] if s["hand"] == h]
                em = np.zeros(T, bool); tm = np.zeros(T, bool)
                for a, b in e: em[a:b + 1] = True
                for a, b in t: tm[a:b + 1] = True
                ctp += (em & tm).sum(); cfp += (em & ~tm).sum(); cfn += (~em & tm).sum()
                m50 += seg_f1(e, t, 0.5)[1]; ne += len(e); nt += len(t)
                for a, b in t:
                    if e:
                        gs.append(min(abs(x - a) for x, _ in e)); rs.append(min(abs(y - b) for _, y in e))
                pairs = sorted(((seg_iou(p_, q), i, j) for i, p_ in enumerate(e) for j, q in enumerate(t)), reverse=True); ue, ut = set(), set()
                for iou, i, j in pairs:                         # one-to-one matching, IoU >= 0.25
                    if iou < 0.25: break
                    if i in ue or j in ut: continue
                    ue.add(i); ut.add(j); mg.append(abs(e[i][0] - t[j][0])); mr.append(abs(e[i][1] - t[j][1]))
            tp += ctp; fp += cfp; fn += cfn
            p, r = ctp / max(ctp + cfp, 1), ctp / max(ctp + cfn, 1); f1s.append(2 * p * r / max(p + r, 1e-9))
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return dict(p=p, r=r, f1=2 * p * r / max(p + r, 1e-9), seg50=2 * m50 / max(ne + nt, 1), grasp=np.median(gs) if gs else np.nan,
                release=np.median(rs) if rs else np.nan, f1_med=np.median(f1s), n=len(f1s), ne=ne, nt=nt,
                mgrasp=np.median(mg) if mg else np.nan, mrel=np.median(mr) if mr else np.nan, matched=len(mg))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("folders", nargs="+"); ap.add_argument("--variant", action="append", required=True)
    a = ap.parse_args()
    print("%-34s %5s %5s %5s %7s %8s %8s %7s  segs est/true" % ("variant", "prec", "rec", "F1", "segF1.5", "m.grasp", "m.relse", "matched"))
    for v in a.variant:
        name, _, args = v.partition(":")
        r = score(a.folders, shlex.split(args))
        print("%-34s %5.2f %5.2f %5.2f %7.2f %8.0f %8.0f %4d/%-3d %d/%d (%d clips)" % (name, r["p"], r["r"], r["f1"], r["seg50"], r["mgrasp"], r["mrel"], r["matched"], r["nt"], r["ne"], r["nt"], r["n"]))


if __name__ == "__main__":
    main()
