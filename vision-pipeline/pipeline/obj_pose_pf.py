"""A rigid object's pose by sampling: a particle filter and a smoother over the clip. PROPOSED.

    python pipeline/obj_pose_pf.py <run folder> [--init obj_pose_fit.npz] [--clip clip_fs] [--points obj_points.npz]
        [--object 0] [--n 300] [--out obj_pose_pf.npz]

Agreed with the user 7 Dec. Their idea: "sample candidates until the mesh matches the mask" (they named an unscented
Kalman filter). A box-like object looks alike flipped or turned a quarter, so its pose has several separate good
answers; a Kalman filter keeps one Gaussian and would average them into a pose between two. Particles keep each.
  start      at the first frame the object is seen, --n poses: the --init pose (the mask fit) turned by each of the
             24 turns that map a box onto itself (about the points' centre and main axes), plus noise.
  move       frame to frame, a pose moves with the hand that carries it (the hand within --near_m of the object's
             centre (its nearest joint): the hand's own motion, hidden_grasp.hand_frame from the --clip's joints), else stays; plus noise
             (--sigma_turn_deg, --sigma_move_m; larger while carried).
  weigh      on frames where the object's SAM 2 mask has at least --min_px pixels: the mesh's points drawn through the
             camera, their outline (convex hull) against the mask, both away from the hands (the same overlap as the
             score), exp((overlap - 1) / --tau); and the depth: the near half of the drawn points against the depth
             map's median inside the mask, Gaussian --sigma_depth_m. Frames without a mask weigh nothing.
  renew      resampled when the effective count falls under half; on seen frames --inject of them are replaced by the
             --init pose of that frame turned by a random box turn, so a lost mode can come back.
  smooth     the most likely single path through the stored particles (Viterbi): each step scored by its weight and
             by how far it is from where the step before would have moved it (same noise as above).
Writes --out in the layout of the --init file, T_cam_obj and T_world_obj replaced on the frames from the first to the
last seen frame (others kept). Then refine with object_mask_fit.py --poses <out>. Prints the overlap of --init and of
the path on the seen frames, and how many frames the path turned more than 45 degrees away from --init.
Limits: the overlap scores the outline only, so turns that keep the outline (a box spun end over end) stay ambiguous;
the depth term separates them only where the depth map is good to a few cm.
"""
import argparse, itertools, json, os, sys
import cv2, numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from hidden_grasp import hand_frame  # noqa: E402


def box_turns():
    """The 24 rotations that map an axis-aligned box onto itself (signed permutation matrices, det +1)."""
    out = []
    for p in itertools.permutations(range(3)):
        for s in itertools.product((1, -1), repeat=3):
            m = np.zeros((3, 3))
            for i in range(3):
                m[i, p[i]] = s[i]
            if np.linalg.det(m) > 0:
                out.append(m)
    return np.array(out)


