"""Stage 6.6, before object_mask_fit.py: turn each object the way its mask shows it. PROPOSED.

    python pipeline/obj_shape_match.py --clip <clip> --poses <start poses with mesh_scale> --points obj_points.npz \
        --masks obj_masks_clean.npz --out obj_pose_shape.npz [--hand_masks hand_masks_sam2.npz] [--jobs 14]

The mask fit keeps an object's direction near the pose estimator's guess and only moves and resizes it. When the
guess is wrong (a glass tube drawn lying down while its mask stands up) nothing corrects it. The mask shows the
shape, so on every frame with a mask:
  * the mesh is drawn at --dirs directions times --spins turns about its long axis, at the start pose's distance,
    with its outline's centre put on the mask's centre; the best few are then nudged sideways and nearer or farther;
  * the score is overlap of drawn outline and mask, where drawn pixels under a hand or another object's mask do not
    count against it (they are hidden, not wrong);
  * the frame takes the best direction only if it clearly beats the start pose's own score with the same nudging
    (--gain), is good in itself (--min_score), and the start pose was not already good (--frame_ok). Among
    directions within 0.03 of the best, the one nearest the start pose's is taken. An object whose start poses
    already draw its masks (--obj_ok at the median) is not touched: an outline alone can turn a box or a rack
    the wrong way round and still match (seen on the first run: the rack came out 3.9 times too big). A mask that is only a tip fits many directions about equally and is left alone:
    the fit carries the direction to it from the frames around.
For a long object the answer is the same turned end for end or spun about its axis; the one nearest the frame
before is taken, so the direction does not flip from frame to frame.
Writes the poses file's layout with T_cam_obj and T_world_obj replaced on the frames that changed, and
shape_matched (N, T), shape_score (N, T, 2): the start pose's score and the best. No ground truth is read.
"""
import argparse, multiprocessing as mp, os, sys
import cv2, numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

_G = {}
SIDE = 72                                                             # the comparison is made in a window shrunk to this many pixels


def candidates(axis, n_dir, n_spin):
    """Rotations (K, 3, 3) taking the unit vector `axis` to n_dir directions spread over the sphere, each with n_spin turns about it."""
    i = np.arange(n_dir) + 0.5; ph = np.arccos(1 - 2 * i / n_dir); th = np.pi * (1 + 5 ** 0.5) * i
    D = np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1); out = []
    for d in D:
        v = np.cross(axis, d); s = np.linalg.norm(v); c = float(axis @ d)
        R0 = Rotation.from_rotvec(v / s * np.arctan2(s, c)).as_matrix() if s > 1e-8 else (np.eye(3) if c > 0 else Rotation.from_rotvec(np.pi * np.roll(axis, 1)).as_matrix())
        for k in range(n_spin):
            out.append(Rotation.from_rotvec(d * 2 * np.pi * k / n_spin).as_matrix() @ R0)
    return np.array(out)


def outline(uv, shape):
    im = np.zeros(shape, np.uint8); q = np.round(uv).astype(int); g = (q[:, 0] >= 0) & (q[:, 0] < shape[1]) & (q[:, 1] >= 0) & (q[:, 1] < shape[0])
    im[q[g, 1], q[g, 0]] = 1
    return cv2.dilate(im, np.ones((3, 3), np.uint8)) > 0


def _one(job):
    o, t = job; M, OC, K, P, pts, C, a = _G["a"]; m = M[o, t]; ys, xs = np.where(m)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max(); pad = int(0.7 * max(x1 - x0, y1 - y0)) + 8
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad; k = SIDE / max(x1 - x0, y1 - y0); w, h = int((x1 - x0) * k) + 1, int((y1 - y0) * k) + 1
    A = np.array([[k, 0, -x0 * k], [0, k, -y0 * k]], np.float32)    # full picture -> window (the window may reach past the picture's edge)
    mm = cv2.warpAffine(m.astype(np.uint8), A, (w, h), flags=cv2.INTER_NEAREST) > 0; oc = cv2.warpAffine(OC[o][t].astype(np.uint8), A, (w, h), flags=cv2.INTER_NEAREST, borderValue=1) > 0
    if mm.sum() < 12:
        return o, t, None
    cm = np.array(np.where(mm)).mean(1)[::-1]; p = pts[o]; pc = p.mean(0); R0 = P[o, t, :3, :3]; z0 = float((R0 @ pc + P[o, t, :3, 3])[2]); f = K[0, 0] * k

    def draw(R, z, sh=(0.0, 0.0)):
        X = (p - pc) @ R.T; uv = f * X[:, :2] / (z + X[:, 2:3])
        return uv - uv.mean(0) + cm + sh                              # the drawn points' centre on the mask's centre, then nudged

    def score(uv):
        d = outline(uv, (h, w)); un = ((d & ~oc) | mm).sum()
        return (d & mm).sum() / un if un else 0.0
    def nudged(R):                                                    # the best this direction can do, nudged sideways and nearer or farther
        return max(((score(draw(R, z, (dx, dy))), z, (dx, dy)) for z in (z0 / 1.15, z0, z0 * 1.15) for dx in (-3, 0, 3) for dy in (-3, 0, 3)), key=lambda x: x[0])
    s0 = nudged(R0)[0]; sc = np.array([score(draw(R, z0)) for R in C[o]]); tried = [(nudged(C[o][i]), C[o][i]) for i in np.argsort(-sc)[:5]]
    top = max(x[0][0] for x in tried)                                 # among directions as good as the best, the one nearest the start pose's
    (s, z, sh), R = min((x for x in tried if x[0][0] >= top - 0.03), key=lambda x: np.linalg.norm(x[1] - R0))
    if s < a.min_score or s - s0 < a.gain or s0 >= a.frame_ok:
        return o, t, (s0, s, None)
    X = (p - pc) @ R.T; uv = f * X[:, :2] / (z + X[:, 2:3]); c_win = cm + sh - uv.mean(0)       # where the object's centre draws, in the window
    cu, cv_ = c_win[0] / k + x0, c_win[1] / k + y0; cen = z * np.array([(cu - K[0, 2]) / K[0, 0], (cv_ - K[1, 2]) / K[1, 1], 1.0])
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = cen - R @ pc
    return o, t, (s0, s, T)


