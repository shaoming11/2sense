"""Fit stage 5's two constants on benchmark sequences and write them, with their source, for run_clip.py.

    python pipeline/fit_stage5_params.py <work root> <pose file> <out json>
    e.g. pipeline/fit_stage5_params.py outputs/oakink2-pilot obj_pose_fp_none.npz pipeline/params/stage5_oakink2.json

  rest_wrist_cam_m   per hand, the median true wrist position (camera frame) on frames where the
                     hand was not observed, over every sequence (the end-to-end chain's resting
                     constant, without the leave-one-out)
  hold_threshold_m   the nearness-after-slide threshold that minimises mean wrist error on the
                     unseen frames of every sequence (the chain's fit, without the held-out scene)

These are learned from OakInk2's ground truth; the spec (row 5.3) says the constant will not
transfer to other footage as is. The file says so, so a run on new video reports it.
"""
import datetime
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
from test_stage5_equiv import e2e_definitions  # noqa: E402

THRESHOLDS = (0.0, 0.002, 0.005, 0.01, 0.015, 0.02, 0.03, 0.05, 0.08)


def main():
    work, pose, out = sys.argv[1:4]
    ns = e2e_definitions(work, pose)
    S = [ns["load"](d.rstrip("/")) for d in sorted(glob.glob(work + "/*__*/"))
         if os.path.basename(d.rstrip("/")) != ns["REF"] and os.path.exists(d + ns["CLIP"])]
    S = [q for q in S if q is not None]
    rest = [np.median(np.concatenate([q["hg"][h][q["hg_ok"][h] & ~q["seen"][h], 0] for q in S]), axis=0) for h in (0, 1)]
    best = (np.inf, None)
    for thr in THRESHOLDS:
        v = []
        for q in S:
            H, lab = ns["chain"](q, set(), thr, rest)
            m = (lab > 0) & q["hg_ok"]
            v.append(np.linalg.norm(H[:, :, 0] - q["hg"][:, :, 0], axis=2)[m])
        e = np.concatenate(v).mean()
        print("threshold %.3f m: mean unseen wrist error %.0f mm" % (thr, e * 1000))
        if e < best[0]:
            best = (e, thr)
    doc = {
        "hold_threshold_m": best[1],
        "rest_wrist_cam_m": [[float(x) for x in r] for r in rest],
        "contact_m": float(ns["CONTACT"]),
        "fit_unseen_wrist_error_mm": round(float(best[0]) * 1000, 1),
        "source": "fitted on %d OakInk2 sequences (%s, object poses %s, hands %s) by fit_stage5_params.py on %s; "
                  "learned from this dataset's ground truth, so the resting constant is not expected to transfer to "
                  "other footage (spec row 5.3)" % (len(S), os.path.basename(os.path.normpath(work)), pose, ns["CLIP"],
                                                    datetime.date.today().isoformat()),
        "sequences": [q["s"] for q in S],
    }
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w") as f:
        json.dump(doc, f, indent=1)
    print("wrote %s: threshold %.3f m, rest left %s right %s" % (out, best[1], np.round(rest[0], 3), np.round(rest[1], 3)))


if __name__ == "__main__":
    main()
