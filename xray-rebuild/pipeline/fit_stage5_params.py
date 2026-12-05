"""Fit stage 5's two constants on benchmark sequences and write them, with their source, for run_clip.py.

    python pipeline/fit_stage5_params.py <work root> <pose file> <out json> [--rule_off]
    e.g. pipeline/fit_stage5_params.py outputs/oakink2-pilot obj_pose_fp_none.npz pipeline/params/stage5_oakink2.json

  rest_wrist_cam_m   per hand, the median true wrist position (camera frame) on frames where the
                     hand was not observed, over every sequence (the end-to-end chain's resting
                     constant, without the leave-one-out)
  hold_threshold_m   the nearness-after-slide threshold that minimises mean wrist error on the
                     unseen frames of every sequence (the chain's fit, without the held-out scene)
  lock_only_in_view  true unless --rule_off: the threshold is fitted with the in-view rule on (a lock
                     is kept only when the carried hand projects inside the image; 5 Dec), using each
                     clip's own cam_K and image_size. The fit prints both rules.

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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from test_stage5_equiv import chain_in_view, e2e_definitions  # noqa: E402

THRESHOLDS = (0.0, 0.002, 0.005, 0.01, 0.015, 0.02, 0.03, 0.05, 0.08, 0.12, 0.2, 0.3)


def main():
    work, pose, out = sys.argv[1:4]
    gate = "--rule_off" not in sys.argv[4:]
    ns = e2e_definitions(work, pose)
    S = [ns["load"](d.rstrip("/")) for d in sorted(glob.glob(work + "/*__*/"))
         if os.path.basename(d.rstrip("/")) != ns["REF"] and os.path.exists(d + ns["CLIP"])]
    S = [q for q in S if q is not None]
    view = {}
    for q in S:
        m, a = clipdata.load(os.path.join(work, q["s"], ns["CLIP"]))
        view[q["s"]] = (a["cam_K"], m["image_size"])
    rest = [np.median(np.concatenate([q["hg"][h][q["hg_ok"][h] & ~q["seen"][h], 0] for q in S]), axis=0) for h in (0, 1)]
    best = {}
    for g in (False, True):
        best[g] = (np.inf, None)
        for thr in THRESHOLDS:
            v, n = [], 0
            for q in S:
                H, lab = chain_in_view(ns, q, thr, rest, *(view[q["s"]] if g else (None, None)))
                m = (lab > 0) & q["hg_ok"]
                v.append(np.linalg.norm(H[:, :, 0] - q["hg"][:, :, 0], axis=2)[m])
                n += int((lab == 1).sum())
            e = np.concatenate(v).mean()
            print("in-view rule %s, threshold %.3f m: mean unseen wrist error %.0f mm, %d locked hand-frames" % (
                "on " if g else "off", thr, e * 1000, n))
            if e < best[g][0]:
                best[g] = (e, thr)
    other = best[not gate]
    best = best[gate]
    doc = {
        "hold_threshold_m": best[1],
        "rest_wrist_cam_m": [[float(x) for x in r] for r in rest],
        "lock_only_in_view": gate,
        "contact_m": float(ns["CONTACT"]),
        "fit_unseen_wrist_error_mm": round(float(best[0]) * 1000, 1),
        "other_rule": {"lock_only_in_view": not gate, "hold_threshold_m": other[1],
                       "fit_unseen_wrist_error_mm": round(float(other[0]) * 1000, 1)},
        "source": "fitted on %d OakInk2 sequences (%s, object poses %s, hands %s) by fit_stage5_params.py on %s; "
                  "learned from this dataset's ground truth, so the resting constant is not expected to transfer to "
                  "other footage (spec row 5.3)" % (len(S), os.path.basename(os.path.normpath(work)), pose, ns["CLIP"],
                                                    datetime.date.today().isoformat()),
        "sequences": [q["s"] for q in S],
    }
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w") as f:
        json.dump(doc, f, indent=1)
    print("wrote %s: in-view rule %s, threshold %.3f m, rest left %s right %s" % (out, "on" if gate else "off", best[1], np.round(rest[0], 3), np.round(rest[1], 3)))


if __name__ == "__main__":
    main()
