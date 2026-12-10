"""Stage 6.6 and 6.5: objects in the solve, and hands kept on, not in, the object. PROPOSED, version 0. Runs on a Mac.

    python pipeline/stage6_objects.py --clip <clip> --poses <object pose npz> --meshes objects.json|obj_gt.npz \
        --out_poses obj_pose_s6.npz --out_clip <clip out> [--gt <sequence folder>]

6.6, object paths (per object, in the clip's world):
  * (only with --parallax_scale, a dead end so far) the mesh's size from the camera's own motion: one factor per object
    on the pose translations and the mesh. Printed either way;
  * a pose is dropped when its centre is more than 8 cm from the running median of the 15 poses around it;
  * gaps are filled (position linearly, rotation by slerp), and before the first and after the last
    pose the object keeps that pose;
  * each rotation is first replaced by the one among the 9 estimates around it that agrees best with the others
    (rotations of a can or a box jump between frames that look alike; averaging them gave a pose that shook);
  * position and rotation are then smoothed with a 9-frame window;
  * an object whose centre moves less than --rest_m over 20 frames is at rest and is held at one pose for that
    stretch, hand near or not;
  * while no hand is within 15 cm of the object, it is held at the median pose of that stretch (an
    object nobody is touching does not move).
6.5, contact and penetration (per hand per frame, after 6.6):
  the object's surface is points with outward normals sampled from its mesh, so a hand joint's signed
  distance is (joint - nearest point) . normal. If any joint is inside by more than 2 mm the hand is
  moved rigidly along the mean outward normal of the inside joints until the deepest is on the surface;
  else if a fingertip is within 15 mm but not touching, and the hand is labelled as holding (stage 5
  label 1) the hand is moved so the nearest fingertip touches. The shifts are smoothed over 5 frames.
  Hands are moved, not objects: version 0 trusts the object more than the hand's depth.
Writes --out_poses (T_cam_obj smoothed, T_world_obj, held (N, T)), and the clip with moved hands.
--gt prints object centre error and jitter before and after, and mean penetration on true-contact frames.
"""
import argparse, json, os, sys
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

TIPS = [4, 8, 12, 16, 20]


def surface(meshes, seq):
    """Points and outward normals per object, object frame, metres."""
    if meshes.endswith(".json"):
        import trimesh
        objs = json.load(open(meshes)); objs = objs["objects"] if isinstance(objs, dict) else objs
        files = [(o["mesh"] if os.path.isabs(o["mesh"]) else os.path.join(seq, o["mesh"]), 0.001 if o.get("mesh_units") == "mm" else 1.0) for o in objs]
    else:
        root = os.environ.get("XRAY_MESH_ROOT", ""); ids = [str(x) for x in np.load(meshes, allow_pickle=True)["obj_ids"]]
        files = []
        for i in ids:
            f = [os.path.join(root, i, x) for x in sorted(os.listdir(os.path.join(root, i))) if x.lower().endswith((".obj", ".ply"))] if root and os.path.isdir(os.path.join(root, i)) else []
            files.append((f[0] if f else None, 1.0))
    out = []
    for k, (f, s) in enumerate(files):
        if f is None:                                   # no mesh on this machine: points only, normals from the centre outwards (crude)
            p = np.load(meshes, allow_pickle=True)["obj_points"][k].astype(float); n = p - p.mean(0); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        else:
            import trimesh
            m = trimesh.load(f, force="mesh", process=False); p, fi = trimesh.sample.sample_surface(m, 6000, seed=0); p = np.asarray(p) * s; n = np.asarray(m.face_normals)[fi]
        out.append((p, n, cKDTree(p)))
    return out


