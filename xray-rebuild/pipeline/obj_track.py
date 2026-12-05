"""Stage 4.4, object pose by following image points on the object. PROPOSED. CPU only.

    python pipeline/obj_track.py --frames <folder of numbered .jpg> --K fx fy cx cy --objects objects_found.json \
        --masks obj_masks_meshed.npz --init obj_pose_megapose_rgb.npz --out obj_pose_track.npz [--hand_masks hand_masks_sam2.npz]

Why: a pose tool that makes a fresh guess per frame gives an object that shakes (5 Dec: the steps that end on
MegaPose's full search move 3 times as far against the mask as the others). Here the pose tool is asked once,
and after that the pose comes from pixels that were followed from one frame to the next.

Per object:
  1. Start: the --init pose on the estimated frame nearest the frame the mesh was made on (objects.json "frame";
     the mesh step picks a frame where the object is whole and no hand is on it). With --clip: of the estimates
     within --start_window frames of it, the one nearest their median position in the clip's world (one estimate
     alone can be a bad one, and the track keeps whatever it starts from).
  2. Corner points inside the object's mask, outside the hand masks, are put on the mesh at that pose: each takes
     the nearest-to-camera mesh vertex that draws within 2.5 px of it.
  3. Forwards to the end and backwards to the start: the points are followed with KLT (pyramidal Lucas-Kanade),
     kept only if following them back lands within 1 px, they are still on the (dilated) object mask and not on a
     hand mask. The frame's pose is the one that draws the points' mesh positions on their pixels: PnP with RANSAC
     replaced 5 Dec by a least-squares fit started from the previous pose, with a term that holds the pose where it
     was unless the pixels say otherwise (--prior: a small object's distance is barely pinned by its points, and
     free PnP let it slide along the ray). Points over 3 px are dropped for good.
  4. Every --refill frames, or when fewer than --min_keep points are left, new corners are added and put on the
     mesh at the current pose.
  5. Lost (fewer than 6 inliers, a jump over --max_jump_m in one frame, or no mask): if within 15 frames the last
     pose still draws the mesh on the mask, new points are taken at that pose (no jump). Otherwise no pose, until a
     frame where --init has an estimate; the track restarts from that estimate (a jump).

Output in the pose files' layout: T_cam_obj (N, T, 4, 4) NaN where none, registered (N, T) frames with a pose,
vis_px (N, T), obj_ids, n_points (N, T) inliers used, restarts (N,).
Limits: the absolute pose is only as good as the start pose and the mesh (a mesh 20% too big sits 20% too far, and
stays there); points added later sit on the mesh at an already drifted pose, so error builds up slowly between
restarts; an object with no texture gives few points; a restart is a jump.
"""
import argparse, glob, json, os
import numpy as np
import cv2
import trimesh
from scipy.spatial import cKDTree
from scipy.optimize import least_squares

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True); ap.add_argument("--K", nargs=4, type=float, required=True); ap.add_argument("--objects", required=True)
ap.add_argument("--masks", required=True); ap.add_argument("--init", required=True); ap.add_argument("--out", required=True); ap.add_argument("--hand_masks", default="")
ap.add_argument("--max_points", type=int, default=150); ap.add_argument("--min_keep", type=int, default=40); ap.add_argument("--refill", type=int, default=10)
ap.add_argument("--max_jump_m", type=float, default=0.05); ap.add_argument("--prior", type=float, default=0.3, help="weight of staying at the previous pose, in pixels per point for a move of --prior_m or a turn of --prior_rad; 0 = off")
ap.add_argument("--clip", default="", help="a clip folder, for the camera path: lets the start pose be chosen among the estimates near the mesh frame")
ap.add_argument("--start_window", type=int, default=30); ap.add_argument("--prior_m", type=float, default=0.005); ap.add_argument("--prior_rad", type=float, default=0.035); ap.add_argument("--min_px", type=int, default=300)
a = ap.parse_args()

fx, fy, cx, cy = a.K; K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
files = sorted(glob.glob(os.path.join(a.frames, "*.jpg"))); objs = json.load(open(a.objects)); base = os.path.dirname(os.path.abspath(a.objects))
M = np.load(a.masks)["masks"]; N, T = M.shape[:2]; T = min(T, len(files))
init = np.load(a.init, allow_pickle=True); P0 = init["T_cam_obj"].astype(float)
H = None
if a.hand_masks and os.path.exists(a.hand_masks):
    hm = np.load(a.hand_masks); H = hm["masks"] if "masks" in hm.files else hm[hm.files[0]]
    H = H.any(0) if H.ndim == 4 else H
