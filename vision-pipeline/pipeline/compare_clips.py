"""Compare two candidates' clips on the SAME frames.

    python compare_clips.py --work <folder of sequences> --a clip_hawor --b clip_mint

eval_clip_hands.py scores each candidate on the frames that candidate estimated from the
image. Those sets differ, so its rows cannot be compared directly: a candidate that only
attempts easy frames would look better. Here every row is computed on the hand-frames
that BOTH candidates estimated from the image, and separately on the frames where the
ground-truth hand is out of view and both still give an estimate.
"""
import argparse
import glob
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import eval_clip_hands as ech  # noqa: E402

COLS = ["PA", "PA-16", "px", "cam", "dz", "W", "WA", "W-sim", "WA-sim"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    args = ap.parse_args()
    BASE = [c for c in COLS if c not in ("W", "WA", "W-sim", "WA-sim")]
    SETS = ("img", "oov")
    rows = {n: {st: {c: [] for c in COLS} for st in SETS} for n in (args.a, args.b)}
    both_img, both_oov, view = [], [], []
    for d in sorted(glob.glob(os.path.join(args.work, "*", "gt.npz"))):
        seq = os.path.dirname(d)
        if not all(os.path.exists(os.path.join(seq, n, "clip.npz")) for n in (args.a, args.b)):
            continue
        sa, sb = ech.score_sequence(seq, args.a), ech.score_sequence(seq, args.b)
        img = (sa["source"] >= clipdata.SOURCE_IMAGE_INTERP) & (sb["source"] >= clipdata.SOURCE_IMAGE_INTERP)
        est = (sa["source"] >= clipdata.SOURCE_INFILLED) & (sb["source"] >= clipdata.SOURCE_INFILLED)
        masks = {"img": img & sa["in_view"], "oov": est & ~sa["in_view"]}
        both_img.append(masks["img"])
        both_oov.append(masks["oov"])
        view.append(sa["in_view"])
        for n, s in ((args.a, sa), (args.b, sb)):
            for st in SETS:
                # World rows are fitted on this set's frames only (see eval_clip_hands.world_rows).
                w = ech.world_rows(s, masks[st])
                for c in COLS:
                    rows[n][st][c].append(s["rows"][c] if c in BASE else w[c])
    cat = lambda v: np.concatenate(v, axis=1)  # noqa: E731
    both_img, both_oov, view = cat(both_img), cat(both_oov), cat(view)
    print("hand-frames: %d in view, %d out of view" % (view.sum(), (~view).sum()))
    print("  median is given for px because a few left/right mix-ups dominate its mean")
    for title, m, st in (("in view, both estimated from the image", both_img, "img"),
                         ("out of view, both give an estimate", both_oov, "oov")):
        print("\n%s: %d hand-frames" % (title, m.sum()))
        print("%-12s %s %8s" % ("", " ".join("%7s" % c for c in COLS), "px med"))
        for n in (args.a, args.b):
            vals = []
            for c in COLS:
                v = cat(rows[n][st][c])[m]
                v = v[np.isfinite(v)]
                vals.append("%7.1f" % v.mean() if len(v) else "     --")
            px = cat(rows[n][st]["px"])[m]
            px = px[np.isfinite(px)]
            print("%-12s %s %8.1f" % (n, " ".join(vals), np.median(px) if len(px) else float("nan")))


if __name__ == "__main__":
    main()
