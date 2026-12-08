"""The unseen hand starts where the forearm ends, bends within a wrist's range and turns slowly. PROPOSED (the user's
design, 7 Dec). Runs after free_space.py --arm and before hidden_grasp.py.

    python pipeline/forearm_hand.py <run folder> --clip clip_fs2 --arm arm_wrist.npz --out clip_fa

The forearm is tracked (SAM 2 arm masks, arm_wrist.py) on most frames where the hand is not: the hand is in the bag,
the forearm goes in after it. So on every frame of the working hand that is not a sighting that holds up (stage5
label 0), where the forearm is tracked and does not run out of the picture:

  wrist     at the forearm's end (arm_wrist.py's end_w, already calibrated against seen wrists), smoothed over
            --smooth frames. The hand is drawn from there outward, never back over the forearm.
  bend      the hand's angle to the forearm is held inside a wrist's range: flexion/extension within
            +-(--flex_deg) and radial/ulnar deviation within +-(--dev_deg), measured as the forearm's direction in
            the hand's own frame (wrist -> middle knuckle, palm normal). The roll about the forearm (pronation) is
            not seen in a 2D outline and is kept from the input.
  damping   the hand turns at most --max_turn_deg per frame, and a forward-backward smoothing (--damp, the share of
            the way to the target taken per frame) removes flips; the range is enforced again after smoothing.
  gaps      frames inside a filled stretch where the forearm is lost are interpolated between the frames on each
            side that have it (wrist lerp, turn slerp), under the same limits.
  edges     each stretch is eased onto the input over --blend frames next to a sighting, as free_space.py does.

The fingers keep their shape in the hand's frame. Writes --out (the clip) with stage5_labels.npz (label as input,
plus fa_key: frames placed from the forearm) and forearm_hand.json.
"""
import argparse, json, os, sys
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from hidden_grasp import hand_frame, runs  # noqa: E402


def rot_to(a, b):
    """Smallest rotation taking unit vector a to unit vector b."""
    v = np.cross(a, b); s = np.linalg.norm(v); c = float(a @ b)
    if s < 1e-9:
        return np.eye(3) if c > 0 else Rotation.from_rotvec(np.pi * np.array([0, 0, 1.0])).as_matrix()
    return Rotation.from_rotvec(v / s * np.arctan2(s, c)).as_matrix()


def bend_angles(R, d):
    """Flexion and deviation (deg) of the hand frame R against forearm direction d (elbow -> wrist)."""
    dh = R.T @ d
    return np.degrees(np.arctan2(dh[2], dh[0])), np.degrees(np.arctan2(dh[1], dh[0]))


def clamp_bend(R, d, flex, dev):
    """Turn the hand (about its wrist) the least that brings its bend inside +-flex, +-dev."""
    dh = R.T @ d; dh = dh / np.linalg.norm(dh)
    f, v = np.arctan2(dh[2], dh[0]), np.arctan2(dh[1], dh[0])
    fc, vc = np.clip(f, -np.radians(flex), np.radians(flex)), np.clip(v, -np.radians(dev), np.radians(dev))
    if abs(fc - f) < 1e-9 and abs(vc - v) < 1e-9 and dh[0] > 0:
        return R
    tgt = np.array([1.0, np.tan(vc), np.tan(fc)]); tgt /= np.linalg.norm(tgt)
    Q = rot_to(dh, tgt)                                                    # R_new^T d = Q R^T d = tgt
    return R @ Q.T