def parallax_scale(Twc, Tc):
    """Mesh scale from the camera's own motion. A colour-only pose puts the object on the right viewing ray but
    at a distance set by the mesh's size: a mesh k times too big sits k times too far. For an object at rest
    the true world position p is fixed, so over the frames  cam_t + s * (R_t x_t) = p  with one s (= 1/k) and
    one p; solved by robust least squares (frames where the object is moving fall out as outliers).
    Returns s (multiply the pose translations and the mesh by it), the share of inlier frames, and the
    spread of world positions before and after (m)."""
    ok = np.isfinite(Tc).all((1, 2)); o = Twc[ok, :3, 3]; d = np.einsum("tij,tj->ti", Twc[ok, :3, :3], Tc[ok, :3, 3])
    if ok.sum() < 30 or np.linalg.norm(o - o.mean(0), axis=1).max() < 0.10:      # too few poses, or the camera barely moved
        return 1.0, 0.0, np.nan, np.nan
    A = np.zeros((len(o) * 3, 4)); A[:, 0] = d.reshape(-1); A[:, 1:] = -np.tile(np.eye(3), (len(o), 1)); b = -o.reshape(-1); w = np.ones(len(o))
    for _ in range(15):
        W = np.repeat(w, 3); x = np.linalg.lstsq(A * W[:, None], b * W, rcond=None)[0]
        r = np.linalg.norm((A @ x - b).reshape(-1, 3), axis=1); w = 1.0 / np.maximum(r, 0.01)
    inl = r < 0.03
    before = np.linalg.norm((o + d) - np.median(o + d, 0), axis=1)
    return float(x[0]), float(inl.mean()), float(np.median(before)), float(np.median(r))


def smooth_object(Tw, win=9, medoid=True, half=4):
    T = len(Tw); ok = np.isfinite(Tw).all((1, 2)); c = Tw[:, :3, 3]
    if ok.sum() < 3:
        return Tw, ok
    idx = np.where(ok)[0]
    med = np.array([np.median(c[idx[max(0, i - 7):i + 8]], 0) for i in range(len(idx))])
    good = idx[np.linalg.norm(c[idx] - med, axis=1) < 0.08]
    if len(good) < 3:
        good = idx
    t = np.arange(T); tc = np.clip(t, good[0], good[-1]); out = np.tile(np.eye(4), (T, 1, 1))
    for k in range(3):
        out[:, k, 3] = np.interp(tc, good, c[good, k])
    Rg = Rotation.from_matrix(Tw[good, :3, :3])
    if medoid:
        # Per estimate, the one in the 9 around it that agrees best with the rest. A mean cannot do this job: for a
        # can or a box the estimator's rotation jumps by large angles between frames that look alike, and the mean
        # of rotations far apart is a rotation nobody estimated, different on every frame.
        q = Rg.as_quat(); pick = []
        for i in range(len(good)):
            w = q[max(0, i - half):i + half + 1]; d = 1 - np.abs(w @ w.T); pick.append(max(0, i - half) + int(d.sum(1).argmin()))
        Rg = Rg[np.array(pick)]
    R = Slerp(good, Rg)(tc)
    h = win // 2; q = R.as_quat(); q[np.einsum("ij,j->i", q, q[0]) < 0] *= -1
    for i in range(1, T):
        if q[i] @ q[i - 1] < 0:
            q[i] *= -1
    qs = np.array([q[max(0, i - h):i + h + 1].mean(0) for i in range(T)]); qs /= np.linalg.norm(qs, axis=1, keepdims=True)
    out[:, :3, :3] = Rotation.from_quat(qs).as_matrix()
    out[:, :3, 3] = np.array([out[max(0, i - h):i + h + 1, :3, 3].mean(0) for i in range(T)])
    return out, ok