def rot_angle(Ra, Rb):
    c = (np.einsum("...ij,...ij->...", Ra, Rb) - 1) / 2
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--init", default="obj_pose_fit.npz"); ap.add_argument("--clip", default="clip_fs")
    ap.add_argument("--points", default="obj_points.npz"); ap.add_argument("--masks", default="obj_masks_meshed.npz"); ap.add_argument("--object", type=int, default=0)
    ap.add_argument("--n", type=int, default=300); ap.add_argument("--min_px", type=int, default=150); ap.add_argument("--near_m", type=float, default=0.06)
    ap.add_argument("--sigma_turn_deg", type=float, nargs=2, default=[1.5, 6.0], help="per frame: resting, carried")
    ap.add_argument("--sigma_move_m", type=float, nargs=2, default=[0.002, 0.008], help="per frame: resting, carried")
    ap.add_argument("--tau", type=float, default=0.05); ap.add_argument("--sigma_depth_m", type=float, default=0.03); ap.add_argument("--inject", type=float, default=0.05)
    ap.add_argument("--scale", type=int, default=4, help="the overlap is measured on the picture shrunk this many times"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--trans_k", type=float, default=1.0, help="the smoother's step noise, in units of the filter's: 3 let the path flip 158 degrees in a frame to gain outline overlap (24 frames over 20 degrees on the bag clip)")
    ap.add_argument("--mode_window", type=int, default=0, help="keep --init's own path and use the smoother only to choose which of its 24 box turns, the most common over this many frames (0: the smoother's path itself, which jitters: its particles carry their noise)")
    ap.add_argument("--out", default="obj_pose_pf.npz")
    a = ap.parse_args(); R = a.run.rstrip("/"); o = a.object; rng = np.random.default_rng(a.seed)
    _, c = clipdata.load(os.path.join(R, a.clip)); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); K = c["cam_K"]; T = len(Twc); J = c["hand_joints"]
    po = np.load(os.path.join(R, a.init)); Tw0 = po["T_world_obj"][o].copy(); sc = float(po["mesh_scale"][o]) if "mesh_scale" in po.files else 1.0
    P = np.load(os.path.join(R, a.points))["obj_points"][o] * sc
    Ps = P[rng.choice(len(P), min(600, len(P)), replace=False)]
    M = np.load(os.path.join(R, a.masks))["masks"][o]; H, W = M.shape[1:]
    HM = np.load(os.path.join(R, "hand_masks_sam2.npz"))["masks"].any(0)
    d = np.load(os.path.join(R, "depth_metric3d_rs.npz")); D = d["depth"]; di = {int("".join(ch for ch in str(f) if ch.isdigit())): i for i, f in enumerate(d["frames"])}
    h_, w_ = H // a.scale, W // a.scale; Ks = K.copy(); Ks[:2] /= a.scale
    seen = np.array([t < len(M) and M[t].sum() >= a.min_px for t in range(T)])
    idx = np.where(seen)[0]; t0, t1 = int(idx[0]), int(idx[-1]) + 1
    F = [hand_frame(J[h]) for h in (0, 1)]
    # the box turns about the points' centre and main axes
    cen = P.mean(0); _, _, Vt = np.linalg.svd(P - cen, full_matrices=False); Q = Vt.T
    S = np.array([Q @ b @ Q.T for b in box_turns()]); Sx = np.tile(np.eye(4), (len(S), 1, 1)); Sx[:, :3, :3] = S; Sx[:, :3, 3] = cen - S @ cen
    obs = {}
    for t in idx:                                                         # masks, hands, depth at the small size
        m = cv2.resize(M[t].astype(np.uint8), (w_, h_), interpolation=cv2.INTER_AREA) > 0
        hv = cv2.resize((cv2.dilate(HM[t].astype(np.uint8), np.ones((9, 9), np.uint8)) > 0).astype(np.uint8), (w_, h_), interpolation=cv2.INTER_NEAREST) == 0
        zm = np.nan
        i = di.get(int(t))
        if i is not None:
            mz = cv2.resize(m.astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
            mz &= cv2.resize(hv.astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
            z = D[i][mz]; z = z[np.isfinite(z) & (z > 0.05)]
            zm = float(np.median(z)) if len(z) > 30 else np.nan
        obs[int(t)] = (m, hv, zm)

    def weigh(Tw, t):
        """log weight of poses Tw (n, 4, 4) at frame t; also the overlap."""
        m, hv, zm = obs[t]; Tc = np.einsum("ij,njk->nik", Tcw[t], Tw)
        X = np.einsum("nij,pj->npi", Tc[:, :3, :3], Ps) + Tc[:, None, :3, 3]
        iou = np.zeros(len(Tw)); dz = np.full(len(Tw), 0.0)
        for k in range(len(Tw)):
            z = X[k, :, 2]
            if (z < 0.05).any():
                continue
            uv = X[k] @ Ks.T; uv = (uv[:, :2] / uv[:, 2:]).astype(np.int32)
            uv = np.clip(uv, -4 * w_, 4 * w_)
            dr = np.zeros((h_, w_), np.uint8); cv2.fillConvexPoly(dr, cv2.convexHull(uv), 1); dr = dr > 0
            iou[k] = (dr & m & hv).sum() / max(((dr | m) & hv).sum(), 1)
            if np.isfinite(zm):
                dz[k] = np.median(z[z <= np.median(z)]) - zm
        lw = (iou - 1) / a.tau - 0.5 * (dz / a.sigma_depth_m) ** 2
        return lw, iou

    def move(Tw, t):
        """deterministic part of the step t-1 -> t, and whether carried"""
        best = None
        for h in (0, 1):
            Fa, Fb = F[h][t - 1], F[h][t]
            if not (np.isfinite(Fa).all() and np.isfinite(Fb).all()):
                continue
            cw = np.median(np.einsum("nij,j->ni", Tw[:, :3, :3], cen) + Tw[:, :3, 3], 0)
            dist = np.linalg.norm(J[h, t - 1] - cw, axis=1).min()              # the nearest joint, not the wrist: an eraser held in the fingers is 10 cm from it
            if best is None or dist < best[0]:
                best = (dist, Fb @ np.linalg.inv(Fa))
        if best is not None and best[0] <= a.near_m:
            return np.einsum("ij,njk->nik", best[1], Tw), True
        return Tw.copy(), False

    def noise(Tw, carried, scale=1.0):
        st = np.radians(a.sigma_turn_deg[int(carried)]) * scale; sm = a.sigma_move_m[int(carried)] * scale
        Rn = Rotation.from_rotvec(rng.normal(0, st, (len(Tw), 3))).as_matrix()
        out = Tw.copy(); cw = np.einsum("nij,j->ni", Tw[:, :3, :3], cen) + Tw[:, :3, 3]      # turn about the object's centre
        out[:, :3, :3] = Rn @ Tw[:, :3, :3]; out[:, :3, 3] = cw - np.einsum("nij,j->ni", out[:, :3, :3], cen) + rng.normal(0, sm, (len(Tw), 3))
        return out

    def from_init(t, n):
        k = rng.integers(0, len(Sx), n); return noise(np.einsum("ij,njk->nik", Tw0[t], Sx[k]), False)

    n = a.n; X = np.concatenate([np.einsum("ij,njk->nik", Tw0[t0], Sx), from_init(t0, n - len(Sx))])
    store, LW = np.zeros((t1 - t0, n, 4, 4)), np.zeros((t1 - t0, n)); lw = np.zeros(n); carried_at = np.zeros(t1 - t0, bool)
    for t in range(t0, t1):
        if t > t0:
            X, car = move(X, t); carried_at[t - t0] = car; X = noise(X, car)
            if seen[t] and np.isfinite(Tw0[t]).all() and a.inject > 0:
                k = rng.choice(n, int(a.inject * n), replace=False); X[k] = from_init(t, len(k))
        if seen[t]:
            lo, _ = weigh(X, t); lw = lw + lo
        store[t - t0] = X; LW[t - t0] = lo if seen[t] else 0
        w = np.exp(lw - lw.max()); w /= w.sum()
        if 1.0 / (w ** 2).sum() < n / 2:                                   # resample (systematic)
            cs = np.cumsum(w); u = (rng.random() + np.arange(n)) / n; X = X[np.minimum(np.searchsorted(cs, u), n - 1)]; lw = np.zeros(n)
        if (t - t0) % 50 == 0:
            print("frame %d/%d" % (t, t1), flush=True)
    # Viterbi through the stored particles
    best = LW[0].copy(); back = np.zeros((t1 - t0, n), int)
    for k in range(1, t1 - t0):
        t = t0 + k; pred, car = move(store[k - 1], t)
        st = np.radians(a.sigma_turn_deg[int(car)]); sm = a.sigma_move_m[int(car)]
        ang = np.radians(rot_angle(pred[:, None, :3, :3], store[k][None, :, :3, :3]))
        cp = np.einsum("nij,j->ni", pred[:, :3, :3], cen) + pred[:, :3, 3]; cc = np.einsum("nij,j->ni", store[k][:, :3, :3], cen) + store[k][:, :3, 3]
        tr = -0.5 * (ang / (a.trans_k * st)) ** 2 - 0.5 * (np.linalg.norm(cp[:, None] - cc[None], axis=2) / (a.trans_k * sm)) ** 2
        tot = best[:, None] + tr; back[k] = tot.argmax(0); best = tot.max(0) + LW[k]
    path = np.zeros((t1 - t0, 4, 4)); j = int(best.argmax())
    for k in range(t1 - t0 - 1, -1, -1):
        path[k] = store[k, j]; j = back[k, j]
    if a.mode_window:                                                     # only which box turn of --init the path is in, held over a window
        ang = np.stack([rot_angle(path[:, :3, :3], np.einsum("tij,jk->tik", Tw0[t0:t1, :3, :3], S_[:3, :3])) for S_ in Sx], 1)     # (t, 24)
        ang = np.nan_to_num(ang, nan=180.0); pick = ang.argmin(1); hw = a.mode_window // 2; sm = pick.copy()
        for k in range(len(pick)):
            sm[k] = np.bincount(pick[max(0, k - hw):k + hw + 1], minlength=len(Sx)).argmax()
        path = np.where(np.isfinite(Tw0[t0:t1]).all((1, 2))[:, None, None], np.einsum("tij,tjk->tik", Tw0[t0:t1], Sx[sm]), path)
        print("box turns used (index: frames):", dict(zip(*[x.tolist() for x in np.unique(sm, return_counts=True)])))
    Tw = po["T_world_obj"].copy(); Tw[o, t0:t1] = path
    i0 = [weigh(Tw0[t][None], int(t))[1][0] for t in idx if np.isfinite(Tw0[t]).all()]; i1 = [weigh(path[t - t0][None], int(t))[1][0] for t in idx]
    turned = rot_angle(path[:, :3, :3], Tw0[t0:t1, :3, :3]); turned = turned[np.isfinite(turned)]
    rep = dict(frames=[t0, t1], seen=int(len(idx)), carried_frames=int(carried_at.sum()), init_overlap_median=round(float(np.median(i0)), 3), path_overlap_median=round(float(np.median(i1)), 3),
               path_overlap_share_over_half=round(float(np.mean(np.array(i1) > 0.5)), 3), frames_turned_over_45_from_init=int((turned > 45).sum()))
    out = dict(po); out.update(T_world_obj=Tw, T_cam_obj=np.einsum("tij,otjk->otik", Tcw, Tw), pf_report=json.dumps(rep))
    np.savez_compressed(os.path.join(R, a.out), **out)
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
