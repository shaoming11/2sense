"""The working hand over the whole clip: the hidden hand from the forearm, all of it smooth, every pose possible.
PROPOSED (the user's design, 7 Dec). Runs after free_space.py --arm and before hidden_grasp.py.

    python pipeline/forearm_hand.py <run folder> --clip clip_fs2 --arm arm_wrist.npz --out clip_fa3

Targets (measurements), per frame of the working hand:
  sightings  the seen hand (stage5 label 0), weight --w_seen.
  forearm    on filled frames where the forearm is tracked (arm_wrist.py, not running out of the picture): the wrist
             on the forearm's line, past its end by as much as skin seen through the container says (--along skin;
             the line itself turned toward that skin where only a short strip of forearm shows), weight --w_arm;
             the hand's turn with its bend held within +-(--dev_deg) and +-(--flex_deg) of the forearm, roll eased
             between the sightings at the ends of the stretch.
  free space elsewhere on filled frames, where free_space.py put the hand (hidden or out of view), weight --w_free.
Solve: one least-acceleration track over the whole clip for position and for turn (quaternions, one sign), plus a
  speed penalty between two hidden frames (the hidden hand stays nearly still), with sightings that disagree with the
  track (a flipped or jumped detection) weighed down step by step (Cauchy, --robust_m / --robust_q). So a handover
  between a seen and a hidden frame is just another smooth step.
Fingers: seen frames keep only possible poses (hand_checks.py), the median of the nearest few; hidden frames hold the
  fingers of the last seen pose before they went out of sight, eased onto the next sighting's over --blend frames;
  then the same robust smoother over the whole clip, and any frame still awkward takes the nearest possible pose.
  hidden_grasp.py --grip_frames closes them into the grip only just before the grasp.
Writes --out (the clip) with stage5_labels.npz (label as input, plus fa_key: frames placed from the forearm) and
forearm_hand.json.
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
    ap.add_argument("--w_seen", type=float, default=10.0, help="weight of a sighting against the forearm's targets (1.0 and 0.3)")
    ap.add_argument("--w_arm", type=float, default=10.0, help="weight of the forearm's wrist position (a measurement, like a sighting)")
    ap.add_argument("--w_free", type=float, default=1.0, help="weight of free_space.py's position where the forearm is not tracked (it keeps the hand hidden or out of view)")
    ap.add_argument("--off_arm_share", type=float, default=0.1, help="most of the hidden hand's outline (joints, palm edges, the mesh's stub behind the wrist) that may lie on the visible arm track")
    ap.add_argument("--off_arm_erode", type=int, default=7, help="px eroded off the arm track first (its rim is soft)")
    ap.add_argument("--stub_m", type=float, default=0.03, help="how far the drawn hand mesh reaches behind its wrist joint [est: MANO's wrist edge]")
    ap.add_argument("--w_out", type=float, default=10.0, help="weight of the out-of-view position where no arm is in the picture")
    ap.add_argument("--arm_min_px", type=int, default=1000, help="fewer arm-track pixels than this: no arm in the picture")
    ap.add_argument("--out_margin_px", type=float, default=300, help="the wrist this far outside the picture counts as the hand out of it")
    ap.add_argument("--lam_pos", type=float, default=100.0, help="smoothing on the wrist's acceleration against the measurements")
    ap.add_argument("--lam_rot", type=float, default=100.0, help="smoothing on the turn's acceleration")
    ap.add_argument("--robust_m", type=float, default=0.03, help="a sighting this far (m) from the smooth track counts half")
    ap.add_argument("--robust_q", type=float, default=0.15, help="a sighting this far (quaternion distance, about 17 deg) from the smooth turn counts half")
    ap.add_argument("--vel_pos", type=float, default=100.0, help="speed penalty on hidden frames, position")
    ap.add_argument("--vel_rot", type=float, default=100.0, help="speed penalty on hidden frames, turn")
    ap.add_argument("--lam_fing", type=float, default=100.0, help="smoothing on the fingers' acceleration (hand frame)")
    ap.add_argument("--vel_fing", type=float, default=100.0, help="speed penalty on hidden frames' fingers")
    ap.add_argument("--robust_fing", type=float, default=0.03, help="a sighting's fingers this far (m, all joints) from the smooth track count half")
    ap.add_argument("--max_speed_mps", type=float, default=0.5, help="the hidden wrist's speed limit [est: a hand feeling around in a bag]")
    ap.add_argument("--max_turn_dps", type=float, default=90.0, help="the hidden hand's turn limit, deg/s [est]")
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
    from hand_checks import awkward, flex_sign, bone_lengths
    sgn = flex_sign(J[wk], seen & fin); ref_len = np.nanmedian(bone_lengths(J[wk][seen & fin]), 0)
    bad, _ = awkward(J[wk], sgn, ref_len)
    fps = float(meta["fps"]); vmax = a.max_speed_mps / fps; wmax = np.radians(a.max_turn_dps) / fps

    def smooth(X, W, lam, x0, x1):
        """Least acceleration path through weighted targets X (n, d), with x0 before and x1 after held exactly (None: free)."""
        n, d = X.shape; xs = [x0] + [None] * n + [x1]
        m = n + 2; D2 = np.zeros((m - 2, m))
        for k in range(m - 2):
            D2[k, k:k + 3] = [1, -2, 1]
        A = lam * D2.T @ D2; b = np.zeros((m, d)); A[1:-1, 1:-1] += np.diag(W); b[1:-1] = W[:, None] * np.nan_to_num(X)
        free = [k for k in range(m) if not (k == 0 and x0 is not None) and not (k == m - 1 and x1 is not None)]
        fixed = [k for k in range(m) if k not in free]
        xf = np.zeros((m, d))
        for k in fixed:
            xf[k] = xs[k]
        anchor = x0 if x0 is not None else x1                               # a whisper toward the known end where nothing else says
        A[free, free] += 1e-6; b[free] += 1e-6 * anchor
        sol = np.linalg.solve(A[np.ix_(free, free)], b[free] - A[np.ix_(free, fixed)] @ xf[fixed]) if fixed else np.linalg.solve(A[np.ix_(free, free)], b[free])
        xf[free] = sol
        return xf[1:-1]

    Fn = F0.copy(); Ln = Lc.copy(); key = np.zeros(T, bool)
    rep = dict(stretches=0, frames_forearm=0, frames_gap=0, clamped=0, lam_used=[], held_fingers_from_awkward=0, out_of_view_frames=0, slid_off_forearm=0)
    lim = np.radians([a.dev_deg, a.flex_deg])
    good_seen = np.where(seen & fin & ~bad)[0]
    arm_px = np.zeros(T, int); AMx = None
    if os.path.exists(os.path.join(R, a.arm_masks)):
        AMx = np.load(os.path.join(R, a.arm_masks))["masks"]; n_ = min(T, len(AMx)); arm_px[:n_] = (AMx[:n_, ::4, ::4] > 0).reshape(n_, -1).sum(1) * 16
    okk = np.where(ok)[0]

    def out_of_view(t):
        """No arm in the picture: back along the forearm's line (from the nearest frame that has it) until the hand is out of it."""
        if arm_px[t] >= a.arm_min_px or not len(okk):
            return None
        k = okk[np.argmin(np.abs(okk - t))]
        if abs(int(k) - int(t)) > 90:
            return None
        H_, W_ = meta["image_size"][1], meta["image_size"][0]
        for s_ in np.arange(0, 1.0, 0.02):
            p = E[k] - s_ * D[k]; q = Tcw[t, :3, :3] @ p + Tcw[t, :3, 3]
            if q[2] < 0.05:
                return p
            u, v = (K @ q / q[2])[:2]
            m_ = a.out_margin_px
            if u < -m_ or u > W_ + m_ or v < -m_ or v > H_ + m_:
                return p
        return None
    for t in np.where(seen & fin)[0]:                                      # seen fingers: possible poses only, median of the nearest few
        nb_ = good_seen[np.abs(good_seen - t) <= 2]
        if not len(nb_) and len(good_seen):
            k_ = good_seen[np.argmin(np.abs(good_seen - t))]; nb_ = [k_] if abs(int(k_) - int(t)) <= 10 else []
        if len(nb_):
            Ln[t] = np.median(Lc[nb_], 0)
    TP = np.full((T, 3), np.nan); TR = np.full((T, 4), np.nan); WPg = np.zeros(T); WRg = np.zeros(T)
    for t in np.where(seen & fin)[0]:                                      # sightings are measurements too, not fixed anchors
        TP[t] = F0[t, :3, 3]; TR[t] = Rotation.from_matrix(F0[t, :3, :3]).as_quat(); WPg[t] = a.w_seen; WRg[t] = a.w_seen
    for s, e in runs(~seen):                                               # each filled stretch [s, e)
        st = s - 1 if s > 0 and fin[s - 1] else None; en = e if e < T and fin[e] else None
        if st is None and en is None:
            continue
        rep["stretches"] += 1; n = e - s
        PX = np.full((n, 3), np.nan); RX = [None] * n; WP = np.zeros(n); WR = np.zeros(n)
        idx = [t for t in range(s, e) if ok[t] and fin[t]]
        if idx:                                                            # the forearm's targets: wrist on its line, bend within range
            lo, hi = idx[0], idx[-1]; ts = list(range(lo, hi + 1))
            Dt = np.array([D[t] if ok[t] else np.nan * D[lo] for t in ts]); Et = np.array([E[t] if ok[t] else np.nan * E[lo] for t in ts])
            for m_ in range(3):
                g = np.isfinite(Dt[:, m_]); Dt[~g, m_] = np.interp(np.where(~g)[0], np.where(g)[0], Dt[g, m_]); Et[~g, m_] = np.interp(np.where(~g)[0], np.where(g)[0], Et[g, m_])
            Dt = capped(ease_mean(Dt, 5), np.sin(np.radians(a.max_arm_turn_deg)) / np.sqrt(3))   # the line turns slowly too
            Dt /= np.linalg.norm(Dt, axis=1, keepdims=True); rep["frames_gap"] += int(sum(not ok[t] for t in ts))
            A_ = np.full((len(ts), 3), np.nan)
            for i_, t in enumerate(ts):
                if fin[t]:
                    A_[i_] = to_angles(F0[t, :3, :3], Dt[i_])
            for m_ in range(3):
                g = np.isfinite(A_[:, m_]); A_[~g, m_] = np.interp(np.where(~g)[0], np.where(g)[0], A_[g, m_])
            rep["clamped"] += int((np.abs(A_[:, :2]) > lim).any(1).sum()); A_[:, :2] = np.clip(A_[:, :2], -lim, lim)
            r0 = to_angles(F0[st, :3, :3], Dt[0])[2] if st is not None else A_[0, 2]   # roll: from the sightings at the ends, not per frame
            r1 = to_angles(F0[en, :3, :3], Dt[-1])[2] if en is not None else r0
            r1 = r0 + np.angle(np.exp(1j * (r1 - r0))); A_[:, 2] = r0 + (r1 - r0) * np.linspace(0, 1, len(ts))
            sm = np.array([(F0[t, :3, 3] - Et[i_]) @ Dt[i_] if fin[t] else np.nan for i_, t in enumerate(ts)])
            g = np.isfinite(sm); sm[~g] = np.interp(np.where(~g)[0], np.where(g)[0], sm[g])
            if a.along == "skin":
                sk_ = np.array([s_skin[t] for t in ts]); sa = np.where(np.isfinite(sk_), sk_, np.maximum(sm, 0))
            elif a.along == "end":
                sa = np.zeros(len(ts))
            else:
                sa = np.maximum(sm, 0)
            sa = np.clip(sa, 0, a.max_along_m)
            if AMx is not None and a.off_arm_share < 1:                    # where the forearm is seen the hand is not: slide along the line until
                gs_ = good_seen[np.abs(good_seen - lo) <= 60]               # the hand's outline (with the mesh's stub behind the wrist) is off it
                Lp = Lc[gs_[np.argmin(np.abs(gs_ - lo))]] if len(gs_) else None
                for i_, t in enumerate(ts):
                    if not ok[t] or Lp is None or t >= len(AMx):
                        continue
                    Rt_ = from_angles(A_[i_], Dt[i_]); am_ = AMx[t] > 0
                    if a.off_arm_erode > 0:
                        am_ = cv2.erode(am_.astype(np.uint8), np.ones((a.off_arm_erode, a.off_arm_erode), np.uint8)) > 0
                    probe = np.r_[Lp[1:], [[-a.stub_m, 0, 0], [-a.stub_m, 0.035, 0], [-a.stub_m, -0.035, 0], [0, 0.035, 0], [0, -0.035, 0]]] @ Rt_.T
                    for s_ in np.arange(sa[i_], a.max_along_m + 1e-9, 0.005):
                        q_ = (probe + Et[i_] + s_ * Dt[i_]) @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
                        uv_ = q_[:, :2] / np.maximum(q_[:, 2:3], 1e-6) * [K[0, 0], K[1, 1]] + [K[0, 2], K[1, 2]]
                        inn = (q_[:, 2] > 0) & (uv_[:, 0] >= 0) & (uv_[:, 0] < am_.shape[1]) & (uv_[:, 1] >= 0) & (uv_[:, 1] < am_.shape[0])
                        on = np.zeros(len(q_), bool); on[inn] = am_[uv_[inn, 1].astype(int), uv_[inn, 0].astype(int)]
                        if on.mean() <= a.off_arm_share:
                            if s_ > sa[i_]:
                                rep["slid_off_forearm"] += 1
                            sa[i_] = s_; break
            along_all.extend(sa.tolist())
            for i_, t in enumerate(ts):
                PX[t - s] = Et[i_] + sa[i_] * Dt[i_]; RX[t - s] = from_angles(A_[i_], Dt[i_])
                WP[t - s] = a.w_arm if ok[t] else 0.3 * a.w_arm; WR[t - s] = 0.3 if ok[t] else 0.1; key[t] = ok[t]
            rep["frames_forearm"] += len(idx)
        for k, t in enumerate(range(s, e)):                                # targets for the whole-track solve below
            if RX[k] is None and fin[t]:
                p_out = out_of_view(t)
                if p_out is not None:                                      # no arm in the picture: the hand is out of it, not in the bag
                    TP[t] = p_out; WPg[t] = a.w_out; rep["out_of_view_frames"] += 1
                else:                                                      # else where free space put it (hidden, or out of view)
                    TP[t] = F0[t, :3, 3]; WPg[t] = a.w_free
                continue
            if RX[k] is not None:
                TP[t] = PX[k]; TR[t] = Rotation.from_matrix(RX[k]).as_quat(); WPg[t] = WP[k]; WRg[t] = WR[k]
        # fingers: held as they were just before the hand went out of sight (the nearest seen pose that is possible),
        # eased onto the next sighting's over the last --blend frames
        def held(t0, before):
            cand = good_seen[good_seen <= t0] if before else good_seen[good_seen >= t0]
            if not len(cand):
                return None
            k = cand[-1] if before else cand[0]
            return Ln[k] if abs(int(k) - int(t0)) <= 30 else None
        Lh0 = held(st, True) if st is not None else None; Lh1 = held(en, False) if en is not None else None
        if Lh0 is None and st is not None:
            Lh0 = Ln[st]; rep["held_fingers_from_awkward"] += 1
        if Lh1 is None and en is not None:
            Lh1 = Ln[en]
        Lh0 = Lh0 if Lh0 is not None else Lh1; Lh1 = Lh1 if Lh1 is not None else Lh0
        nb = min(a.blend, n)
        for k, t in enumerate(range(s, e)):
            w = 0.0 if k < n - nb else 0.5 - 0.5 * np.cos(np.pi * (k - (n - nb) + 1) / (nb + 1))
            Ln[t] = (1 - w) * Lh0 + w * Lh1
    # the whole track at once: least acceleration through the measurements, sightings that disagree with the rest
    # (a flipped or jumped detection) weighed down step by step (Cauchy), so a handover is just another smooth step
    def track(X, W, lam, c, iters=6, V=None):
        """V (n-1,): a speed penalty per frame pair (the hidden hand stays nearly still)."""
        n_, d_ = X.shape; D2 = np.zeros((n_ - 2, n_))
        for k in range(n_ - 2):
            D2[k, k:k + 3] = [1, -2, 1]
        H = lam * D2.T @ D2
        if V is not None:
            D1 = np.zeros((n_ - 1, n_)); D1[np.arange(n_ - 1), np.arange(n_ - 1)] = -1; D1[np.arange(n_ - 1), np.arange(1, n_)] = 1
            H = H + D1.T @ np.diag(V) @ D1
        H = H; m = np.isfinite(X).all(1) & (W > 0); w = W.copy(); w[~m] = 0
        Xf = np.nan_to_num(X); x = None
        anchor = np.nanmedian(X[m], 0)
        for _ in range(iters):
            A = H + np.diag(w) + 1e-6 * np.eye(n_); x = np.linalg.solve(A, w[:, None] * Xf + 1e-6 * anchor)
            r = np.linalg.norm(x - Xf, axis=1); w = np.where(m, W / (1 + (r / c) ** 2), 0)
        return x, w
    span = np.where(np.isfinite(TP).all(1))[0]
    lo_, hi_ = span[0], span[-1] + 1
    Q = TR.copy()
    prev = None
    for t in range(T):                                                     # one sign for the quaternions, frame to frame
        if np.isfinite(Q[t]).all():
            if prev is not None and Q[t] @ prev < 0:
                Q[t] = -Q[t]
            prev = Q[t]
    hid = ~seen[lo_:hi_]; Vh = np.where(hid[:-1] & hid[1:], 1.0, 0.0)  # between two hidden frames only: sightings stay put
    Ps, wp = track(TP[lo_:hi_], WPg[lo_:hi_], a.lam_pos, a.robust_m, V=a.vel_pos * Vh)
    Qs, wq = track(Q[lo_:hi_], WRg[lo_:hi_], a.lam_rot, a.robust_q, V=a.vel_rot * Vh)
    Qs /= np.linalg.norm(Qs, axis=1, keepdims=True)
    rep["seen_downweighted"] = dict(position=int(((wp < 0.5 * a.w_seen) & seen[lo_:hi_]).sum()), turn=int(((wq < 0.5 * a.w_seen) & seen[lo_:hi_]).sum()))
    for k, t in enumerate(range(lo_, hi_)):
        Rm = Rotation.from_quat(Qs[k]).as_matrix()                         # the targets were already held to the wrist's range
        Fn[t, :3, :3] = Rm; Fn[t, :3, 3] = Ps[k]; Fn[t, 3] = [0, 0, 0, 1]
    for t in range(0, lo_):                                                # before the first measurement and after the last: hold
        Fn[t] = Fn[lo_]
    for t in range(hi_, T):
        Fn[t] = Fn[hi_ - 1]
    fl0 = np.where(np.isfinite(Ln).all((1, 2)))[0]
    for t in range(T):
        if not np.isfinite(Ln[t]).all() and len(fl0):
            Ln[t] = Ln[fl0[np.argmin(np.abs(fl0 - t))]]
    # fingers over the whole clip: the same robust smoother (in the hand's frame), awkward sightings weigh little,
    # and the hidden hand's fingers stay nearly still; then any frame still awkward takes the nearest possible pose
    Wf = np.where(seen & fin & ~bad, a.w_seen, np.where(seen, 0.05, 1.0)); Vf = np.where(~seen[:-1] & ~seen[1:], a.vel_fing, 0.0)
    Xs, _ = track(Ln.reshape(T, -1), Wf, a.lam_fing, a.robust_fing, V=Vf); Ln = Xs.reshape(T, 21, 3)
    Jt = np.einsum("tjk,tlk->tjl", Ln, Fn[:, :3, :3]) + Fn[:, None, :3, 3]
    bad2, _ = awkward(Jt, sgn, ref_len); okf = np.where(~bad2 & np.isfinite(Jt).all((1, 2)))[0]
    rep["awkward_after_smoothing_replaced"] = int(bad2.sum())
    if len(okf):
        for t in np.where(bad2)[0]:
            Ln[t] = Ln[okf[np.argmin(np.abs(okf - t))]]
    ch = np.where(np.isfinite(Fn).all((1, 2)) & np.isfinite(Ln).all((1, 2)))[0]
    for t in ch:
        J[wk, t] = Ln[t] @ Fn[t, :3, :3].T + Fn[t, :3, 3]
    rep["lam_used"] = dict(zip(*np.unique(rep["lam_used"], return_counts=True))) if rep["lam_used"] else {}
    rep["lam_used"] = {str(k): int(v) for k, v in rep["lam_used"].items()}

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
