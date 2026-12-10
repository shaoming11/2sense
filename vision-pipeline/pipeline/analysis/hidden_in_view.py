"""Which clips have a hand inside the picture but hidden (behind an object or the other hand), not out of view? Truth only.

    python pipeline/analysis/hidden_in_view.py [root=outputs/oakink2-pilot] [--clip clip_hawor]

Per sequence (a folder with gt.npz, obj_gt.npz, video.mp4), per hand and frame, from the true hand joints, the true
object surfaces and the true camera:
  in view    at least 18 of the 21 joints project inside the picture, in front of the camera;
  hidden     a joint is hidden when something lies in front of it along its ray: a true object's surface (its points
             drawn with a z-buffer on a 4 px grid and closed, so the surface has no holes) or the other hand (its
             joints as 12 mm balls) at least 15 mm nearer the camera. A hand-frame counts as hidden in view when it
             is in view and at least --frac (default half) of its joints are hidden.
--save writes the per-frame result next to the truth (hidden_in_view.npz). With --clip, also how many of those hand-frames the pipeline's estimator saw (hand_source >= the observed code), so a
clip where the estimator lost the hand while it was in the picture shows up.
Prints one line per sequence, sorted by hidden-in-view hand-frames, and the longest run of such frames; with --clip
also the in-view hand-frames the estimator did not see, hidden or not.
"""
import argparse, glob, os, sys
import cv2, numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("root", nargs="?", default="outputs/oakink2-pilot"); ap.add_argument("--clip", default="clip_hawor")
ap.add_argument("--cell", type=int, default=4); ap.add_argument("--frac", type=float, default=0.5, help="share of joints hidden for a hand-frame to count")
ap.add_argument("--only", nargs="*", default=None, help="only these sequence names")
ap.add_argument("--save", action="store_true", help="write <sequence>/hidden_in_view.npz: in_view, hidden (2, T), hidden_share (2, T)")
a = ap.parse_args()


def zbuffer(Xc, K, W, H, cell):
    """nearest depth per cell of a cell x cell grid, holes closed (grey erosion of 1/z), inf where nothing"""
    k = Xc[:, 2] > 0.05; uv = (Xc[k] @ K.T)[:, :2] / Xc[k, 2:]; z = Xc[k, 2]
    u = (uv[:, 0] // cell).astype(int); v = (uv[:, 1] // cell).astype(int); hc, wc = H // cell + 1, W // cell + 1
    g = (u >= 0) & (u < wc) & (v >= 0) & (v < hc); zb = np.full((hc, wc), np.inf, np.float32); np.minimum.at(zb, (v[g], u[g]), z[g])
    inv = np.where(np.isfinite(zb), 1 / zb, 0).astype(np.float32)
    inv = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))       # fill pinholes between surface samples
    return np.where(inv > 0, 1 / np.maximum(inv, 1e-6), np.inf)


rows = []
for d in sorted(glob.glob(os.path.join(a.root, "*/gt.npz"))):
    d = os.path.dirname(d)
    if a.only and os.path.basename(d) not in a.only:
        continue
    if not os.path.exists(d + "/obj_gt.npz") or not os.path.exists(d + "/video.mp4"):
        continue
    gt = np.load(d + "/gt.npz"); og = np.load(d + "/obj_gt.npz", allow_pickle=True); G = gt["cam_T_cam_world"]; T = len(G)
    K = gt["cam_K"]; K = K[0] if K.ndim == 3 else K
    cap = cv2.VideoCapture(d + "/video.mp4"); W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)); cap.release()
    J = gt["hand_joints_world"][:, :T]                                            # (2, T, 21, 3)
    hid = np.zeros((2, T), bool); inview = np.zeros((2, T), bool); share = np.full((2, T), np.nan)
    for t in range(T):
        if not np.isfinite(G[t]).all():
            continue
        objs = [((og["obj_points"][i] @ og["obj_T_world"][i, t, :3, :3].T + og["obj_T_world"][i, t, :3, 3]) @ G[t, :3, :3].T + G[t, :3, 3])
                for i in range(len(og["obj_ids"])) if np.isfinite(og["obj_T_world"][i, t]).all()]
        zb = zbuffer(np.concatenate(objs), K, W, H, a.cell) if objs else np.full((H // a.cell + 1, W // a.cell + 1), np.inf)
        Jc = [J[h, t] @ G[t, :3, :3].T + G[t, :3, 3] if np.isfinite(J[h, t]).all() else None for h in (0, 1)]
        for h in (0, 1):
            X = Jc[h]
            if X is None or (X[:, 2] < 0.05).any():
                continue
            uv = (X @ K.T)[:, :2] / X[:, 2:]; ins = (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)
            if ins.sum() < 18:
                continue
            inview[h, t] = True
            u = np.clip((uv[:, 0] // a.cell).astype(int), 0, zb.shape[1] - 1); v = np.clip((uv[:, 1] // a.cell).astype(int), 0, zb.shape[0] - 1)
            occ = zb[v, u] < X[:, 2] - 0.015
            O = Jc[1 - h]
            if O is not None and (O[:, 2] > 0.05).all():                          # the other hand's joints as 12 mm balls
                ou = (O @ K.T)[:, :2] / O[:, 2:]; rad = K[0, 0] * 0.012 / O[:, 2]
                near = np.linalg.norm(uv[:, None] - ou[None], axis=2) < rad[None]; front = O[None, :, 2] < X[:, 2:3] - 0.015
                occ |= (near & front).any(1)
            share[h, t] = occ[ins].mean(); hid[h, t] = share[h, t] >= a.frac
    if a.save:
        np.savez(d + "/hidden_in_view.npz", in_view=inview, hidden=hid, hidden_share=share, frac=a.frac)
    seen = None
    if a.clip and os.path.exists(os.path.join(d, a.clip, "clip.npz")):
        _, c = clipdata.load(os.path.join(d, a.clip)); seen = c["hand_observed"][:, :T]
    runs = []
    for h in (0, 1):
        e = np.flatnonzero(np.diff(np.r_[0, hid[h].astype(int), 0])); runs += [e[k + 1] - e[k] for k in range(0, len(e), 2)]
    rows.append((int(hid.sum()), os.path.basename(d), T, int(inview.sum()), max(runs) if runs else 0,
                 int((hid & seen).sum()) if seen is not None else -1, [int(hid[h].sum()) for h in (0, 1)], int((inview & ~seen).sum()) if seen is not None else -1))
print("%-28s %5s %9s %8s %8s %8s %12s %16s" % ("sequence", "T", "in view", "hidden", "longest", "seen", "left/right", "in view, unseen"))
for n, name, T, iv, lr, sn, lr2, un in sorted(rows, reverse=True):
    print("%-28s %5d %9d %8d %8d %8s %12s %16s" % (name, T, iv, n, lr, sn if sn >= 0 else "-", "%d/%d" % tuple(lr2), un if un >= 0 else "-"))
