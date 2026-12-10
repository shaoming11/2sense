"""Hidden grasps: an object that comes out of (or goes into) a container in the hand. PROPOSED.

    python pipeline/hidden_grasp.py <run folder> --clip clip_final --poses obj_pose_s6.npz \
        [--container container_mask.npz] [--out_poses obj_pose_hg.npz] [--out_clip clip_hg]

The user's goal for these stretches (7 Dec 2026): the hand goes in, grasps, and comes out holding the object
in the right grip. The path inside the container is not measured; it is made consistent, and tagged.

Per rigid object (obj_pose_s6.npz, masks in obj_masks_meshed.npz), "seen" = its SAM 2 mask has at least --min_px
pixels (stretches shorter than --min_seen frames are mask blips, not sightings). On seen frames the object's position
comes from the poses given: object_mask_fit.py's (points fitted to the mask outline) by default; with --mask_centre,
the median of the depth map's points under its mask (for raw estimator poses, whose position is not trusted).
A hand sighting is reliable when the hand was detected in a box (not interpolated, not placed from a box) and its
wrist falls inside the picture. For every unseen stretch [s, e):
  pull-out   within --search frames after e, a reliable hand within --near_m of the object: grip G = inv(hand frame) @ object.
               sighting  the hand's last reliable sighting outside the container before it went in: going back from e,
                         past at least --min_in frames without one (the hand in the container)
               grasp     tg, --grasp_at of the way from the sighting to e (a choice, not a measurement), always unseen
               resting   the object under the container's centre at tg, on the table (or the container's floor if the
                         container is lifted), on its largest face, turned about vertical as at the grip; it moves with
                         the container's centre, and has no pose while the container is out of the picture (state 5)
               hand      sighting -> the pose that holds the resting object (fingers closing to the grip's) -> the pose
                         that holds the object where it is first seen, one smooth rigid path (stage5 label 3);
                         the object rides with it from tg (state 1)
               --keep_hand: the hand is not replaced: the input clip's (free_space.py --arm places it from the forearm)
                         is kept and bent toward the pose that holds the resting object, fully at tg and not at all at
                         the sighting or the grip; the object rests below where that hand is at tg, not under the
                         container's centre (the one rigid path ignored the forearm: on the bag clip it drew the hand
                         at the top of the bag and over the monitor while the forearm went into the bag's left side)
  put-back   the same reversed: grip at the last reliable holding frame before s, release at tg, sighting after.
  neither    left as stage 6.6 left it, state 4
An inferred object, like an inferred hand, must be where the image could hide it.

The container is given by its mask per frame (--container: masks (T, H, W) or (1, T, H, W)); its centre in 3D is
the median of the depth map's points under the mask (depth_metric3d_rs.npz), in the clip's world.
Writes --out_poses: stage 6.6's fields with T_cam_obj, T_world_obj replaced, plus state (N, T):
0 seen, 1 carried hidden, 2 resting hidden, 4 held at nearest pose, 5 in the container while the container is out of
the picture (or its mask is lost): no pose (NaN); --out_clip: the clip with the moved hands,
and stage5_labels.npz with label 3 on hand-frames moved here; hidden_grasp.json: the events.
"""
import argparse, json, os, sys
import cv2, numpy as np
from scipy.spatial.transform import Rotation, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def hand_frame(J):
    """(T, 4, 4) frames of a hand from its 21 joints: origin the wrist, x to the middle knuckle, z out of the palm."""
    T = np.tile(np.eye(4), (len(J), 1, 1)) * np.nan
    ok = np.isfinite(J).all((1, 2))
    x = J[ok, 9] - J[ok, 0]; x /= np.linalg.norm(x, axis=1, keepdims=True)
    z = np.cross(J[ok, 5] - J[ok, 0], J[ok, 17] - J[ok, 0]); z -= (z * x).sum(1, keepdims=True) * x; z /= np.linalg.norm(z, axis=1, keepdims=True)
    y = np.cross(z, x)
    F = np.zeros((ok.sum(), 4, 4)); F[:, :3, 0], F[:, :3, 1], F[:, :3, 2], F[:, :3, 3], F[:, 3, 3] = x, y, z, J[ok, 0], 1
    T[ok] = F
    return T