def run(a):
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; K = c["cam_K"]
    po = np.load(a.poses, allow_pickle=True); out = {f: po[f] for f in po.files}; P = po["T_cam_obj"].astype(float).copy(); N, T = P.shape[:2]; T = min(T, len(Twc))
    sc = po["mesh_scale"] if "mesh_scale" in po.files else np.ones(N); pts = [sc[o] * x[::10] for o, x in enumerate(np.load(a.points, allow_pickle=True)["obj_points"])]
    M = np.load(a.masks)["masks"]; HM = np.load(a.hand_masks)["masks"].any(0) if a.hand_masks and os.path.exists(a.hand_masks) else np.zeros(M.shape[1:], bool)
    k9 = np.ones((9, 9), np.uint8); OC = []; C = []; long_ = []
    for o in range(N):
        oth = HM[:M.shape[1]].copy()
        for j in range(len(M)):
            if j != o:
                oth |= M[j]
        OC.append(np.array([cv2.dilate(x.astype(np.uint8), k9) > 0 for x in oth]) & ~M[o] if o < len(M) else None)
        q = pts[o] - pts[o].mean(0); ev, evec = np.linalg.eigh(q.T @ q); ax = evec[:, 2]; C.append(candidates(ax, a.dirs, a.spins)); long_.append((ax, float(np.sqrt(ev[2] / max(ev[1], 1e-12)))))
    _G["a"] = (M, OC, K, P, pts, C, a); matched = np.zeros((N, P.shape[1]), bool); S = np.full((N, P.shape[1], 2), np.nan); new = {}
    jobs = [(o, t) for o in range(min(N, len(M))) for t in range(T) if M[o, t].sum() >= a.min_px and np.isfinite(P[o, t]).all()]
    with mp.get_context("fork").Pool(a.jobs) as pool:
        for o, t, r in pool.imap_unordered(_one, jobs, chunksize=8):
            if r is not None:
                S[o, t] = r[:2]
                if r[2] is not None:
                    new[(o, t)] = r[2]
    for o in range(N):
        ax, ratio = long_[o]; fr = sorted(t for (oo, t) in new if oo == o); last = None
        if np.isfinite(S[o, :, 0]).any() and np.nanmedian(S[o, :, 0]) >= a.obj_ok:     # this object's start poses already draw its masks: left as it is
            print("object %d: the start pose's outline overlaps the mask %.2f (median) with the best nudge; left as it is" % (o, np.nanmedian(S[o, :, 0]))); continue
        eq = [np.eye(3)]
        if ratio >= 2.0:                                             # a long object: end for end, and spun about its axis, draw the same
            perp = np.cross(ax, [1.0, 0, 0]) if abs(ax[0]) < 0.9 else np.cross(ax, [0, 1.0, 0]); perp /= np.linalg.norm(perp)
            spins = [Rotation.from_rotvec(ax * 2 * np.pi * i / 12).as_matrix() for i in range(12)]; flip = Rotation.from_rotvec(np.pi * perp).as_matrix()
            eq = spins + [s_ @ flip for s_ in spins]
        for t in fr:
            Tn = new[(o, t)]; pc = pts[o].mean(0); cen = Tn[:3, :3] @ pc + Tn[:3, 3]; Rw = Twc[t, :3, :3] @ Tn[:3, :3]
            if last is not None and len(eq) > 1:                     # the same drawing, nearest in the world to the frame before
                Rw = min((Rw @ e for e in eq), key=lambda r: np.linalg.norm(r - last))
            last = Rw; Rc = Twc[t, :3, :3].T @ Rw; P[o, t, :3, :3] = Rc; P[o, t, :3, 3] = cen - Rc @ pc; matched[o, t] = True
        have = np.isfinite(S[o, :, 1]); n = int(have.sum())
        if n:
            print("object %d (long axis %.1f times the next): %d frames with a mask; the start pose's outline overlaps the mask %.2f (median), the best direction %.2f; turned on %d frames" % (
                o, ratio, n, np.nanmedian(S[o, :, 0]), np.nanmedian(S[o, :, 1]), int(matched[o].sum())))
    out["T_cam_obj"] = P; Tw = np.full(P.shape, np.nan); Tw[:, :T] = np.einsum("tij,ntjk->ntik", Twc[:T], P[:, :T]); out["T_world_obj"] = Tw
    np.savez_compressed(a.out, shape_matched=matched, shape_score=S, **out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k_ in ("clip", "poses", "points", "masks", "out"):
        ap.add_argument("--" + k_, required=True)
    ap.add_argument("--hand_masks", default=""); ap.add_argument("--dirs", type=int, default=120); ap.add_argument("--spins", type=int, default=4)
    ap.add_argument("--min_px", type=int, default=300); ap.add_argument("--min_score", type=float, default=0.5); ap.add_argument("--gain", type=float, default=0.1)
    ap.add_argument("--frame_ok", type=float, default=0.7, help="a frame whose start pose already overlaps its mask this well is not turned")
    ap.add_argument("--obj_ok", type=float, default=0.65, help="an object whose start poses overlap their masks this well at the median is not touched at all")
    ap.add_argument("--jobs", type=int, default=min(14, os.cpu_count() or 1))
    run(ap.parse_args())