gray = [cv2.cvtColor(cv2.imread(f), cv2.COLOR_BGR2GRAY) for f in files[:T]]
k5 = np.ones((5, 5), np.uint8); k9 = np.ones((9, 9), np.uint8)
LK = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))


def hand(t):
    return cv2.dilate(H[t].astype(np.uint8), k9) > 0 if H is not None and t < len(H) else np.zeros(gray[0].shape, bool)


def lift(V, T_co, pts):
    """Mesh position (object frame) of each image point at pose T_co: the nearest-to-camera vertex drawn within 2.5 px. Returns X (n, 3), ok (n,)."""
    Vc = V @ T_co[:3, :3].T + T_co[:3, 3]; z = Vc[:, 2]; uv = (Vc @ K.T)[:, :2] / np.maximum(z[:, None], 1e-6)
    tree = cKDTree(uv); X = np.zeros((len(pts), 3)); ok = np.zeros(len(pts), bool)
    for i, nb in enumerate(tree.query_ball_point(pts, 2.5)):
        if nb:
            nb = np.array(nb); X[i] = V[nb[z[nb].argmin()]]; ok[i] = True
    return X, ok


def seed(t, V, T_co, have):
    """New corners on the object at frame t, away from the points already held."""
    m = cv2.erode(M[o, t].astype(np.uint8), k5) > 0; m &= ~hand(t); mm = m.astype(np.uint8) * 255
    for p in have:
        cv2.circle(mm, (int(p[0]), int(p[1])), 5, 0, -1)
    n = a.max_points - len(have)
    if n <= 0 or mm.sum() == 0:
        return np.zeros((0, 2), np.float32), np.zeros((0, 3))
    c = cv2.goodFeaturesToTrack(gray[t], maxCorners=n, qualityLevel=0.005, minDistance=3, mask=mm)
    if c is None:
        return np.zeros((0, 2), np.float32), np.zeros((0, 3))
    c = c.reshape(-1, 2); X, ok = lift(V, T_co, c)
    return c[ok].astype(np.float32), X[ok]


def pose_of(X, p, T_prev):
    """The pose that draws X on p, started from the previous pose and held to it where the pixels do not say otherwise.
    Returns (T_co or None, inlier index)."""
    if len(X) < 6:
        return None, None
    R0 = T_prev[:3, :3]; t0_ = T_prev[:3, 3]; w = a.prior * np.sqrt(len(X))

    def res(x, sel):
        R = cv2.Rodrigues(x[:3])[0] @ R0; Xc = X[sel] @ R.T + t0_ + x[3:]; uv = (Xc @ K.T)[:, :2] / np.maximum(Xc[:, 2:], 1e-6)
        return np.concatenate([(uv - p[sel]).ravel(), w * x[:3] / a.prior_rad, w * x[3:] / a.prior_m])
    sel = np.ones(len(X), bool)
    for _ in range(2):                                                    # fit, drop points over 3 px, fit again
        if sel.sum() < 6:
            return None, None
        sol = least_squares(res, np.zeros(6), args=(sel,), loss="huber", f_scale=2.0, max_nfev=30)
        e = np.linalg.norm(res(sol.x, np.ones(len(X), bool))[:2 * len(X)].reshape(-1, 2), axis=1); sel = e < 3.0
    if sel.sum() < max(6, 0.4 * len(X)) or np.linalg.norm(sol.x[3:]) > a.max_jump_m:
        return None, None
    Tn = np.eye(4); Tn[:3, :3] = cv2.Rodrigues(sol.x[:3])[0] @ R0; Tn[:3, 3] = t0_ + sol.x[3:]
    return (Tn, np.where(sel)[0]) if Tn[2, 3] > 0.1 else (None, None)


def agrees(V, T_co, t):
    """Does the mesh drawn at T_co still sit on the object's mask at frame t (boxes overlap by half)?"""
    Vc = V[::20] @ T_co[:3, :3].T + T_co[:3, 3]
    if (Vc[:, 2] < 0.05).any():
        return False
    uv = (Vc @ K.T)[:, :2] / Vc[:, 2:]; ys, xs = np.nonzero(M[o, t]); b1 = [uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max()]; b2 = [xs.min(), ys.min(), xs.max(), ys.max()]
    iw = min(b1[2], b2[2]) - max(b1[0], b2[0]); ih = min(b1[3], b2[3]) - max(b1[1], b2[1])
    return iw > 0 and ih > 0 and iw * ih / ((b1[2] - b1[0]) * (b1[3] - b1[1]) + (b2[2] - b2[0]) * (b2[3] - b2[1]) - iw * ih) >= 0.5


Twc = None
if a.clip:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import clipdata
    Twc = clipdata.load(a.clip)[1]["cam_T_world_cam"]; T = min(T, len(Twc))