def runs(mask):
    """[(start, end_exclusive)] of True runs."""
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(e[::2], e[1::2]))


def lie_flat(Tw, pts, up, floor_h):
    """The pose nearest Tw with the object's thinnest axis along up (its largest face down), lowered onto the floor."""
    c = pts - pts.mean(0); w, V = np.linalg.eigh(c.T @ c); n = V[:, 0]           # object frame, thinnest direction
    nw = Tw[:3, :3] @ n
    if nw @ up < 0:
        nw = -nw
    ax = np.cross(nw, up); s = np.linalg.norm(ax); ang = np.arctan2(s, nw @ up)
    Rm = Rotation.from_rotvec(ax / s * ang).as_matrix() if s > 1e-9 else np.eye(3)
    out = Tw.copy(); out[:3, :3] = Rm @ Tw[:3, :3]
    P = pts @ out[:3, :3].T + out[:3, 3]
    out[:3, 3] += (floor_h - (P @ up).min()) * up
    return out


def blend(T0, T1, w):
    """Rigid transform w of the way from T0 to T1 (slerp and lerp)."""
    r = Slerp([0, 1], Rotation.from_matrix(np.stack([T0[:3, :3], T1[:3, :3]])))([w]).as_matrix()[0]
    out = np.eye(4); out[:3, :3] = r; out[:3, 3] = (1 - w) * T0[:3, 3] + w * T1[:3, 3]
    return out


