"""Re-express a clip's hands under known camera intrinsics. PROPOSED.

    python refocus_clip.py --clip <in> --out <out> --K fx fy cx cy

For a candidate that estimates its own focal length and cannot be given one (MINT).
Each hand is moved rigidly, per frame, so that:
  * its wrist lands on the same pixel through the known intrinsics as it did
    through the candidate's own, and
  * its depth is scaled by known focal / candidate focal, which keeps the hand's
    size in pixels with its size in metres unchanged.
The candidate's focal is the geometric mean of its fx and fy when they disagree.
Not corrected: the hand's rotation (a wrong focal also tilts it slightly) and the
camera path, which the candidate also derived from its own focal length.
"""
import argparse
import copy
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--K", nargs=4, type=float, required=True, metavar=("fx", "fy", "cx", "cy"))
    args = ap.parse_args()
    meta, a = clipdata.load(args.clip)
    Km = a["cam_K"]
    if Km.ndim != 2:
        sys.exit("per-frame intrinsics are not handled")
    fx, fy, cx, cy = args.K
    Kt = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
    Twc = a["cam_T_world_cam"]
    Tcw = np.linalg.inv(Twc)
    out = {k: v.copy() for k, v in a.items()}
    for h in (0, 1):
        w = np.einsum("tij,tj->ti", Tcw[:, :3, :3], a["hand_joints"][h][:, 0]) + Tcw[:, :3, 3]     # wrist, camera
        u = Km[0, 0] * w[:, 0] / w[:, 2] + Km[0, 2]
        v = Km[1, 1] * w[:, 1] / w[:, 2] + Km[1, 2]
        z = w[:, 2] * np.sqrt(fx * fy) / np.sqrt(Km[0, 0] * Km[1, 1])
        new = np.stack([(u - cx) * z / fx, (v - cy) * z / fy, z], axis=1)
        delta = np.einsum("tij,tj->ti", Twc[:, :3, :3], new - w)                                    # world
        out["hand_transl"][h] = a["hand_transl"][h] + delta
        out["hand_joints"][h] = a["hand_joints"][h] + delta[:, None]
    out["cam_K"] = Kt
    meta = copy.deepcopy(meta)
    meta["fields"]["cam_K"] = {"stage": 1, "producer": "refocus_clip.py", "status": "given"}
    for k in ("hand_transl", "hand_joints"):
        meta["fields"][k]["producer"] += ", moved by refocus_clip.py from focal (%.0f, %.0f)" % (Km[0, 0], Km[1, 1])
    clipdata.save(args.out, meta, out)
    errors, _ = clipdata.validate(args.out)
    for e in errors:
        print("ERROR:", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