out = np.full((N, T, 4, 4), np.nan); npts = np.zeros((N, T), int); restarts = np.zeros(N, int); reseeds = np.zeros(N, int)
has0 = np.isfinite(P0).all((2, 3))
for o in range(N):
    ob = objs[o]; mesh = trimesh.load(os.path.join(base, ob["mesh"]), force="mesh"); V = np.asarray(mesh.vertices, float) * (0.001 if ob.get("mesh_units") == "mm" else 1.0)
    if len(V) > 80000:
        V = V[np.random.default_rng(0).choice(len(V), 80000, replace=False)]
    est = np.where(has0[o, :T])[0]
    if not len(est):
        print("object %d: no start pose; skipped" % o); continue
    tm = int(ob.get("frame", est[0])); t0 = int(est[np.abs(est - tm).argmin()])
    if Twc is not None:                                                   # of the estimates near the mesh frame, the one whose world position the others agree with
        near = est[np.abs(est - tm) <= a.start_window]
        if len(near) >= 3:
            cw = np.einsum("tij,tj->ti", Twc[near, :3, :3], P0[o, near, :3, 3]) + Twc[near, :3, 3]
            t0 = int(near[np.linalg.norm(cw - np.median(cw, 0), axis=1).argmin()])
    for step in (1, -1):
        Tc = P0[o, t0].copy(); p, X = seed(t0, V, Tc, []); out[o, t0] = Tc; npts[o, t0] = len(p); lost = len(p) < 6; since = 0; gap = 0
        t = t0
        while 0 <= t + step < T:
            u = t + step; vis = M[o, u].sum() >= a.min_px
            if not lost and vis and len(p):
                q, st, _ = cv2.calcOpticalFlowPyrLK(gray[t], gray[u], p.reshape(-1, 1, 2), None, **LK); r, st2, _ = cv2.calcOpticalFlowPyrLK(gray[u], gray[t], q, None, **LK)
                q = q.reshape(-1, 2); keep = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm(r.reshape(-1, 2) - p, axis=1) < 1.0)
                md = cv2.dilate(M[o, u].astype(np.uint8), k9) > 0; hd = hand(u); qi = np.round(q).astype(int)
                inb = (qi[:, 0] >= 0) & (qi[:, 0] < md.shape[1]) & (qi[:, 1] >= 0) & (qi[:, 1] < md.shape[0]); keep &= inb
                keep[inb] &= md[qi[inb, 1], qi[inb, 0]] & ~hd[qi[inb, 1], qi[inb, 0]]
                p, X = q[keep].astype(np.float32), X[keep]; Tn, inl = pose_of(X, p, Tc)
                if Tn is None:
                    lost = True
                else:
                    Tc = Tn; p, X = p[inl], X[inl]; out[o, u] = Tc; npts[o, u] = len(p); since += 1
                    if len(p) < a.min_keep or since >= a.refill:
                        pn, Xn = seed(u, V, Tc, p); p = np.concatenate([p, pn]); X = np.concatenate([X, Xn]); since = 0
            else:
                lost = True
            if lost and vis and gap <= 15 and agrees(V, Tc, u):          # the last pose still sits on the mask: new points there, no jump
                pn, Xn = seed(u, V, Tc, [])
                if len(pn) >= 6:
                    p, X = pn, Xn; out[o, u] = Tc; npts[o, u] = len(p); lost = False; since = 0; reseeds[o] += 1
            if lost and vis and has0[o, u]:                               # restart from the pose tool's estimate on this frame
                pn, Xn = seed(u, V, P0[o, u], [])
                if len(pn) >= 6:
                    Tc = P0[o, u].copy(); p, X = pn, Xn; out[o, u] = Tc; npts[o, u] = len(p); lost = False; since = 0; restarts[o] += 1
            gap = gap + 1 if lost else 0
            t = u
    print("object %d (%s): start frame %d, pose on %d of %d frames (the pose tool: %d), %d restarts from the pose tool, %d reseeds in place, median points %d" % (
        o, ob["id"], t0, np.isfinite(out[o]).all((1, 2)).sum(), T, has0[o, :T].sum(), restarts[o], reseeds[o], np.median(npts[o][npts[o] > 0]) if (npts[o] > 0).any() else 0), flush=True)
np.savez_compressed(a.out, T_cam_obj=out, registered=np.isfinite(out).all((2, 3)), vis_px=M[:, :T].reshape(N, T, -1).sum(2), obj_ids=init["obj_ids"], n_points=npts, restarts=restarts, reseeds=reseeds,
                    model="obj_track.py: KLT points on the mesh + PnP, started from %s" % os.path.basename(a.init))
