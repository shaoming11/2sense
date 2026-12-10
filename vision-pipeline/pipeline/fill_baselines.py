"""Stage 5, the trivial fills every real candidate has to beat. PROPOSED.

    python fill_baselines.py --clip <clip> --mano <MANO folder> --out_prefix <path>

For every frame where the clip's hand was not estimated from the image
(hand_source < 2, including frames with nothing at all), the hand is replaced by:

  <prefix>_hold      the last seen hand, frozen in the WORLD
  <prefix>_holdcam   the last seen hand, frozen relative to the CAMERA (it rides with
                     the head; an arm hanging at the wearer's side does roughly this)
  <prefix>_interp    a straight blend from the last seen hand to the next seen one

Before the first seen frame the next seen hand is used, and after the last seen
frame the last one. Filled frames are marked "infilled". Frames from the image are
left exactly as they were.
"""
import argparse
import copy
import os
import sys

import numpy as np
import torch
from scipy.spatial.transform import Rotation, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import mano_torch  # noqa: E402

PARAMS = ("hand_global_orient", "hand_pose", "hand_betas", "hand_transl")


def neighbours(seen):
    """For each frame: index of the last seen frame at or before it, and the next at or after (-1 if none)."""
    T = len(seen)
    last, nxt = np.full(T, -1), np.full(T, -1)
    k = -1
    for t in range(T):
        if seen[t]:
            k = t
        last[t] = k
    k = -1
    for t in range(T - 1, -1, -1):
        if seen[t]:
            k = t
        nxt[t] = k
    return last, nxt


def fill_hand(a, h, mode, Twc):
    seen = a["hand_source"][h] >= clipdata.OBSERVED_FROM
    out = {k: a[k][h].copy() for k in PARAMS}
    if not seen.any():
        return out, seen
    last, nxt = neighbours(seen)
    for t in np.where(~seen)[0]:
        i, j = last[t], nxt[t]
        if i < 0:
            i = j
        if j < 0:
            j = i
        if mode == "interp" and i != j:
            w = (t - i) / (j - i)
            for k in ("hand_pose", "hand_betas", "hand_transl"):
                out[k][t] = (1 - w) * a[k][h][i] + w * a[k][h][j]
            rots = Rotation.from_rotvec(np.stack([a["hand_global_orient"][h][i], a["hand_global_orient"][h][j]]))
            out["hand_global_orient"][t] = Slerp([0, 1], rots)(w).as_rotvec()
            continue
        src = i if (mode != "interp" or last[t] >= 0) else j
        for k in PARAMS:
            out[k][t] = a[k][h][src]
        if mode == "holdcam":
            M = Twc[t] @ np.linalg.inv(Twc[src])                   # carries the hand with the camera
            R0 = Rotation.from_rotvec(a["hand_global_orient"][h][src]).as_matrix()
            out["hand_global_orient"][t] = Rotation.from_matrix(M[:3, :3] @ R0).as_rotvec()
            wrist = a["hand_joints"][h][src, 0]                    # the hand turns about its wrist
            pivot = wrist - a["hand_transl"][h][src]
            out["hand_transl"][t] = M[:3, :3] @ wrist + M[:3, 3] - pivot
    return out, seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--mano", required=True)
    ap.add_argument("--out_prefix", required=True)
    args = ap.parse_args()
    meta, a = clipdata.load(args.clip)
    models = mano_torch.load_pair(args.mano, **mano_torch.convention_for(meta))
    for mode in ("hold", "holdcam", "interp"):
        out = {k: v.copy() for k, v in a.items()}
        for h in (0, 1):
            res, seen = fill_hand(a, h, mode, a["cam_T_world_cam"])
            ok = np.isfinite(res["hand_transl"]).all(axis=1)
            for k in PARAMS:
                out[k][h] = res[k]
            if ok.any():
                t = lambda k: torch.as_tensor(res[k][ok], dtype=torch.float64)  # noqa: E731
                with torch.no_grad():
                    out["hand_joints"][h][ok] = models[h](*(t(k) for k in PARAMS), joints_only=True)[1].numpy()
            out["hand_source"][h] = np.where(seen, a["hand_source"][h],
                                             np.where(ok, clipdata.SOURCE_INFILLED, clipdata.SOURCE_MISSING))
        out["hand_observed"] = out["hand_source"] >= clipdata.OBSERVED_FROM
        m = copy.deepcopy(meta)
        m["fill"] = {"method": mode, "by": "fill_baselines.py"}
        clipdata.save(args.out_prefix + "_" + mode, m, out)
        errors, _ = clipdata.validate(args.out_prefix + "_" + mode)
        for e in errors:
            print("ERROR:", e)


if __name__ == "__main__":
    main()
