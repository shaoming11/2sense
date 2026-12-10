"""A long object's axis against truth, by stretch of the clip, for one or more poses files. Scoring only.

    python pipeline/analysis/obj_axis_vs_truth.py <run folder> <truth sequence folder> --poses a.npz b.npz --object 4 --truth 1 \
        [--points obj_points_glass.npz] --spans 0-150 151-374 375-500 600-716 717-742 743-1030

Per stretch and file: the angle between the object's long axis and the true one in 3D (median, 90th percentile), the part of it seen in the
picture, the difference in lean towards or away from the camera, and how far the centre is off along the true object's length in the picture (px).
An overlay can look right with the 3D axis far off: a stick leaning towards the camera draws like one leaning away.
"""
import argparse, os
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("gt"); ap.add_argument("--poses", nargs="+", required=True); ap.add_argument("--object", type=int, required=True); ap.add_argument("--truth", type=int, required=True)
ap.add_argument("--points", default="obj_points.npz"); ap.add_argument("--spans", nargs="+", required=True); a = ap.parse_args(); R = a.run.rstrip("/")
pts = np.load(os.path.join(R, a.points), allow_pickle=True)["obj_points"][a.object]; g = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True); gt = np.load(os.path.join(a.gt, "gt.npz")); C = gt["cam_T_cam_world"]; K = gt["cam_K"]; T = len(C)
ax = lambda p: (lambda q: np.linalg.eigh(q.T @ q)[1][:, 2])(p - p.mean(0)); eL = ax(pts); c0 = pts.mean(0); tp = g["obj_points"][a.truth]; tE = ax(tp); tc = tp.mean(0)  # noqa: E731
TT = np.einsum("tij,tjk->tik", C, g["obj_T_world"][a.truth][:T]); ta = np.einsum("tij,j->ti", TT[:, :3, :3], tE); tcen = np.einsum("tij,j->ti", TT[:, :3, :3], tc) + TT[:, :3, 3]
pr = lambda X, t: K[t][:2, :2] @ (X[:2] / X[2]) + K[t][:2, 2]  # noqa: E731
for pf in a.poses:
    P = np.load(os.path.join(R, pf), allow_pickle=True)["T_cam_obj"].astype(float)[a.object][:T]; ok = np.isfinite(P).all((1, 2)); A = np.einsum("tij,j->ti", P[:, :3, :3], eL); cen = np.einsum("tij,j->ti", P[:, :3, :3], c0) + P[:, :3, 3]; print(pf)
    e = np.full(T, np.nan); pic = np.full(T, np.nan); lean = np.full(T, np.nan); along = np.full(T, np.nan)
    for t in np.where(ok)[0]:
        x, y = A[t], ta[t] / np.linalg.norm(ta[t]); e[t] = np.degrees(np.arccos(np.clip(abs(x @ y), 0, 1))); d = abs(np.degrees(np.arctan2(x[1], x[0]) - np.arctan2(y[1], y[0]))) % 180; pic[t] = min(d, 180 - d)
        y = y if x[:2] @ y[:2] >= 0 else -y; lean[t] = np.degrees(np.arcsin(np.clip(x[2], -1, 1)) - np.arcsin(np.clip(y[2], -1, 1)))
        if min(cen[t][2], tcen[t][2]) > 0.05:
            u = pr(tcen[t] + 0.05 * y, t) - pr(tcen[t] - 0.05 * y, t); along[t] = abs((pr(cen[t], t) - pr(tcen[t], t)) @ (u / max(np.linalg.norm(u), 1e-9)))
    for sp in a.spans:
        lo, hi = (int(v) for v in sp.split("-")); m = ok.copy(); m[:lo] = False; m[hi + 1:] = False
        if m.sum():
            print("  frames %-9s %3d with a pose | axis off truth %5.1f deg (90th pct %5.1f) | in the picture %5.1f | lean, ours minus truth %+6.1f (abs %5.1f) | centre off along the true object %3.0f px" % (
                sp, m.sum(), np.median(e[m]), np.percentile(e[m], 90), np.median(pic[m]), np.median(lean[m]), np.median(np.abs(lean[m])), np.nanmedian(along[m])))