def run(a):
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = len(Twc)
    po = np.load(a.poses); P = np.full((po["T_cam_obj"].shape[0], T, 4, 4), np.nan); n = min(T, po["T_cam_obj"].shape[1]); P[:, :n] = po["T_cam_obj"][:, :n]
    N = len(P); S = surface(a.meshes, os.path.dirname(os.path.abspath(a.poses))); scale = np.ones(N)
    for o in range(N):                                   # mesh size from parallax (see parallax_scale); applied when most frames agree
        k, share, before, after = parallax_scale(Twc, P[o])
        use = a.parallax_scale and share >= 0.4 and 0.5 <= k <= 2.0
        print("object %d: parallax scale %.2f, %d%% of frames within 3 cm of one resting position (spread %.0f -> %.0f mm)%s" % (o, k, 100 * share, 1000 * before, 1000 * after, "" if use else "  NOT applied"))
        if use:
            scale[o] = k; P[o, :, :3, 3] *= k; S[o] = (S[o][0] * k, S[o][1], cKDTree(S[o][0] * k))
    Tw_raw = np.einsum("tij,otjk->otik", Twc, P)
    J = c["hand_joints"].copy(); lab = np.zeros((2, T), int)
    if os.path.exists(os.path.join(a.clip, "stage5_labels.npz")):
        lab = np.load(os.path.join(a.clip, "stage5_labels.npz"))["label"]
    Tw = np.full_like(Tw_raw, np.nan); held = np.zeros((N, T), bool)
    for o in range(N):
        Tw[o], ok = smooth_object(Tw_raw[o], win=a.light, medoid=False) if a.light else smooth_object(Tw_raw[o], medoid=not a.no_rest)
        if not np.isfinite(Tw[o]).all() or a.light:
            continue
        still = np.zeros(T, bool)
        if not a.no_rest:                                              # at rest: the centre goes nowhere over 2/3 s, whether or not a hand is near
            cm = np.array([np.median(Tw[o][max(0, t - 7):t + 8, :3, 3], 0) for t in range(T)]); k = 10
            still = np.linalg.norm(cm[np.clip(np.arange(T) + k, 0, T - 1)] - cm[np.clip(np.arange(T) - k, 0, T - 1)], axis=1) < a.rest_m
        d = np.full(T, np.inf)                                         # nearest hand joint to the object's centre
        for h in (0, 1):
            dh = np.linalg.norm(J[h] - Tw[o][:, None, :3, 3], axis=2).min(1); d = np.fmin(d, np.where(np.isfinite(dh), dh, np.inf))
        held[o] = d < 0.15 + np.linalg.norm(S[o][0], axis=1).max()
        held[o] &= ~still
        t = 0
        while t < T:                                                   # stretches nobody touches: one pose
            if held[o, t]:
                t += 1; continue
            e = t
            while e < T and not held[o, e]:
                e += 1
            if e - t >= 5:
                seg = Tw[o, t:e]; q = Rotation.from_matrix(seg[:, :3, :3]).as_quat(); Tm = seg[int((1 - np.abs(q @ q.T)).sum(1).argmin())].copy()   # the rotation most of the stretch agrees with
                Tm[:3, 3] = np.median(seg[:, :3, 3], 0); Tw[o, t:e] = Tm
            t = e
        if not a.no_rest:                                              # no step where a resting pose meets a moving stretch: blend over 5 frames
            Tb = Tw[o].copy(); qq = Rotation.from_matrix(Tb[:, :3, :3]).as_quat()
            for i in range(1, T):
                if qq[i] @ qq[i - 1] < 0:
                    qq[i] *= -1
            for t in np.where(held[o][1:] != held[o][:-1])[0] + 1:
                for i in range(max(2, t - 4), min(T - 2, t + 5)):
                    Tb[i, :3, 3] = Tw[o][i - 2:i + 3, :3, 3].mean(0); qm = qq[i - 2:i + 3].mean(0); Tb[i, :3, :3] = Rotation.from_quat(qm / np.linalg.norm(qm)).as_matrix()
            Tw[o] = Tb
    Pc = np.einsum("tij,otjk->otik", Tcw, Tw)
    # 6.5
    shift = np.zeros((2, T, 3)); pen_before, pen_after = [], []
    for h in (0, 1):
        for t in range(T):
            if not np.isfinite(J[h, t]).all():
                continue
            best = None
            for o in range(N):
                if not np.isfinite(Tw[o, t]).all():
                    continue
                q = (J[h, t] - Tw[o, t, :3, 3]) @ Tw[o, t, :3, :3]         # joints in the object frame
                dist, k = S[o][2].query(q); sd = ((q - S[o][0][k]) * S[o][1][k]).sum(1)
                if best is None or sd.min() < best[0].min():
                    best = (sd, S[o][1][k] @ Tw[o, t, :3, :3].T, dist)
            if best is None:
                continue
            sd, nw, dist = best; inside = sd < -0.002
            pen_before.append(max(0.0, -sd.min()))
            if inside.any():
                shift[h, t] = nw[inside].mean(0) / (np.linalg.norm(nw[inside].mean(0)) + 1e-9) * (-sd.min())
            elif lab[h, t] == 1 and 0.0 < dist[TIPS].min() < 0.015:
                k = TIPS[int(dist[TIPS].argmin())]; shift[h, t] = -nw[k] * sd[k]
    sm = np.array([[shift[h, max(0, t - 2):t + 3].mean(0) for t in range(T)] for h in (0, 1)])
    if not a.push:              # measured only: on the first full pass the push made hands worse (82 to 118 mm) because the object poses were wrong
        would = sm.copy(); sm = np.zeros_like(sm)
    out = dict(c); out["hand_joints"] = J + sm[:, :, None]
    for k in ("hand_transl",):
        if k in out:
            out[k] = out[k] + sm
    meta = dict(meta); meta.setdefault("fields", {}).setdefault("hand_joints", {}); meta["fields"]["hand_joints"] = dict(meta["fields"]["hand_joints"], contact="stage6_objects v0: pushed out of objects")
    clipdata.save(a.out_clip, meta, out)
    if os.path.exists(os.path.join(a.clip, "stage5_labels.npz")):
        np.savez_compressed(os.path.join(a.out_clip, "stage5_labels.npz"), **np.load(os.path.join(a.clip, "stage5_labels.npz")))
    np.savez_compressed(a.out_poses, T_cam_obj=Pc, T_world_obj=Tw, held=held, obj_ids=po["obj_ids"], registered=np.isfinite(P).all((2, 3)), mesh_scale=scale,
                        vis_px=po["vis_px"] if "vis_px" in po.files else np.zeros((N, T)))
    if not a.push:
        sm = would
    print("objects: %d, poses before %d, after %d; hand-frames the contact push %s: %d, mean move %.1f mm" % (N, np.isfinite(P).all((2, 3)).sum(), np.isfinite(Pc).all((2, 3)).sum(), "moved" if a.push else "would move (not applied)",
          (np.linalg.norm(sm, axis=2) > 1e-4).sum(), 1000 * np.linalg.norm(sm, axis=2)[np.linalg.norm(sm, axis=2) > 1e-4].mean() if (np.linalg.norm(sm, axis=2) > 1e-4).any() else 0))
    if a.gt:
        gt = np.load(a.gt + "/gt.npz"); og = np.load(a.gt + "/obj_gt.npz", allow_pickle=True); G = gt["cam_T_cam_world"]; n = min(T, len(G))
        Tt = np.einsum("tij,otjk->otik", G[:n], og["obj_T_world"][:, :n])
        for name, X in (("before", P), ("after", Pc)):
            e = 1000 * np.linalg.norm(X[:, :n, :3, 3] - Tt[:, :, :3, 3], axis=2); acc = 1000 * np.linalg.norm(np.diff(np.einsum("tij,otj->oti", Twc[:n, :3, :3], X[:, :n, :3, 3]) + Twc[None, :n, :3, 3], 2, axis=1), axis=2)
            print("  object centre error %s: median %.0f mm over %d object-frames; jitter (acceleration) median %.2f mm/frame^2" % (name, np.nanmedian(e), np.isfinite(e).sum(), np.nanmedian(acc)))
        print("  penetration before the push, mean over hand-frames with an object pose: %.1f mm (deepest joint)" % (1000 * np.mean(pen_before) if pen_before else float("nan")))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "poses", "meshes", "out_poses", "out_clip"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--gt", default=""); ap.add_argument("--parallax_scale", action="store_true", help="apply the mesh scale from camera parallax (off: on the tuning clip the head moves too little, and the fit collapses to scale 0.01 to 0.3)")
    ap.add_argument("--no_rest", action="store_true", help="the object smoothing as it was before 5 Dec: rotations averaged, an object frozen only while no hand is near")
    ap.add_argument("--light", type=int, default=0, help="N > 0, for poses that are already steady (obj_track.py): only drop poses 8 cm off their neighbours, fill gaps and smooth over N frames (1 = no smoothing). No rotation picking, no holding at rest or while untouched")
    ap.add_argument("--rest_m", type=float, default=0.008, help="an object whose centre moves less than this over 20 frames is at rest and gets one pose")
    ap.add_argument("--push", action="store_true", help="apply the 6.5 contact push to the hands (off: object paths only)")
    run(ap.parse_args())
