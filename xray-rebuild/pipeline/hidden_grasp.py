"""Hidden grasps: an object that comes out of (or goes into) a container in the hand. PROPOSED.

    python pipeline/hidden_grasp.py <run folder> --clip clip_final --poses obj_pose_s6.npz \
        [--container container_mask.npz] [--out_poses obj_pose_hg.npz] [--out_clip clip_hg]

The user's goal for these stretches (7 Dec 2026): the hand goes in, grasps, and comes out holding the object
in the right grip. The path inside the container is not measured; it is made consistent, and tagged.

Per rigid object (obj_pose_s6.npz, masks in obj_masks_meshed.npz), "seen" = its SAM 2 mask has at least
--min_px pixels on that frame. For every stretch where it is not seen:
  pull-out   the stretch ends with the object seen, and within the first --search seen frames an observed hand is
             within --near_m of it (seen stretches shorter than --min_seen frames are mask blips, not sightings):
               exit      that frame b; grip G = inv(hand frame at b) @ object pose at b (frames from the stretch's end
                         to b are carried too)
               grasp     tg in the stretch: the hand's lowest frame (height above the table) while its wrist projects
                         inside the container's mask (dilated); with no container, the lowest frame of the last 3 s
               carried   tg..b-1: object = hand frame @ G (state 1)
               resting   before tg: the object at the grasp, turned the least to lie on its largest face (smallest
                         spread axis of its points) and lowered to the container's floor (the table plane where the
                         container sits on it); it moves with the container's centre while the container moves (state 2).
                         On frames where the container is not in the picture, neither is the object (state 5, no pose):
                         an inferred object, like an inferred hand, must be where the image could hide it
               hand      on unobserved frames the hand is turned and moved towards the pose that holds the object at
                         rest at tg (ramp up from the hand's last observed frame, back down to none at b), so the object
                         it carries leaves from where it lay
  put-back   the stretch starts with the object seen within --near_m of a hand: the same, reversed in time
             (release at the lowest frame inside the container; carried a..tr; resting, with the container, after)
  neither    left as stage 6.6 left it (the object holds its nearest pose), state 4

The container is given by its mask per frame (--container: masks (T, H, W) or (1, T, H, W)); its centre in 3D is
the median of the depth map's points under the mask (depth_metric3d_rs.npz), in the clip's world.
Writes --out_poses: stage 6.6's fields with T_cam_obj, T_world_obj replaced, plus state (N, T):
0 seen, 1 carried hidden, 2 resting hidden, 4 held at nearest pose, 5 in the container while the container is out of
the picture (or its mask is lost): no pose (NaN), the object is not in the scene there; --out_clip: the clip with the moved hands,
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


def container_track(path, run, Twc, T, K):
    """(T, 3) the container's centre in the world (NaN where unknown) and (T, H, W) its masks, or (None, None)."""
    if not path:
        return None, None
    m = np.load(path)["masks"]; m = m[0] if m.ndim == 4 else m
    d = np.load(os.path.join(run, "depth_metric3d_rs.npz")); D, Kh, fr = d["depth"], d["K_half"], d["frames"]
    c = np.full((T, 3), np.nan)
    for i, t in enumerate(fr):
        t = int("".join(ch for ch in str(t) if ch.isdigit()))          # frames are file names, 0000.jpg
        if t >= T or t >= len(m) or not m[t].any():
            continue
        mk = cv2.resize(m[t].astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
        z = D[i].astype(float)[mk]; v, u = np.nonzero(mk); ok = np.isfinite(z) & (z > 0.05)
        if ok.sum() < 30:
            continue
        X = np.stack([(u[ok] - Kh[0, 2]) / Kh[0, 0] * z[ok], (v[ok] - Kh[1, 2]) / Kh[1, 1] * z[ok], z[ok]], 1)
        c[t] = Twc[t, :3, :3] @ np.median(X, 0) + Twc[t, :3, 3]
    ok = np.isfinite(c).all(1)
    if ok.sum() >= 2:                                                   # fill and smooth over 9 frames
        for k in range(3):
            c[:, k] = np.interp(np.arange(T), np.flatnonzero(ok), c[ok, k])
        c = np.stack([np.convolve(np.pad(c[:, k], 4, mode="edge"), np.ones(9) / 9, mode="valid") for k in range(3)], 1)
    return c, m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_final"); ap.add_argument("--poses", default="obj_pose_s6.npz")
    ap.add_argument("--gravity", default="gravity_tracks.npz"); ap.add_argument("--container", default="")
    ap.add_argument("--out_poses", default="obj_pose_hg.npz"); ap.add_argument("--out_clip", default="clip_hg")
    ap.add_argument("--min_px", type=int, default=150); ap.add_argument("--near_m", type=float, default=0.06)
    ap.add_argument("--min_gap", type=int, default=6, help="unseen stretches shorter than this (frames) are left to 6.6's gap fill")
    ap.add_argument("--container_px", type=int, default=2000, help="the container counts as in the picture when its mask has this many pixels")
    ap.add_argument("--min_seen", type=int, default=15, help="seen stretches shorter than this (frames) do not count as sightings")
    ap.add_argument("--search", type=int, default=40, help="frames into the seen stretch to look for the first one an observed hand holds it")
    a = ap.parse_args(); R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); Twc = c["cam_T_world_cam"]; T = len(Twc); K = c["cam_K"]; J = c["hand_joints"].copy()
    lab = np.load(os.path.join(R, a.clip, "stage5_labels.npz"))["label"].copy()
    observed = (c["hand_source"] >= clipdata.OBSERVED_FROM) & np.isfinite(J).all((2, 3))
    po = np.load(os.path.join(R, a.poses)); Tw = po["T_world_obj"].copy(); N = len(Tw)
    pts = np.load(os.path.join(R, "obj_points.npz"))["obj_points"] * po["mesh_scale"][:, None, None]
    M = np.load(os.path.join(R, "obj_masks_meshed.npz"))["masks"]
    g = np.load(os.path.join(R, a.gravity)); up = np.asarray(g["up_world_fused"], float); up /= np.linalg.norm(up); dpl = float(g["plane_d_world"])
    height = lambda X: X @ up + dpl                                     # height above the table plane, metres
    cc, cm = container_track(a.container, R, Twc, T, K)
    state = np.where(np.isfinite(Tw).all((2, 3)), 4, 4); events = []
    W_, H_ = meta["image_size"]
    for o in range(N):
        seen = M[o, :T].reshape(min(T, len(M[o])), -1).sum(1) >= a.min_px
        seen = np.r_[seen, np.zeros(T - len(seen), bool)]
        for s0, e0 in runs(seen):                                       # a short seen blip (the mask leaking onto the container) is not a sighting
            if e0 - s0 < a.min_seen:
                seen[s0:e0] = False
        state[o, seen] = 0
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
                    dist = [np.linalg.norm(J[h, t][:, None] - Pb[None, ::4], axis=2).min() if observed[h, t] else np.inf for h in (0, 1)]
                    h = int(np.argmin(dist))
                    if dist[h] <= a.near_m:
                        tb = t; break
                if tb is None:
                    continue
                F = hand_frame(J[h]); G = np.linalg.inv(F[tb]) @ Tw[o, tb]
                span = np.arange(s, e)
                inside = np.zeros(len(span), bool)
                if cm is not None:
                    wr = np.einsum("tij,tj->ti", np.linalg.inv(Twc[span])[:, :3, :3], J[h, span, 0]) + np.linalg.inv(Twc[span])[:, :3, 3]
                    uv = wr @ K.T; uv = uv[:, :2] / np.maximum(uv[:, 2:], 1e-6)
                    for i, t in enumerate(span):
                        if t < len(cm):
                            mk = cv2.dilate(cm[t].astype(np.uint8), np.ones((31, 31), np.uint8))
                            u, v = int(round(uv[i, 0] * mk.shape[1] / W_)), int(round(uv[i, 1] * mk.shape[0] / H_))
                            inside[i] = 0 <= u < mk.shape[1] and 0 <= v < mk.shape[0] and mk[v, u] > 0
                cand = span[inside] if inside.any() else (span[span >= e - 90] if kind == "pull-out" else span[span < s + 90])
                cand = cand[np.isfinite(J[h, cand]).all((1, 2))]
                if not len(cand):
                    continue
                tg = int(cand[np.argmin(height(J[h, cand].mean(1)))])
                floor = 0.0
                rest = lie_flat(F[tg] @ G, pts[o], up, floor - dpl)            # lie_flat works in up·x; height = up·x + d
                # the hand that holds the object at rest at tg, and the ramps on unobserved frames
                Ft = rest @ np.linalg.inv(G); D = Ft @ np.linalg.inv(F[tg])
                if kind == "pull-out":
                    prev = np.flatnonzero(observed[h, :tg]); t0 = int(prev[-1]) if len(prev) else max(0, tg - 30)
                    ramp = [(t, (t - t0) / max(1, tg - t0)) for t in range(t0 + 1, tg + 1)] + [(t, 1 - (t - tg) / max(1, tb - tg)) for t in range(tg + 1, tb)]
                else:
                    nxt = np.flatnonzero(observed[h, tg + 1:]); t1 = tg + 1 + int(nxt[0]) if len(nxt) else min(T - 1, tg + 30)
                    ramp = [(t, (t - tb) / max(1, tg - tb)) for t in range(tb + 1, tg + 1)] + [(t, 1 - (t - tg) / max(1, t1 - tg)) for t in range(tg + 1, t1)]
                moved = 0
                for t, w in ramp:
                    if observed[h, t] or not np.isfinite(J[h, t]).all():
                        continue
                    Dt = blend(np.eye(4), D, float(np.clip(w, 0, 1)))
                    J[h, t] = J[h, t] @ Dt[:3, :3].T + Dt[:3, 3]; lab[h, t] = 3; moved += 1
                F = hand_frame(J[h])
                carried = range(tg, tb) if kind == "pull-out" else range(tb + 1, tg + 1)
                for t in carried:
                    if np.isfinite(F[t]).all():
                        Tw[o, t] = F[t] @ G; state[o, t] = 1
                resting = range(s, tg) if kind == "pull-out" else range(tg + 1, e)
                for t in resting:
                    if cm is not None and (t >= len(cm) or cm[t].sum() < a.container_px):   # the container is not in the picture (or lost): the object is in it, unseen
                        Tw[o, t] = np.nan; state[o, t] = 5
                        continue
                    Tw[o, t] = rest.copy()
                    if cc is not None and np.isfinite(cc[t]).all() and np.isfinite(cc[tg]).all():
                        Tw[o, t, :3, 3] += cc[t] - cc[tg]
                    state[o, t] = 2
                events.append(dict(object=str(po["obj_ids"][o]), kind=kind, hand=["left", "right"][h], unseen=[int(s), int(e)], edge_frame=int(tb), grasp_frame=tg,
                                   wrist_inside_container_frames=int(inside.sum()), grip_dist_m=round(float(dist[h]), 3), hand_frames_moved=moved,
                                   rest_height_m=round(float(height(rest[:3, 3])), 3), hand_shift_at_grasp_m=round(float(np.linalg.norm(D[:3, 3] + (D[:3, :3] - np.eye(3)) @ F[tg, :3, 3])), 3) if np.isfinite(F[tg]).all() else None))
                break
    Tcw = np.linalg.inv(Twc); Pc = np.einsum("tij,otjk->otik", Tcw, Tw)
    out = dict(np.load(os.path.join(R, a.poses))); out.update(T_cam_obj=Pc, T_world_obj=Tw, state=state)
    np.savez_compressed(os.path.join(R, a.out_poses), **out)
    oc = dict(c); oc["hand_joints"] = J
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k != "hand_joints" and k in oc:
            oc.pop(k)
    meta = dict(meta); meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in oc}
    meta["fields"]["hand_joints"] = dict(meta["fields"].get("hand_joints", {}), hidden_grasp="hidden_grasp.py: unobserved hands moved towards the grasp (stage5 label 3)")
    clipdata.save(os.path.join(R, a.out_clip), meta, oc)
    np.savez_compressed(os.path.join(R, a.out_clip, "stage5_labels.npz"), label=lab, object=np.load(os.path.join(R, a.clip, "stage5_labels.npz"))["object"])
    json.dump(events, open(os.path.join(R, "hidden_grasp.json"), "w"), indent=1)
    for ev in events:
        print(ev)
    print("object-frames: seen %d, carried hidden %d, resting hidden %d, held at nearest %d" % tuple((state == k).sum() for k in (0, 1, 2, 4)))


if __name__ == "__main__":
    main()
