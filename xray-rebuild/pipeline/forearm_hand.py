"""The unseen hand starts where the forearm ends, bends within a wrist's range and turns slowly. PROPOSED (the user's
design, 7 Dec). Runs after free_space.py --arm and before hidden_grasp.py.

    python pipeline/forearm_hand.py <run folder> --clip clip_fs2 --arm arm_wrist.npz --out clip_fa

The forearm is tracked (SAM 2 arm masks, arm_wrist.py) on most frames where the hand is not: the hand is in the bag,
the forearm goes in after it. So on every frame of the working hand that is not a sighting that holds up (stage5
label 0), where the forearm is tracked and does not run out of the picture:

  line      the forearm's line (arm_wrist.py's end and direction, smoothed over --smooth frames). Where only a short
            strip of forearm shows, its direction runs along the bag's rim; where skin shows through the container
            (redder than the container, --skin_red, connected to the arm) at least --min_skin_px past the end, the
            line is turned toward that skin, keeping its slope in depth.
  wrist     on that line, past the forearm's end, never back over it (--along): by default as far as the skin seen
            through the container reaches (the fingertips), less the hand's own wrist-to-fingertip length; where no
            skin shows, where the motion model puts the wrist along the line; at most --max_along_m.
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
    ap.add_argument("--along", default="skin", choices=["end", "model", "model+hide", "skin"], help="how far along the forearm's line the wrist goes: at its end; where the motion model puts it along the line; that, but at least far enough that the hand is inside the container's outline; or (default) as far as skin shows through the container past the forearm's end, less the hand's length, else the motion model's")
    ap.add_argument("--frames", default="video/extracted_images"); ap.add_argument("--arm_masks", default="arm_masks.npz")
    ap.add_argument("--skin_red", type=float, default=0.25, help="skin through the container: redness (Lab a*) at least this share of the way from the container's to the bare forearm's")
    ap.add_argument("--min_skin_px", type=float, default=60, help="skin reaching at least this far past the forearm's end sets the line's direction (the forearm's own is unreliable when only a short strip of it shows)")
    ap.add_argument("--max_along_m", type=float, default=0.25, help="farthest the wrist goes past the forearm's visible end [est: a hand and some forearm]")
    ap.add_argument("--inside", type=float, default=0.8, help="share of the hand's joints inside the container's outline (or out of the picture) that counts as in the bag")
    ap.add_argument("--container", default="container_mask.npz")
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

    import cv2
    Tcw = np.linalg.inv(c["cam_T_world_cam"]); K = c["cam_K"]; occ = None
    cf = os.path.join(R, a.container)
    if os.path.exists(cf):
        occ = np.load(cf)["masks"]; occ = occ.any(0) if occ.ndim == 4 else occ

    def occd(t):
        return cv2.dilate(occ[t].astype(np.uint8), np.ones((15, 15), np.uint8)) > 0 if t < len(occ) else np.zeros(occ.shape[1:], bool)
    along_all, along_hide = [], []
    skin_rep = {}; turned_dir = np.zeros(T, bool); s_skin = np.full(T, np.nan)                                            # wrist distance past the forearm's end from skin seen through the container
    if a.along == "skin" and occ is not None:
        import glob
        frs = sorted(glob.glob(os.path.join(R, a.frames, "*")))
        AMk = np.load(os.path.join(R, a.arm_masks))["masks"]
        ext = np.nanmedian(Lc[..., 0].max(1))                              # wrist to the farthest joint along the hand, this hand's own
        for t in np.where(ok & ~seen)[0]:
            if t >= len(frs) or t >= len(AMk):
                continue
            am = AMk[t] > 0; cm = occ[t] > 0
            if am.sum() < 500 or cm.sum() < 500:
                continue
            im = cv2.imread(frs[t]); lab_ = cv2.cvtColor(cv2.GaussianBlur(im, (9, 9), 0), cv2.COLOR_BGR2LAB).astype(float)
            arm_a = np.median(lab_[am][:, 1]); far_bag = cm & ~(cv2.dilate(am.astype(np.uint8), np.ones((81, 81), np.uint8)) > 0)
            if far_bag.sum() < 500:
                continue
            bag_a = np.median(lab_[far_bag][:, 1])
            if arm_a - bag_a < 5:                                          # skin and container too alike to tell apart
                continue
            red = (cv2.GaussianBlur(lab_[..., 1], (31, 31), 0) - bag_a) / (arm_a - bag_a)
            sk = ((red > a.skin_red) & (cv2.dilate(cm.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0) & ~am).astype(np.uint8)
            sk = cv2.morphologyEx(sk, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
            n_, cc_ = cv2.connectedComponents(cv2.dilate(sk, np.ones((5, 5), np.uint8)) | cv2.dilate(am.astype(np.uint8), np.ones((9, 9), np.uint8)))
            blob = (cc_ == np.bincount(cc_[am].ravel()).argmax()) & (sk > 0)
            def proj(p):
                q = Tcw[t, :3, :3] @ p + Tcw[t, :3, 3]; return (K @ q / q[2])[:2]
            e2 = proj(E[t]); d2 = proj(E[t] + 0.05 * D[t]) - e2
            if not np.isfinite(d2).all() or np.linalg.norm(d2) < 1:
                continue
            d2 /= np.linalg.norm(d2)
            vv, uu = np.nonzero(blob)
            if not len(uu):
                s_skin[t] = 0.0; continue
            va, ua = np.nonzero(am); out = e2 - np.array([ua.mean(), va.mean()]); out /= max(np.linalg.norm(out), 1e-6)   # away from the arm's body
            rel = np.stack([uu, vv], 1) - e2; fw = rel[(np.linalg.norm(rel, axis=1) > 20) & (rel @ out > 0)]
            if len(fw) < 50:
                s_skin[t] = 0.0; continue
            db = fw.mean(0); db /= np.linalg.norm(db)
            tip = np.percentile(fw @ db, 95)                                # how far skin reaches past the end, in pixels
            if tip >= a.min_skin_px and np.degrees(np.arccos(np.clip(db @ d2, -1, 1))) > 20:
                Rc = Tcw[t, :3, :3]; dc = Rc @ D[t]; xy = np.sqrt(max(1e-6, 1 - dc[2] ** 2))   # the arm goes on where the skin is: keep the
                dn = Rc.T @ np.array([db[0] * xy, db[1] * xy, dc[2]]); D[t] = dn / np.linalg.norm(dn); turned_dir[t] = True   # line's depth slope
            ss = np.arange(0, a.max_along_m + ext + 1e-9, 0.005)
            px = np.array([np.linalg.norm(proj(E[t] + s_ * D[t]) - e2) for s_ in ss])
            s_tip = ss[np.argmin(np.abs(px - tip))]
            s_skin[t] = max(0.0, s_tip - ext)
        skin_rep = dict(skin_frames=int(np.isfinite(s_skin).sum()), line_turned_to_skin=int(turned_dir.sum())); skin_rep["skin_wrist_past_end_m"] = [round(float(np.nanmedian(s_skin)), 3), round(float(np.nanpercentile(s_skin, 90)), 3)] if np.isfinite(s_skin).any() else []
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
        Rt = [from_angles(A_[i_], Dt[i_]) for i_ in range(len(ts))]
        # how far along the forearm's line: where the motion model puts the wrist along it (never back over the forearm),
        # and, where the forearm ends at the bag, at least far enough that the hand is inside the bag's outline
        sm = np.array([(F0[t, :3, 3] - Et[i_]) @ Dt[i_] if fin[t] else np.nan for i_, t in enumerate(ts)])
        g = np.isfinite(sm); sm[~g] = np.interp(np.where(~g)[0], np.where(g)[0], sm[g])
        sh = np.zeros(len(ts)); fl_ = [t for t in ts if np.isfinite(Lc[t]).all()]
        for i_, t in enumerate(ts):
            if a.along != "model+hide" or occ is None or not ok[t] or AW["ends_at"][t] != 1:
                continue
            Lt = Lc[min(fl_, key=lambda k: abs(k - t))]; Jw = Lt @ Rt[i_].T
            om = occd(t)
            for s_ in np.arange(0, a.max_along_m + 1e-9, 0.01):
                jc = (Jw + Et[i_] + s_ * Dt[i_]) @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
                z = jc[:, 2]; uv = jc[:, :2] / np.maximum(z, 1e-6)[:, None] * [K[0, 0], K[1, 1]] + [K[0, 2], K[1, 2]]
                inn = (z > 0) & (uv[:, 0] >= 0) & (uv[:, 0] < om.shape[1]) & (uv[:, 1] >= 0) & (uv[:, 1] < om.shape[0])
                hid = np.ones(len(jc), bool); hid[inn] = om[uv[inn, 1].astype(int), uv[inn, 0].astype(int)]
                if hid.mean() >= a.inside:
                    sh[i_] = s_; break
            else:
                sh[i_] = a.max_along_m
        if a.along == "skin":
            sk_ = np.array([s_skin[t] for t in ts]); sh = np.where(np.isfinite(sk_), sk_, 0.0)
            sa = np.where(np.isfinite(sk_), sk_, np.maximum(sm, 0))           # skin where it shows, else the motion model along the line
            sa = np.clip(sa, 0, a.max_along_m)
        else:
            sa = np.clip(np.maximum(sm, sh) if a.along != "end" else np.zeros(len(ts)), 0, a.max_along_m)
        sa = capped(ease_mean(sa[:, None], 5), a.max_move_m / 2)[:, 0]
        along_all.extend(sa.tolist()); along_hide.extend(sh[sh > 0].tolist())
        P = capped(Et + sa[:, None] * Dt, a.max_move_m / np.sqrt(3))
        for i_, t in enumerate(ts):
            Fn[t, :3, :3] = Rt[i_]; Fn[t, :3, 3] = P[i_]; Fn[t, 3] = [0, 0, 0, 1]; key[t] = ok[t]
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
    def off_line(p, t):                                                    # wrist's distance from the forearm's line, and past its end
        r = p - AW["end_w"][t]; al = r @ AW["dir_w"][t]; return np.linalg.norm(r - al * AW["dir_w"][t]), al
    de = [off_line(J[wk, t, 0], t)[0] for t in np.where(fl & ok)[0]]
    bd = np.degrees([to_angles(Fo[t, :3, :3], D[t])[:2] for t in np.where(fl & ok)[0]])
    def turns(Fx):
        g = [np.degrees(np.linalg.norm((Rotation.from_matrix(Fx[t, :3, :3]).inv() * Rotation.from_matrix(Fx[t + 1, :3, :3])).as_rotvec()))
             for t in range(T - 1) if (fl[t] or fl[t + 1]) and np.isfinite(Fx[t]).all() and np.isfinite(Fx[t + 1]).all()]
        return np.array(g)
    g0, g1 = turns(F0), turns(Fo)
    bd0 = np.degrees([to_angles(F0[t, :3, :3], D[t])[:2] for t in np.where(fl & ok & fin)[0]])
    de0 = [off_line(F0[t, :3, 3], t)[0] for t in np.where(fl & ok & fin)[0]]
    rep.update(skin_rep); rep.update(along_m=dict(median=round(float(np.median(along_all)), 3), p90=round(float(np.percentile(along_all, 90)), 3)) if along_all else {},
               along_hide_frames=len(along_hide), hand=["left", "right"][wk], frames_changed=int(len(ch)),
               wrist_off_forearm_line_mm=dict(before=[round(float(np.median(de0)) * 1000), round(float(np.percentile(de0, 90)) * 1000)],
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
