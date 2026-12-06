"""Measurement: a depth map against the truth at the hands and at the objects, per clip. Scratch.
    python hs_diag.py <depth file name> <clip names...>"""
import sys, os, cv2, numpy as np
S = os.path.expanduser("~/xray/scratch/chain/sweep3/"); G = os.path.expanduser("~/xray/scratch/oakink2/")
PALM = [0, 5, 9, 13, 17]
def surf(P, K, m, cell=4):
    """median over mask cells of the nearest projected point's depth: the visible surface of a point set"""
    uv = P @ K.T; u = (uv[:, 0] / uv[:, 2] / cell).astype(int); v = (uv[:, 1] / uv[:, 2] / cell).astype(int); H, W = m.shape[0] // cell, m.shape[1] // cell
    ok = (P[:, 2] > 0.05) & (u >= 0) & (u < W) & (v >= 0) & (v < H)
    if ok.sum() < 20: return np.nan, None
    z = np.full((H, W), np.inf); np.minimum.at(z, (v[ok], u[ok]), P[ok, 2]); mm = m[::cell, ::cell][:H, :W] & np.isfinite(z)
    return (float(np.median(z[mm])), mm) if mm.sum() >= 15 else (np.nan, None)
def run(s, dfile):
    R = S + s; g = np.load(G + s + "/gt.npz"); K = g["cam_K"][0]; Rg = g["cam_T_cam_world"]; T = len(Rg)
    df = R + "/" + dfile if os.path.exists(R + "/" + dfile) else G + s + "/" + dfile
    if not os.path.exists(df): print(s, "no", dfile); return
    D = np.load(df)["depth"]; T = min(T, len(D))
    HM = np.load(R + "/hand_masks_sam2.npz")["masks"]
    Jt = np.einsum("tij,htnj->htni", Rg[:, :3, :3], g["hand_joints_world"]) + Rg[None, :, None, :3, 3]
    out = [s[6:22]]
    for er in (7, 15):
        ker = np.ones((er, er), np.uint8); rr = [[], []]
        for h in (0, 1):
            for t in range(0, T, 2):
                J = Jt[h, t]
                if not np.isfinite(J).all() or HM[h, t].sum() < 800: continue
                m = cv2.erode(HM[h, t].astype(np.uint8), ker).astype(bool)
                if m.sum() < 150: continue
                d = cv2.resize(D[t].astype(np.float32), (m.shape[1], m.shape[0]), interpolation=cv2.INTER_NEAREST)
                dv = d[m]; dv = dv[dv > 0.05]                 # 0 = no reading (a skipped frame, or a pixel the model masks out)
                if len(dv) < 0.5 * m.sum(): continue
                rr[h].append(np.median(dv) / (J[PALM, 2].mean() - 0.01))
        out.append("hand er%d: L %.2f (%.2f-%.2f, n=%d) R %.2f (%.2f-%.2f, n=%d)" % (er, *sum(([np.median(x), *np.percentile(x, [10, 90]), len(x)] if len(x) > 5 else [np.nan] * 3 + [len(x)] for x in rr), [])))
    if not os.path.exists(G + s + "/obj_masks_sam2.npz"): print(" | ".join(out + ["objects: no truth-prompted masks"]), flush=True); return
    og = np.load(G + s + "/obj_gt.npz"); OM = np.load(G + s + "/obj_masks_sam2.npz")["masks"]; ker = np.ones((7, 7), np.uint8); ro = []; zo = []
    hands = HM.any(0)
    for i in range(len(og["obj_ids"])):
        r1 = []
        for t in range(0, T, 5):
            To = og["obj_T_world"][i, t]
            if not np.isfinite(To).all() or OM[i, t].sum() < 400: continue
            P = og["obj_points"][i] @ To[:3, :3].T + To[:3, 3]; P = P @ Rg[t, :3, :3].T + Rg[t, :3, 3]
            m = cv2.erode((OM[i, t] & ~hands[t]).astype(np.uint8), ker).astype(bool)
            zs, mm = surf(P, K, m)
            if mm is None: continue
            d = cv2.resize(D[t].astype(np.float32), (m.shape[1], m.shape[0]), interpolation=cv2.INTER_NEAREST)[::4, ::4][:mm.shape[0], :mm.shape[1]]
            dv = d[mm]; dv = dv[dv > 0.05]
            if len(dv) < 0.5 * mm.sum(): continue
            r1.append(np.median(dv) / zs); zo.append(zs)
        if len(r1) > 5: ro.append(np.median(r1))
    out.append("objects: %s (median %.2f, at %.2f m)" % (" ".join("%.2f" % x for x in ro), np.median(ro) if ro else np.nan, np.median(zo) if zo else np.nan))
    print(" | ".join(out), flush=True)
if __name__ == "__main__":
    for s in sys.argv[2:]: run(s, sys.argv[1])