def step_toward(R0, R1, frac, max_rad):
    """frac of the way from R0 to R1, at most max_rad."""
    rv = (Rotation.from_matrix(R0).inv() * Rotation.from_matrix(R1)).as_rotvec(); ang = np.linalg.norm(rv)
    k = min(frac * ang, max_rad)
    return R0 if ang < 1e-9 else (Rotation.from_matrix(R0) * Rotation.from_rotvec(rv / ang * k)).as_matrix()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_fs"); ap.add_argument("--arm", default="arm_wrist.npz")
    ap.add_argument("--out", default="clip_fa")
    ap.add_argument("--flex_deg", type=float, default=60.0, help="flexion/extension limit either way [est: anatomical range roughly 60-80 deg]")
    ap.add_argument("--dev_deg", type=float, default=25.0, help="radial/ulnar deviation limit either way [est: about 20 radial, 30-35 ulnar]")
    ap.add_argument("--max_turn_deg", type=float, default=6.0, help="most the hand turns in one frame (6 deg at 30 fps = 180 deg/s) [est]")
    ap.add_argument("--max_arm_turn_deg", type=float, default=4.0, help="most the forearm's measured line may turn in one frame (its noise otherwise turns the hand) [est]")
    ap.add_argument("--damp", type=float, default=0.35, help="share of the way to the forearm-set turn taken per frame, forward and backward")
    ap.add_argument("--max_move_m", type=float, default=0.04, help="most the wrist moves in one frame")
    ap.add_argument("--smooth", type=int, default=5, help="median window (frames) on the forearm's end")
    ap.add_argument("--blend", type=int, default=8, help="frames over which a stretch eases onto the input next to a sighting")
    a = ap.parse_args(); R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); T = len(c["cam_T_world_cam"]); J = c["hand_joints"].copy()
    L = np.load(os.path.join(R, a.clip, "stage5_labels.npz")); lab = L["label"]
    AW = np.load(os.path.join(R, a.arm)); wk = int(AW["hand"])
    ok = AW["valid"][:T] & (AW["ends_at"][:T] != 2) & np.isfinite(AW["end_w"][:T]).all(1)
    seen = lab[wk] == 0
    F0 = hand_frame(J[wk]); fin = np.isfinite(F0).all((1, 2))
    Lc = np.full_like(J[wk], np.nan); Lc[fin] = np.einsum("tjk,tkl->tjl", J[wk, fin] - F0[fin, None, :3, 3], F0[fin, :3, :3])   # fingers in the hand frame

    # the forearm's end, smoothed (median over a window of valid frames)
    E = np.full((T, 3), np.nan); D = np.full((T, 3), np.nan); hw = a.smooth // 2
    for t in np.where(ok)[0]:
        w = [s for s in range(t - hw, t + hw + 1) if 0 <= s < T and ok[s]]
        E[t] = np.median(AW["end_w"][w], 0); d = np.median(AW["dir_w"][w], 0); D[t] = d / np.linalg.norm(d)

    up = np.asarray(np.load(os.path.join(R, "gravity_tracks.npz"))["up_world_fused"], float)
    up = up / np.linalg.norm(up)

    def basis(d):                                                          # the forearm's frame: x along it, z toward up
        z = up - (up @ d) * d; z = z / np.linalg.norm(z) if np.linalg.norm(z) > 1e-6 else np.cross(d, [1.0, 0, 0])
        return np.stack([d, np.cross(z, d), z], 1)

    def to_angles(Rh, d):                                                  # hand turn in the forearm's frame: deviation, flexion, roll
        return Rotation.from_matrix(basis(d).T @ Rh).as_euler("ZYX")

    def from_angles(ang, d):
        return basis(d) @ Rotation.from_euler("ZYX", ang).as_matrix()

    def capped(x, cap):                                                    # forward and backward rate limit, averaged: steps stay within cap
        f = x.copy(); b = x.copy()
        for i_ in range(1, len(x)):
            f[i_] = f[i_ - 1] + np.clip(x[i_] - f[i_ - 1], -cap, cap)
        for i_ in range(len(x) - 2, -1, -1):
            b[i_] = b[i_ + 1] + np.clip(x[i_] - b[i_ + 1], -cap, cap)
        return 0.5 * (f + b)

    def ease_mean(x, k):                                                   # zero-phase moving average
        if k <= 1 or len(x) < 3:
            return x
        pad = np.r_[np.repeat(x[:1], k // 2, 0), x, np.repeat(x[-1:], k // 2, 0)]
        return np.stack([np.convolve(pad[:, m], np.ones(k) / k, "valid") for m in range(x.shape[1])], 1)[:len(x)]

    Fn = F0.copy(); key = np.zeros(T, bool); rep = dict(stretches=0, frames_forearm=0, frames_gap=0, clamped=0)
    lim = np.radians([a.dev_deg, a.flex_deg]); cap = np.radians(a.max_turn_deg) / np.sqrt(3)
    for s, e in runs(~seen):                                               # each filled stretch [s, e)
        idx = [t for t in range(s, e) if ok[t] and fin[t]]
        if not idx:
            continue
        rep["stretches"] += 1; lo, hi = idx[0], idx[-1]; ts = list(range(lo, hi + 1))
        Dt = np.array([D[t] if ok[t] else np.nan * D[lo] for t in ts]); Et = np.array([E[t] if ok[t] else np.nan * E[lo] for t in ts])
        for m in range(3):                                                 # forearm lost inside the stretch: interpolate its line
            g = np.isfinite(Dt[:, m]); Dt[~g, m] = np.interp(np.where(~g)[0], np.where(g)[0], Dt[g, m]); Et[~g, m] = np.interp(np.where(~g)[0], np.where(g)[0], Et[g, m])
        Dt = capped(ease_mean(Dt, 5), np.sin(np.radians(a.max_arm_turn_deg)) / np.sqrt(3))   # the forearm's line turns slowly too
        Dt /= np.linalg.norm(Dt, axis=1, keepdims=True); rep["frames_gap"] += int(sum(not ok[t] for t in ts))
        A_ = np.full((len(ts), 3), np.nan)
        for i_, t in enumerate(ts):
            if fin[t]:
                A_[i_] = to_angles(F0[t, :3, :3], Dt[i_])
        for m in range(3):
            g = np.isfinite(A_[:, m]); A_[~g, m] = np.interp(np.where(~g)[0], np.where(g)[0], A_[g, m])
        bent = np.abs(A_[:, :2]) > lim; rep["clamped"] += int(bent.any(1).sum())
        A_[:, :2] = np.clip(A_[:, :2], -lim, lim)                          # the wrist's range
        r = np.unwrap(A_[:, 2]); A_[:, 2] = r[0] + (r[-1] - r[0]) * np.linspace(0, 1, len(ts))   # roll: eased end to end, not per frame
        A_[:, :2] = ease_mean(A_[:, :2], 5)
        A_ = capped(A_, cap); A_[:, :2] = np.clip(A_[:, :2], -lim, lim)    # damping, then the range again
        P = capped(Et, a.max_move_m / np.sqrt(3))
        for i_, t in enumerate(ts):
            Fn[t, :3, :3] = from_angles(A_[i_], Dt[i_]); Fn[t, :3, 3] = P[i_]; Fn[t, 3] = [0, 0, 0, 1]; key[t] = ok[t]
        rep["frames_forearm"] += int(sum(ok[t] for t in ts))
        # ease from the last sighting before (and onto the first after) over --blend frames, through the frames between
        st = s - 1 if s > 0 and fin[s - 1] else None; en = e if e < T and fin[e] else None
        for t in range(s, e):
            if t in ts:
                continue
            ref = lo if t < lo else hi; Fn[t] = Fn[ref]                     # before the forearm is found / after it is lost: hold
        for t in range(s, e):
            k = min(abs(t - st) if st is not None else 1e9, abs(en - t) if en is not None else 1e9)
            if k < a.blend and np.isfinite(Fn[t]).all():
                src_ = F0[st] if (st is not None and abs(t - st) == k) else F0[en]
                w = 0.5 - 0.5 * np.cos(np.pi * k / a.blend)
                r_ = Slerp([0, 1], Rotation.from_matrix(np.stack([src_[:3, :3], Fn[t, :3, :3]])))([w]).as_matrix()[0]
                Fn[t, :3, :3] = r_; Fn[t, :3, 3] = (1 - w) * src_[:3, 3] + w * Fn[t, :3, 3]
    ch = np.where(np.isfinite(Fn).all((1, 2)) & ~np.isclose(Fn, F0).all((1, 2)))[0]
    for t in ch:
        J[wk, t] = Lc[t] @ Fn[t, :3, :3].T + Fn[t, :3, 3]

    # report: wrist to the forearm's end, bend range, turn per frame on filled frames
    fl = ~seen & np.isfinite(J[wk]).all((1, 2))
    Fo = hand_frame(J[wk])
    de = [np.linalg.norm(J[wk, t, 0] - AW["end_w"][t]) for t in np.where(fl & ok)[0]]
    bd = np.degrees([to_angles(Fo[t, :3, :3], D[t])[:2] for t in np.where(fl & ok)[0]])
    def turns(Fx):
        g = [np.degrees(np.linalg.norm((Rotation.from_matrix(Fx[t, :3, :3]).inv() * Rotation.from_matrix(Fx[t + 1, :3, :3])).as_rotvec()))
             for t in range(T - 1) if (fl[t] or fl[t + 1]) and np.isfinite(Fx[t]).all() and np.isfinite(Fx[t + 1]).all()]
        return np.array(g)
    g0, g1 = turns(F0), turns(Fo)
    bd0 = np.degrees([to_angles(F0[t, :3, :3], D[t])[:2] for t in np.where(fl & ok & fin)[0]])
    de0 = [np.linalg.norm(F0[t, :3, 3] - AW["end_w"][t]) for t in np.where(fl & ok & fin)[0]]
    rep.update(hand=["left", "right"][wk], frames_changed=int(len(ch)),
               wrist_to_forearm_end_mm=dict(before=[round(float(np.median(de0)) * 1000), round(float(np.percentile(de0, 90)) * 1000)],
                                            after=[round(float(np.median(de)) * 1000), round(float(np.percentile(de, 90)) * 1000)]),
               bend_abs_p90_deg_dev_flex=dict(before=np.round(np.percentile(np.abs(bd0), 90, 0), 1).tolist(), after=np.round(np.percentile(np.abs(bd), 90, 0), 1).tolist()),
               turn_per_frame_deg=dict(before=[round(float(np.median(g0)), 1), round(float(np.percentile(g0, 90)), 1), round(float(g0.max()), 1), int((g0 > 20).sum())],
                                       after=[round(float(np.median(g1)), 1), round(float(np.percentile(g1, 90)), 1), round(float(g1.max()), 1), int((g1 > 20).sum())]))
    oc = dict(c); oc["hand_joints"] = J
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k != "hand_joints" and k in oc:
            oc.pop(k)
    meta = dict(meta); meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in oc}
    meta["fields"]["hand_joints"] = dict(meta["fields"].get("hand_joints", {}), forearm_hand="forearm_hand.py: unseen wrist at the forearm's end, bend within a wrist's range, damped turns")
    clipdata.save(os.path.join(R, a.out), meta, oc)
    extra = {k: L[k] for k in L.files if k != "label"}; fa = np.zeros((2, T), bool); fa[wk] = key
    np.savez_compressed(os.path.join(R, a.out, "stage5_labels.npz"), label=lab, fa_key=fa, **extra)
    json.dump(rep, open(os.path.join(R, "forearm_hand.json"), "w"), indent=1, default=int)
    print(json.dumps(rep, default=int))


if __name__ == "__main__":
    main()
