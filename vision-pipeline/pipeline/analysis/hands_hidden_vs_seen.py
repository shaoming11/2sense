"""Hand error on frames where the hand is in the picture but hidden, against frames where it is in the picture and not. Scoring only.

    python pipeline/analysis/hands_hidden_vs_seen.py <run folder> [<run folder> ...] [--clips clip_hawor clip_hawor_s6g clip_final]

Each run folder needs gt/gt.npz and gt/hidden_in_view.npz (analysis/hidden_in_view.py --save, copied in). Per clip of
the run and per group of hand-frames:
  hidden      in the picture, at least the saved share of joints behind a true object or the other hand;
  visible     in the picture, not hidden;
  out         not in the picture (fewer than 18 joints inside it).
Errors, each hand in its own camera's frame (ours through our camera, truth through the true one), median over
hand-frames that have both: joints (mean over the 21), wrist, and joints with the wrist taken off both (the hand's
shape and pose without where it is). And how many of the group's hand-frames the clip has a hand on at all.
"""
import argparse, os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("runs", nargs="+"); ap.add_argument("--clips", nargs="+", default=["clip_hawor", "clip_hawor_s6g", "clip_final"])
a = ap.parse_args()
print("%-26s %-15s %-8s %6s %8s %8s %8s %8s" % ("run", "clip", "group", "frames", "has hand", "joints", "wrist", "shape"))
for R in a.runs:
    R = R.rstrip("/"); gt = np.load(R + "/gt/gt.npz"); hv = np.load(R + "/gt/hidden_in_view.npz"); G = gt["cam_T_cam_world"]; T = len(G)
    Jt = np.einsum("tij,htnj->htni", G[:, :3, :3], gt["hand_joints_world"][:, :T]) + G[None, :, None, :3, 3]
    groups = {"hidden": hv["hidden"], "visible": hv["in_view"] & ~hv["hidden"], "out": ~hv["in_view"] & np.isfinite(Jt).all((2, 3))}
    for cn in a.clips:
        if not os.path.exists(os.path.join(R, cn, "clip.npz")):
            continue
        _, c = clipdata.load(os.path.join(R, cn)); Tcw = np.linalg.inv(c["cam_T_world_cam"]); n = min(T, len(Tcw))
        Je = np.full_like(Jt, np.nan); Je[:, :n] = np.einsum("tij,htnj->htni", Tcw[:n, :3, :3], c["hand_joints"][:, :n]) + Tcw[None, :n, None, :3, 3]
        ok = np.isfinite(Je).all((2, 3)) & np.isfinite(Jt).all((2, 3))
        e_j = 1000 * np.linalg.norm(Je - Jt, axis=3).mean(2); e_w = 1000 * np.linalg.norm(Je[:, :, 0] - Jt[:, :, 0], axis=2)
        e_s = 1000 * np.linalg.norm((Je - Je[:, :, :1]) - (Jt - Jt[:, :, :1]), axis=3).mean(2)
        for g, m in groups.items():
            k = m & ok
            if m.sum() == 0:
                continue
            f = lambda e: "%8.0f" % np.median(e[k]) if k.any() else "       -"  # noqa: E731
            print("%-26s %-15s %-8s %6d %7.0f%% %s %s %s" % (os.path.basename(R)[:26], cn, g, m.sum(), 100 * k.sum() / m.sum(), f(e_j), f(e_w), f(e_s)))