def mask_centres(m, D, Kh, fr, Twc, T):
    """(T, 3) the median of the depth map's points under each frame's mask, in the world; NaN where none."""
    c = np.full((T, 3), np.nan)
    for i, t in enumerate(fr):
        t = int("".join(ch for ch in str(t) if ch.isdigit()))
        if t >= T or t >= len(m) or not m[t].any():
            continue
        mk = cv2.resize(m[t].astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
        z = D[i].astype(float)[mk]; v, u = np.nonzero(mk); ok = np.isfinite(z) & (z > 0.05)
        if ok.sum() >= 10:
            X = np.stack([(u[ok] - Kh[0, 2]) / Kh[0, 0] * z[ok], (v[ok] - Kh[1, 2]) / Kh[1, 1] * z[ok], z[ok]], 1)
            c[t] = Twc[t, :3, :3] @ np.median(X, 0) + Twc[t, :3, 3]
    return c


def container_track(path, run, Twc, T, K, up, dpl):
    """(T, 3) the container's centre in the world (NaN where unknown), (T, H, W) its masks, and (T,) the height of its
    lowest points (2nd percentile of its depth points above the table plane), or (None, None, None)."""
    if not path:
        return None, None, None
    m = np.load(path)["masks"]; m = m[int(np.argmax(m.reshape(len(m), -1).sum(1)))] if m.ndim == 4 else m   # several deformable tracks (classify_objects.py): the largest
    d = np.load(os.path.join(run, "depth_metric3d_rs.npz")); D, Kh, fr = d["depth"], d["K_half"], d["frames"]
    c = np.full((T, 3), np.nan); low = np.full(T, np.nan)
    for i, t in enumerate(fr):
        t = int("".join(ch for ch in str(t) if ch.isdigit()))          # frames are file names, 0000.jpg
        if t >= T or t >= len(m) or not m[t].any():
            continue
        mk = cv2.resize(m[t].astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
        z = D[i].astype(float)[mk]; v, u = np.nonzero(mk); ok = np.isfinite(z) & (z > 0.05)
        if ok.sum() < 30:
            continue
        X = np.stack([(u[ok] - Kh[0, 2]) / Kh[0, 0] * z[ok], (v[ok] - Kh[1, 2]) / Kh[1, 1] * z[ok], z[ok]], 1)
        Xw = X @ Twc[t, :3, :3].T + Twc[t, :3, 3]
        c[t] = np.median(Xw, 0); low[t] = np.percentile(Xw @ up + dpl, 2)
    ok = np.isfinite(c).all(1)
    if ok.sum() >= 2:                                                   # fill and smooth over 9 frames
        for k in range(3):
            c[:, k] = np.interp(np.arange(T), np.flatnonzero(ok), c[ok, k])
        c = np.stack([np.convolve(np.pad(c[:, k], 4, mode="edge"), np.ones(9) / 9, mode="valid") for k in range(3)], 1)
    return c, m, low


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_final"); ap.add_argument("--poses", default="obj_pose_s6.npz")
    ap.add_argument("--gravity", default="gravity_tracks.npz"); ap.add_argument("--container", default="")
    ap.add_argument("--grip_frames", type=int, default=0, help="with --keep_hand: the fingers close into the grip over this many frames before the grasp (open after a release), and ease into the seen hand's fingers over as many at the handover; 0: over the whole hidden approach")
    ap.add_argument("--rest_in_hand", action="store_true", help="with --keep_hand: the object rests where the kept hand holds it at the grasp, not on the floor below it; the hand is only given the grip's fingers, never moved (for forearm_hand.py's clip)")
    ap.add_argument("--grip_window", type=int, default=0, help="take the grip at the closest hold within this many seen frames of the first one within --near_m (0: the first)")
    ap.add_argument("--points", default="obj_points.npz", help="the object's points; must come from the same mesh as --poses (e.g. obj_points_view0.npz for run_meshes.py --n_views)")
    ap.add_argument("--out_poses", default="obj_pose_hg.npz"); ap.add_argument("--out_clip", default="clip_hg")
    ap.add_argument("--min_px", type=int, default=150); ap.add_argument("--near_m", type=float, default=0.06)
    ap.add_argument("--min_gap", type=int, default=6, help="unseen stretches shorter than this (frames) are left to 6.6's gap fill")
    ap.add_argument("--container_px", type=int, default=2000, help="the container counts as in the picture when its mask has this many pixels")
    ap.add_argument("--reach", type=int, default=150, help="frames from the grip to look for the hand's last reliable sighting outside the container")
    ap.add_argument("--grasp_at", type=float, default=0.6, help="the grasp's place in the hidden span, from the sighting outside (0) to the grip (1): a choice, not a measurement")
    ap.add_argument("--lifted_m", type=float, default=0.05, help="the container is off the table when its lowest depth points are this much higher than their clip median (the mask rarely reaches its bottom edge); else its floor is the table")
    ap.add_argument("--min_in", type=int, default=10, help="frames without a good sighting that count as the hand being in the container")
    ap.add_argument("--mask_centre", action="store_true", help="seen frames: put the object at its mask's depth centre. Off for poses from object_mask_fit.py, which already fit the drawn points to the mask")
    ap.add_argument("--min_seen", type=int, default=15, help="seen stretches shorter than this (frames) do not count as sightings")
    ap.add_argument("--search", type=int, default=40, help="frames into the seen stretch to look for the first one an observed hand holds it")
    ap.add_argument("--masks", default="obj_masks_meshed.npz", help="one mask track per object, in the poses' order: what counts as the object being seen")
    ap.add_argument("--at_container_px", type=float, default=0, help="with --container: an unseen stretch is a hidden grasp only if, at the seen frame on its edge, the object's mask "
                                                                      "is within this many pixels of the container's mask (it goes into or comes out of it). 0: every unseen stretch a hand ends")
    ap.add_argument("--keep_hand", action="store_true", help="keep the input clip's hand in the hidden span (free_space.py --arm: placed from the forearm) and bend it only toward the grasp, instead of one rigid path; the object rests below where that hand is at the grasp")
    a = ap.parse_args(); R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); Twc = c["cam_T_world_cam"]; T = len(Twc); K = c["cam_K"]; J = c["hand_joints"].copy()
    lab = np.load(os.path.join(R, a.clip, "stage5_labels.npz"))["label"].copy()
    observed = (c["hand_source"] >= clipdata.OBSERVED_FROM) & np.isfinite(J).all((2, 3))
    po = np.load(os.path.join(R, a.poses)); Tw = po["T_world_obj"].copy(); N = len(Tw)
    pts = np.load(os.path.join(R, a.points))["obj_points"] * po["mesh_scale"][:, None, None]
    M = np.load(os.path.join(R, a.masks), allow_pickle=True)["masks"]
    g = np.load(os.path.join(R, a.gravity)); up = np.asarray(g["up_world_fused"], float); up /= np.linalg.norm(up); dpl = float(g["plane_d_world"])
    height = lambda X: X @ up + dpl                                     # height above the table plane, metres
    cc, cm, cl = container_track(a.container, R, Twc, T, K, up, dpl)
    state = np.full(Tw.shape[:2], 4); events = []; skipped = []
    W_, H_ = meta["image_size"]
    placed = np.load(os.path.join(R, "clip_s6b", "hands_from_boxes.npz"))["placed"] if os.path.exists(os.path.join(R, "clip_s6b", "hands_from_boxes.npz")) else np.zeros((2, T), bool)
    Tcw = np.linalg.inv(Twc)
    wuv = np.einsum("ij,htj->hti", K, np.einsum("tij,htj->hti", Tcw[:, :3, :3], np.nan_to_num(J[:, :, 0])) + Tcw[None, :, :3, 3])
    wz = wuv[..., 2]; wuv = wuv[..., :2] / np.maximum(wuv[..., 2:], 1e-6)
    # a reliable sighting: detected in a box (not interpolated, not placed from a box), wrist inside the picture
    reliable = (c["hand_source"] >= clipdata.SOURCE_IMAGE_DET) & ~placed[:, :T] & np.isfinite(J).all((2, 3)) & (wz > 0.05) & \
               (wuv[..., 0] >= 0) & (wuv[..., 0] < W_) & (wuv[..., 1] >= 0) & (wuv[..., 1] < H_)

    def inside(h, t):
        if cm is None or t >= len(cm):
            return False
        mk = cv2.dilate(cm[t].astype(np.uint8), np.ones((31, 31), np.uint8)); u, v = int(wuv[h, t, 0] * mk.shape[1] / W_), int(wuv[h, t, 1] * mk.shape[0] / H_)
        return bool(0 <= u < mk.shape[1] and 0 <= v < mk.shape[0] and mk[v, u])

    def put_rest(o, t, rest, tg):
        if cm is not None and (t >= len(cm) or cm[t].sum() < a.container_px):   # the container is not in the picture (or lost): the object is in it, unseen
            Tw[o, t] = np.nan; state[o, t] = 5; return
        Tw[o, t] = rest.copy()
        if cc is not None and np.isfinite(cc[t]).all() and np.isfinite(cc[tg]).all():
            Tw[o, t, :3, 3] += cc[t] - cc[tg]
        state[o, t] = 2
    for o in range(N):
        seen = M[o, :T].reshape(min(T, len(M[o])), -1).sum(1) >= a.min_px
        seen = np.r_[seen, np.zeros(T - len(seen), bool)]
        for s0, e0 in runs(seen):                                       # a short seen blip (the mask leaking onto the container) is not a sighting
            if e0 - s0 < a.min_seen:
                seen[s0:e0] = False
        state[o, seen] = 0
        dd = np.load(os.path.join(R, "depth_metric3d_rs.npz")); mc = mask_centres(M[o], dd["depth"], dd["K_half"], dd["frames"], Twc, T)
        if a.mask_centre:                                               # seen: the object at its mask's depth centre (for poses not fitted to the mask)
            ok = seen & np.isfinite(mc).all(1); Tw[o, ok, :3, 3] = mc[ok]
        for s, e in runs(~seen):
            if e - s < a.min_gap:
                state[o, s:e] = 0
                continue
            for kind, edge in (("pull-out", range(e, min(T, e + a.search))), ("put-back", range(s - 1, max(-1, s - 1 - a.search), -1))):
                tb = None                                               # the first seen frame (from the edge) where an observed hand holds it: the grip
                for t in edge:
                    if not seen[t]:
                        break
                    Pb = pts[o] @ Tw[o, t, :3, :3].T + Tw[o, t, :3, 3]
                    dist = [np.linalg.norm(J[h, t][:, None] - Pb[None, ::4], axis=2).min() if reliable[h, t] else np.inf for h in (0, 1)]
                    hh = int(np.argmin(dist))
                    if tb is None and dist[hh] <= a.near_m:
                        tb, h, best = t, hh, dist[hh]; t_end = t + (a.grip_window if kind == "pull-out" else -a.grip_window)
                    elif tb is not None and dist[h] < best:            # --grip_window: the closest hold within k frames of the first, so the
                        tb, best = t, dist[h]                          # carried object sits in the fingers rather than at --near_m from them
                    if tb is not None and (t >= t_end if kind == "pull-out" else t <= t_end):
                        break
                if tb is None:
                    continue
                if a.at_container_px > 0 and cm is not None:                    # only where the object goes into or comes out of the container
                    te_ = e if kind == "pull-out" else s - 1; near_c = False
                    for t in ([te_ + k for k in range(0, 6)] if kind == "pull-out" else [te_ - k for k in range(0, 6)]):
                        if 0 <= t < min(T, len(cm), M.shape[1]) and M[o, t].any() and cm[t].any():
                            mo = cv2.resize(M[o, t].astype(np.uint8), (cm.shape[2], cm.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
                            dt = cv2.distanceTransform((~cm[t].astype(bool)).astype(np.uint8), cv2.DIST_L2, 3)
                            if mo.any() and dt[mo].min() <= a.at_container_px:
                                near_c = True; break
                    if not near_c:
                        skipped.append(dict(object=str(po["obj_ids"][o]), kind=kind, unseen=[int(s), int(e)], why="not at the container"))
                        continue
                dist = [np.inf, np.inf]; dist[h] = best
                F = hand_frame(J[h]); G = np.linalg.inv(F[tb]) @ Tw[o, tb]
                fwd = kind == "pull-out"
                run_seen = next((r for r in runs(seen) if r[0] <= tb < r[1]), (tb, tb + 1))
                if a.mask_centre:                                              # raw poses only: seen frames turned as the hand holding it, else as at the grip.
                    for t in range(*run_seen):                                 # Fitted poses (object_mask_fit.py) keep their own turn: overriding it dropped the
                        Tw[o, t, :3, :3] = (F[t] @ G)[:3, :3] if reliable[h, t] and np.isfinite(F[t]).all() else Tw[o, tb, :3, :3]   # outline overlap from 0.57 to 0.34
                ea = e if fwd else s - 1                                       # the seen frame at the hidden stretch's edge, and the hand holding it there
                Fa = Tw[o, ea] @ np.linalg.inv(G) if np.isfinite(Tw[o, ea]).all() else F[tb]
                # the other end of the hidden span: the nearest reliable sighting of the hand outside the container
                # (before the grip for a pull-out, after it for a put-back), at most --reach frames away
                # the grasp (release) can only happen while the object is unseen: search from the unseen stretch's edge
                way = range(e - 1, max(-1, e - 1 - a.reach), -1) if fwd else range(s, min(T, s + a.reach))
                way = list(way); te = None
                good = np.array([reliable[h, t] and not inside(h, t) and np.isfinite(F[t]).all() for t in way], bool)
                for r0, r1 in runs(~good):                                     # the nearest stretch of at least --min_in frames without a good sighting
                    if r1 - r0 >= a.min_in:                                    # is the hand in the container; the good frame beyond it is the sighting
                        te = way[r1] if r1 < len(way) else None
                        break
                if te is None:
                    te = way[-1] if len(way) else tb
                    if not np.isfinite(F[te]).all():
                        continue
                lo, hi = (te, ea) if fwd else (ea, te)
                tg = int(min(round(te + a.grasp_at * (e - te)), e - 1)) if fwd else int(max(round(s + (1 - a.grasp_at) * (te - s)), s))
                # where the object rests: under the container's centre at tg, on its floor (the container's lowest
                # depth point, or the table), lying on its largest face, turned about vertical as it is at the grip
                R0 = lie_flat(Tw[o, tb], pts[o], up, 0.0)
                rest = R0.copy()
                if a.keep_hand and np.isfinite(F[tg]).all():                   # below where the kept hand is at the grasp
                    p_ = (F[tg] @ G)[:3, 3]; rest[:3, 3] += (p_ - rest[:3, 3]) - ((p_ - rest[:3, 3]) @ up) * up
                elif cc is not None and np.isfinite(cc[tg]).all():
                    rest[:3, 3] += (cc[tg] - rest[:3, 3]) - ((cc[tg] - rest[:3, 3]) @ up) * up          # horizontal move under the centre
                lifted = cl is not None and np.isfinite(cl[tg]) and cl[tg] - np.nanmedian(cl) > a.lifted_m
                floor_h = float(cl[tg] - np.nanmedian(cl)) if lifted else 0.0  # on the table unless the container is higher than it usually sits
                P = pts[o] @ rest[:3, :3].T + rest[:3, 3]; rest[:3, 3] += (floor_h - height(P).min()) * up
                if a.rest_in_hand and a.keep_hand and np.isfinite(F[tg]).all():   # the hand is where the forearm put it: the object is where
                    rest = F[tg] @ G                                           # that hand holds it at the grasp, so the hand is not moved
                Ft = rest @ np.linalg.inv(G)                                   # the hand that holds it there
                Lb = (J[h, tb] - F[tb, :3, 3]) @ F[tb, :3, :3]                 # fingers as at the grip (hand frame)
                Le = (J[h, te] - F[te, :3, 3]) @ F[te, :3, :3]                 # fingers as at the sighting outside
                ease = lambda x: x * x * (3 - 2 * x)
                moved = 0
                if a.keep_hand and all(np.isfinite(F[t]).all() for t in range(lo, hi + 1) if 0 <= t < T):
                    D = Ft @ np.linalg.inv(F[tg])                              # the kept hand at the grasp -> the hand that holds the resting object
                    for t in range(lo + 1, hi):
                        if fwd:
                            w = ease((t - te) / max(1, tg - te)) if t <= tg else 1 - ease((t - tg) / max(1, ea - tg)); carried = t >= tg
                        else:
                            w = ease((t - ea) / max(1, tg - ea)) if t <= tg else 1 - ease((t - tg) / max(1, te - tg)); carried = t <= tg
                        Fh = blend(F[t], D @ F[t], w); L0 = (J[h, t] - F[t, :3, 3]) @ F[t, :3, :3]
                        wf = w
                        if a.grip_frames > 0:                                  # the fingers close only in the last frames before the grasp
                            k_ = (t - (tg - a.grip_frames)) / a.grip_frames if fwd else ((tg + a.grip_frames) - t) / a.grip_frames
                            wf = ease(min(1.0, max(0.0, k_)))
                        L = Lb if carried else (1 - wf) * L0 + wf * Lb             # holding: the grip's fingers
                        if carried and a.grip_frames > 0:                      # and ease into the seen hand's fingers at the handover
                            k2 = (ea - t) if fwd else (t - ea)
                            if 0 <= k2 < a.grip_frames and np.isfinite(J[h, ea]).all():
                                La = (J[h, ea] - F[ea, :3, 3]) @ F[ea, :3, :3]; u = ease(1 - k2 / a.grip_frames); L = (1 - u) * Lb + u * La
                        J[h, t] = L @ Fh[:3, :3].T + Fh[:3, 3]; lab[h, t] = 3; moved += 1
                        if carried:
                            Tw[o, t] = Fh @ G; state[o, t] = 1
                        else:
                            put_rest(o, t, rest, tg)
                    Tw[o, tg] = Ft @ G
                for t in (range(lo + 1, hi) if not a.keep_hand or not moved else []):   # the hidden hand: sighting -> grasp pose -> grip, one smooth rigid path
                    if fwd:
                        w = ease((t - te) / max(1, tg - te)) if t <= tg else ease((t - tg) / max(1, ea - tg))
                        Fh = blend(F[te], Ft, w) if t <= tg else blend(Ft, Fa, w)
                        L = (1 - w) * Le + w * Lb if t <= tg else Lb
                    else:
                        w = ease((t - ea) / max(1, tg - ea)) if t <= tg else ease((t - tg) / max(1, te - tg))
                        Fh = blend(Fa, Ft, w) if t <= tg else blend(Ft, F[te], w)
                        L = Lb if t <= tg else (1 - w) * Lb + w * Le
                    J[h, t] = L @ Fh[:3, :3].T + Fh[:3, 3]; lab[h, t] = 3; moved += 1
                    Fh_t = Fh
                    if (fwd and t >= tg) or (not fwd and t <= tg):
                        Tw[o, t] = Fh_t @ G; state[o, t] = 1                  # carried
                    else:
                        put_rest(o, t, rest, tg)
                if fwd:                                                        # before the hand came in: resting (or with the unseen container)
                    for t in range(s, lo + 1):
                        put_rest(o, t, rest, tg)
                else:
                    for t in range(hi, e):
                        put_rest(o, t, rest, tg)
                if not a.keep_hand or not moved:
                    Tw[o, tg] = Ft @ G
                events.append(dict(object=str(po["obj_ids"][o]), kind=kind, hand=["left", "right"][h], unseen=[int(s), int(e)], grip_frame=int(tb), sighting_outside=int(te),
                                   grasp_frame=tg, grip_dist_m=round(float(dist[h]), 3), hand_frames_set=moved, rest_height_m=round(float(height(rest[:3, 3])), 3),
                                   floor_m=round(floor_h, 3)))
                break
    Pc = np.einsum("tij,otjk->otik", Tcw, Tw)
    out = dict(np.load(os.path.join(R, a.poses))); out.update(T_cam_obj=Pc, T_world_obj=Tw, state=state)
    np.savez_compressed(os.path.join(R, a.out_poses), **out)
    oc = dict(c); oc["hand_joints"] = J
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k != "hand_joints" and k in oc:
            oc.pop(k)
    meta = dict(meta); meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in oc}
    meta["fields"]["hand_joints"] = dict(meta["fields"].get("hand_joints", {}), hidden_grasp="hidden_grasp.py: the hand inside the container set on one path, sighting -> grasp -> grip (stage5 label 3)")
    clipdata.save(os.path.join(R, a.out_clip), meta, oc)
    np.savez_compressed(os.path.join(R, a.out_clip, "stage5_labels.npz"), label=lab, object=np.load(os.path.join(R, a.clip, "stage5_labels.npz"))["object"])
    json.dump(events, open(os.path.join(R, "hidden_grasp.json"), "w"), indent=1)
    for ev in events:
        print(ev)
    if skipped:
        print("unseen stretches left alone (not at the container): %s" % skipped)
    print("object-frames: seen %d, carried hidden %d, resting hidden %d, held at nearest %d, with the container out of view %d" % tuple((state == k).sum() for k in (0, 1, 2, 4, 5)))


if __name__ == "__main__":
    main()
