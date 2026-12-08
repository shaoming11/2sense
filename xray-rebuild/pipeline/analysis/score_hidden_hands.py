"""Hidden vs visible hand-frames on ARCTIC (occl_gt.npz): finger flicker and error against truth, per clip variant."""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, clipdata
from hidden_grasp import hand_frame
from scipy.spatial.transform import Rotation as Rr
work, clips, seqs = sys.argv[1], sys.argv[2].split(","), sys.argv[3:]
rows = {cl: {k: [] for k in ["fing_h", "fing_v", "turnch_h", "turnch_v", "ra_h", "ra_v", "pa_h", "pa_v"]} for cl in clips}
def pa(X, Y):
    X = X - X.mean(0); Y = Y - Y.mean(0); U, S, Vt = np.linalg.svd(X.T @ Y); d = np.sign(np.linalg.det(U @ Vt)); D = np.diag([1, 1, d])
    Rm = U @ D @ Vt; s = (S * [1, 1, d]).sum() / (X ** 2).sum(); return np.linalg.norm(s * X @ Rm - Y, axis=1).mean()
for sq in seqs:
    d = os.path.join(work, sq); g = np.load(os.path.join(d, "gt.npz")); G = np.load(os.path.join(d, "occl_gt.npz"))
    hid = (G["inview"] > 0.9) & (G["occl"] >= 0.8); vis = (G["inview"] > 0.9) & (G["occl"] < 0.4)
    Tg = g["cam_T_cam_world"]; HJ = g["hand_joints_world"]
    for cl in clips:
        meta, c = clipdata.load(os.path.join(d, cl)); J = c["hand_joints"]; src = c["hand_source"]; Tcw = np.linalg.inv(c["cam_T_world_cam"]); T = J.shape[1]
        for h in range(2):
            F = hand_frame(J[h]); L = np.einsum("tjk,tkl->tjl", J[h] - F[:, None, :3, 3], F[:, :3, :3])
            fm = np.full(T, np.nan); fm[1:] = np.linalg.norm(L[1:] - L[:-1], axis=2).mean(1) * 1000
            tr = np.full(T, np.nan)
            for t in range(T - 1):
                if np.isfinite(F[t]).all() and np.isfinite(F[t + 1]).all():
                    tr[t] = np.degrees(np.linalg.norm((Rr.from_matrix(F[t, :3, :3]).inv() * Rr.from_matrix(F[t + 1, :3, :3])).as_rotvec()))
            tc = np.full(T, np.nan); tc[1:] = np.abs(np.diff(tr))
            for t in range(T):
                if not (np.isfinite(J[h, t]).all() and np.isfinite(HJ[h, t]).all()) or src[h, t] < 1: continue
                cls = "h" if hid[h, t] else "v" if vis[h, t] else None
                if cls is None: continue
                a = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; b = HJ[h, t] @ Tg[t, :3, :3].T + Tg[t, :3, 3]
                r = rows[cl]; r["ra_" + cls].append(np.linalg.norm((a - a[0]) - (b - b[0]), axis=1).mean() * 1000); r["pa_" + cls].append(pa(a, b) * 1000)
                if np.isfinite(fm[t]): r["fing_" + cls].append(fm[t])
                if np.isfinite(tc[t]): r["turnch_" + cls].append(tc[t])
print("%-28s | %-34s | %-34s" % ("", "behind the object (truth)", "visible (truth)"))
print("%-28s | %5s %5s %6s %6s %5s | %5s %5s %6s %6s %5s" % ("clip", "n", "fing", "fingp90", "tchp90", "WA/PA", "n", "fing", "fingp90", "tchp90", "WA/PA"))
def _p(x, q):
    return np.percentile(x, q) if len(x) else np.nan
def _m(x):
    return np.median(x) if len(x) else np.nan
def _a(x):
    return np.mean(x) if len(x) else np.nan
for cl, r in rows.items():
    print("%-28s | %5d %5.1f %6.1f %6.2f %3.0f/%2.0f | %5d %5.1f %6.1f %6.2f %3.0f/%2.0f" % (cl, len(r["ra_h"]), _m(r["fing_h"]), _p(r["fing_h"], 90), _p(r["turnch_h"], 90), _a(r["ra_h"]), _a(r["pa_h"]),
          len(r["ra_v"]), _m(r["fing_v"]), _p(r["fing_v"], 90), _p(r["turnch_v"], 90), _a(r["ra_v"]), _a(r["pa_v"])))
print("fing: fingers' motion in the hand's frame, mm/frame (median, p90); tchp90: change of turn rate, deg/frame^2 p90; WA: wrist-aligned joint error in the camera frame, mm; PA: Procrustes-aligned, mm")
# the hidden-hand test itself against the truth, where a clip has hand_steady.npz
for cl in clips:
    tp = fp = fn = 0
    for sq in seqs:
        f = os.path.join(work, sq, cl, "hand_steady.npz")
        if not os.path.exists(f): continue
        Hs = np.load(f); 
        if "hidden" not in Hs.files: continue
        G = np.load(os.path.join(work, sq, "occl_gt.npz")); tr = (G["inview"] > 0.9) & (G["occl"] >= 0.8); n = min(tr.shape[1], Hs["hidden"].shape[1])
        hd = Hs["hidden"][:, :n]; tr = tr[:, :n]; tp += (hd & tr).sum(); fp += (hd & ~tr).sum(); fn += (~hd & tr).sum()
    if tp + fp: print("%s hidden test: flagged %d, precision %.2f, recall %.2f (truth: >=80%% of joints behind an object)" % (cl, tp + fp, tp / (tp + fp), tp / max(tp + fn, 1)))
