"""A hand the image does not show keeps its fingers and its turn. PROPOSED (the user's design, 8 Dec).

    python pipeline/hand_steady.py <run folder> --clip clip_dynhamr --kp2d kp2d_mediapipe.npz --out clip_dynhamr_st

Why: a per-frame hand model (HaMeR inside Dyn-HaMR, HaWoR) still draws a hand when the hand is behind an object. With
only the forearm and the object's edge to go on it puts the hand at the end of the forearm and guesses the fingers
afresh each frame, so they flip between open and fist (ARCTIC s01, right hand behind the lid, 460 to 474).

Evidence: a hand-frame counts as shown when a MediaPipe hand (kp2d_mediapipe.py, a second detector that does not
see the forearm as a hand) lies within --mp_px of the hand's projected joints (median over joints). On ARCTIC s01
MediaPipe has no hand on 99% of the hand-frames that are truly behind the object, but also on many visible ones, so it
is a weight, not a cut.

Solve, per hand, over each run of frames that have an estimate: the fingers (joints in the hand's own frame) and the
turn (quaternions, one sign) as least-acceleration tracks through the per-frame estimates, weighted --w_shown where the
hand is shown and --w_hidden where it is not; a speed penalty between two not-shown frames holds the fingers and the
turn still there; estimates far from the track (a flip) are weighed down step by step (Cauchy). The wrist's position is
kept as it is unless --pos is given (Dyn-HaMR's prior already smooths it).

The forearm (--arm_masks, the user's rule, 8 Dec: "it has to align with the forearm"): with each arm tracked by SAM 2
(box/components/sam2/arm_masks.py --hand both), a hand-frame is hidden when it is not shown and fewer than --on_arm_max
of its drawn finger joints fall on its own arm's mask (the arm track holds the hand when the hand is in sight; behind an
object it stops at the object's edge). By default every not-shown frame counts (see --on_arm_max). On those frames the forearm's line in the picture is read from the mask's
outline (from where the arm comes into the picture to its far end; the main axis of its pixels where it does not touch the edge), smoothed over the stretch
(robust least acceleration of its angle and end), and becomes a target of the same solve, weight --w_arm:
  turn      the hand's long axis (wrist to middle knuckle) turned the least that brings it within --dev_deg of the plane
            through the camera and that line, pointing on along the arm; its roll stays.
  wrist     where Dyn-HaMR draws it more than --float_px from its own arm's mask (floating off the arm), it is put back
            on the forearm: at most --off_line_px across the line and between --back_len hand lengths short of the mask's
            far end and --fwd_len past it, at its own depth. Elsewhere it stays where Dyn-HaMR put it (moving every
            not-shown wrist cost 10 mm of world error on ARCTIC), and seen frames never move. (Pushing every hidden wrist to the mask's end was tried and was wrong: the true wrist lies about
            110 px short of it on ARCTIC s01, hidden-frame error 34 to 39 mm. Leaving the wrist free let a hidden hand
            float a hand-length off its forearm, s01 469 to 484, which the user caught.)
Out of the picture (with --arm_masks): a hand-frame whose arm mask is at most --out_px and that no detector shows is
taken to be out of the picture: the hand slides sideways at its own depth past the nearest edge and is marked infilled.
Writes --out, the clip with the new joints (MANO parameters dropped: fit_mano_joints.py refits them), plus
hand_steady.json and hand_steady.npz (the evidence, the hidden frames and the forearm lines).
"""
import argparse, json, os, sys
import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from hidden_grasp import hand_frame, runs  # noqa: E402


def track(X, W, lam, c, V=None, iters=6):
    """Least acceleration through targets X (n, d) with weights W, a speed penalty V (n-1,) per frame pair, Cauchy reweighting."""
    n, _ = X.shape
    if n < 3:
        return X.copy()
    D2 = np.zeros((n - 2, n)); k = np.arange(n - 2)
    D2[k, k], D2[k, k + 1], D2[k, k + 2] = 1, -2, 1
    H = lam * D2.T @ D2
    if V is not None:
        D1 = np.zeros((n - 1, n)); k = np.arange(n - 1); D1[k, k], D1[k, k + 1] = -1, 1
        H = H + D1.T @ np.diag(V) @ D1
    w = W.astype(float).copy(); x = X
    for _ in range(iters):
        x = np.linalg.solve(H + np.diag(w) + 1e-9 * np.eye(n), w[:, None] * X)
        r = np.linalg.norm(x - X, axis=1); w = W / (1 + (r / c) ** 2)
    return x


def rot_to(a, b):
    """Smallest rotation taking unit vector a to unit vector b."""
    v = np.cross(a, b); s = np.linalg.norm(v); c = float(a @ b)
    if s < 1e-9:
        return np.eye(3) if c > 0 else Rotation.from_rotvec(np.pi * np.array([0, 0, 1.0])).as_matrix()
    return Rotation.from_rotvec(v / s * np.arctan2(s, c)).as_matrix()


def arm_line(m, wrist_uv, min_px, elong, min_len=60.0, min_cross_deg=30.0):
    """The forearm's line from its mask: (angle, end_uv) or None. Where the arm comes into the picture (its pixels on the
    picture's edge): from there to its far end (the pixels at the 97th percentile of distance from the entry), as
    arm_wrist.py does; this holds on a short stub of forearm, as wide as it is long (ARCTIC s01, left hand, 544 to 581,
    where the main axis of the pixels was refused). Elsewhere: the main axis of the pixels, if at least --arm_elong
    times longer than wide, pointing toward the drawn wrist."""
    vv, uu = np.nonzero(m[::2, ::2])
    if len(uu) * 4 < min_px:
        return None
    P = np.stack([uu, vv], 1).astype(float) * 2; H, W = m.shape
    edge = (P[:, 0] < 6) | (P[:, 0] > W - 7) | (P[:, 1] < 6) | (P[:, 1] > H - 7)
    if edge.sum() >= 5:
        ent = P[edge].mean(0); dd = np.linalg.norm(P - ent, axis=1); far = P[dd >= np.percentile(dd, 97)].mean(0)
        v = far - ent
        if np.linalg.norm(v) < min_len:
            return None
        v /= np.linalg.norm(v); end = ent + np.percentile((P - ent) @ v, 97) * v
        Pe = P[edge]                                                       # the edge the arm comes in through: its inward normal
        sides = [(Pe[:, 0] < 6).sum(), (Pe[:, 0] > W - 7).sum(), (Pe[:, 1] < 6).sum(), (Pe[:, 1] > H - 7).sum()]
        nrm = [np.array([1.0, 0]), np.array([-1.0, 0]), np.array([0, 1.0]), np.array([0, -1.0])][int(np.argmax(sides))]
        if v @ nrm < np.sin(np.radians(min_cross_deg)):                    # running along the edge: a hand lying at the edge, not a forearm
            return None                                                    # (OakInk2 A004, right hand at the bottom, 497 to 542)
        return np.arctan2(v[1], v[0]), end
    cen = P.mean(0); C = np.cov((P - cen).T); w, V = np.linalg.eigh(C)
    if w[0] <= 0 or np.sqrt(w[1] / w[0]) < elong or wrist_uv is None or not np.isfinite(wrist_uv).all():
        return None
    e1 = V[:, 1]; e1 = e1 if (wrist_uv - cen) @ e1 > 0 else -e1
    end = cen + np.percentile((P - cen) @ e1, 97) * e1
    return np.arctan2(e1[1], e1[0]), end


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_dynhamr"); ap.add_argument("--out", default="clip_dynhamr_st")
    ap.add_argument("--kp2d", default="kp2d_mediapipe.npz")
    ap.add_argument("--mp_px", type=float, default=60.0, help="a MediaPipe hand this close (median joint distance, px) shows the hand")
    ap.add_argument("--w_shown", type=float, default=10.0); ap.add_argument("--w_hidden", type=float, default=0.2)
    ap.add_argument("--lam_fing", type=float, default=30.0, help="smoothing on the fingers' acceleration")
    ap.add_argument("--lam_rot", type=float, default=30.0, help="smoothing on the turn's acceleration")
    ap.add_argument("--vel", type=float, default=100.0, help="speed penalty between two not-shown frames (fingers and turn)")
    ap.add_argument("--robust_fing", type=float, default=0.03, help="fingers this far (m, all joints) from the track count half")
    ap.add_argument("--robust_q", type=float, default=0.15, help="a turn this far (quaternion distance, about 17 deg) from the track counts half")
    ap.add_argument("--pos", action="store_true", help="also smooth the wrist's position with the same weights")
    ap.add_argument("--lam_pos", type=float, default=30.0); ap.add_argument("--robust_m", type=float, default=0.03)
    ap.add_argument("--arm_masks", default="", help="arm_masks.py --hand both output: line the hidden hand up with its forearm")
    ap.add_argument("--on_arm_max", type=float, default=1.01, help="also require at most this share of the drawn finger joints on the arm's mask (off by default: on ARCTIC s01 "
                    "Dyn-HaMR draws the hidden hand on the visible forearm, 464 to 470, so the test missed exactly those frames)")
    ap.add_argument("--dev_deg", type=float, default=20.0, help="the hand's long axis kept within this of the forearm's line (deviation at the wrist) [est: true hidden hands "
                    "on ARCTIC s01 lie 13 deg from the line at the median, 16 at p75; anatomical radial/ulnar range roughly 20 to 30]")
    ap.add_argument("--w_arm", type=float, default=10.0, help="weight of the forearm's line on hidden frames (turn and wrist)")
    ap.add_argument("--arm_min_px", type=int, default=1500); ap.add_argument("--arm_elong", type=float, default=2.0, help="the forearm's pixels at least this much longer than wide")
    ap.add_argument("--float_px", type=float, default=50, help="the hidden wrist is moved onto the forearm only when drawn at least this far from its arm's mask")
    ap.add_argument("--off_line_px", type=float, default=25, help="hidden wrist at most this far across the forearm's line [bench, ARCTIC s01 truth: 16 px median]")
    ap.add_argument("--back_len", type=float, default=1.2, help="hidden wrist at most this many hand lengths short of the arm mask's far end (the mask often holds part of the hand) [bench, s01 truth: about 0.6]")
    ap.add_argument("--fwd_len", type=float, default=0.0, help="and at most this many hand lengths past it (0: never past where the forearm disappears; 0 and 0.3 scored the same on ARCTIC)")
    ap.add_argument("--out_px", type=float, default=1500, help="an arm mask this small or smaller, and no detector shows the hand: the hand is out of the picture "
                    "[bench, ARCTIC s01: 35 flagged, 25 truly out, none truly in view]")
    ap.add_argument("--out_margin_px", type=float, default=20, help="out of the picture: this far past the edge")
    ap.add_argument("--lam_line", type=float, default=30.0, help="smoothing of the forearm's line over a hidden stretch (angle and end)")
    a = ap.parse_args(); R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); J = c["hand_joints"].copy(); T = J.shape[1]
    src = c.get("hand_source", np.where(np.isfinite(J).all((2, 3)), 3, 0))
    K = np.asarray(c["cam_K"]); Tcw = np.linalg.inv(c["cam_T_world_cam"])
    kp = np.load(os.path.join(R, a.kp2d)); dk, ds = kp["det_kp"], kp["det_score"]
    W_, H_ = (int(v) for v in meta["image_size"])
    shown = np.zeros((2, T), bool); mpd = np.full((2, T), np.inf)
    AM = None
    if a.arm_masks:
        import cv2
        AM = np.load(os.path.join(R, a.arm_masks), allow_pickle=True)["masks"]
        if AM.ndim == 3:
            raise SystemExit("--arm_masks needs both arms (arm_masks.py --hand both)")
    on_arm = np.full((2, T), np.nan); wuv = np.full((2, T, 2), np.nan)
    for h in range(2):
        for t in range(min(T, len(dk))):
            if not np.isfinite(J[h, t]).all() or src[h, t] < 1:            # (frames Dyn-HaMR itself infilled are never shown, but can be hidden)
                continue
            q = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
            if (q[:, 2] <= 0).any():
                continue
            uv = q[:, :2] / q[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]; wuv[h, t] = uv[0]
            if AM is not None and t < AM.shape[1]:
                inn = (uv[1:, 0] >= 0) & (uv[1:, 0] < W_) & (uv[1:, 1] >= 0) & (uv[1:, 1] < H_)
                if inn.sum() >= 5:
                    md = cv2.dilate(AM[h, t].astype(np.uint8), np.ones((9, 9), np.uint8)) > 0; pq = uv[1:][inn].astype(int)
                    on_arm[h, t] = md[pq[:, 1], pq[:, 0]].mean()
            for s in range(dk.shape[1]):
                if ds[t, s] > 0 and np.isfinite(dk[t, s]).all():
                    p = dk[t, s] * ([W_, H_] if dk[t, s].max() <= 1.5 else 1.0)
                    mpd[h, t] = min(mpd[h, t], float(np.median(np.linalg.norm(p - uv, axis=1))))
            shown[h, t] = mpd[h, t] < a.mp_px and src[h, t] >= 2
    hidden = ~shown & np.isfinite(J).all((2, 3)) & (src >= 1)              # Dyn-HaMR's own infilled frames too (s01 left hand 544 to 581)
    if a.on_arm_max <= 1:
        hidden &= np.isfinite(on_arm) & (on_arm < a.on_arm_max)
    LA = np.full((2, T), np.nan); LE = np.full((2, T, 2), np.nan)            # forearm line per hidden frame: angle, end (px)
    if AM is not None:
        for h in range(2):
            for t in np.where(hidden[h])[0]:
                r = arm_line(AM[h, t], wuv[h, t], a.arm_min_px, a.arm_elong)
                if r is not None:
                    LA[h, t], LE[h, t] = r
    Kinv = np.linalg.inv(K)
    rep = dict(hands={})
    for h in range(2):
        have = np.isfinite(J[h]).all((1, 2)); F = hand_frame(J[h])
        L = np.einsum("tjk,tkl->tjl", J[h] - F[:, None, :3, 3], F[:, :3, :3])
        moved_f, moved_r = [], []; clamped = 0; attached_all = 0
        for s, e in runs(have):
            n = e - s; sh = shown[h, s:e]
            W = np.where(sh, a.w_shown, a.w_hidden); V = np.where(~sh[:-1] & ~sh[1:], a.vel, 0.0)
            Ls = track(L[s:e].reshape(n, -1), W, a.lam_fing, a.robust_fing, V).reshape(n, 21, 3)
            Q = Rotation.from_matrix(F[s:e, :3, :3]).as_quat()
            for t in range(1, n):
                if Q[t] @ Q[t - 1] < 0:
                    Q[t] = -Q[t]
            Qs = track(Q, W, a.lam_rot, a.robust_q, V); Qs /= np.linalg.norm(Qs, axis=1, keepdims=True)
            Rs = Rotation.from_quat(Qs).as_matrix()
            P = F[s:e, :3, 3]
            if a.pos:
                P = track(P, W, a.lam_pos, a.robust_m, V)
            hl = np.isfinite(LA[h, s:e])
            if hl.any():                                                   # the forearm's line on hidden frames: smooth it, then targets
                for s2, e2 in runs(hl):
                    ang = np.unwrap(LA[h, s + s2:s + e2]); end = LE[h, s + s2:s + e2]
                    ang = track(ang[:, None], np.ones(e2 - s2), a.lam_line, 0.2)[:, 0]; end = track(end, np.ones(e2 - s2), a.lam_line, 30.0)
                    LA[h, s + s2:s + e2], LE[h, s + s2:s + e2] = ang, end
                QT = Qs.copy(); PT = P.copy(); attached = 0
                def pj(x):
                    return (K @ x)[:2] / x[2]
                for i in np.where(hl)[0]:
                    t = s + i; Rcw, tcw = Tcw[t, :3, :3], Tcw[t, :3, 3]
                    Rc = Rcw @ Rs[i]; pc = Rcw @ P[i] + tcw; u = np.array([np.cos(LA[h, t]), np.sin(LA[h, t])]); e_ = LE[h, t]
                    nn_ = np.array([-u[1], u[0]]); Lpx = np.linalg.norm(pj(Rcw @ (F[t, :3, 3] + 0.18 * F[t, :3, 0]) + tcw) - pj(Rcw @ F[t, :3, 3] + tcw)) if np.isfinite(F[t]).all() else 150.0
                    w2 = pj(pc); al = float((w2 - e_) @ u); pe = float((w2 - e_) @ nn_)      # the wrist kept on the forearm: near the line, near its end
                    al2 = np.clip(al, -a.back_len * Lpx, a.fwd_len * Lpx); pe2 = np.clip(pe, -a.off_line_px, a.off_line_px)
                    floating = True
                    if AM is not None and t < AM.shape[1]:                  # only a hand drawn off its own arm is moved (the user's frame: the left hand
                        vv_, uu_ = np.nonzero(AM[h, t][::4, ::4])          # floating on the box, s01 544 to 581); moving every not-shown wrist cost
                        floating = (not len(uu_)) or np.hypot(uu_ * 4 - w2[0], vv_ * 4 - w2[1]).min() > a.float_px   # 10 mm world error on ARCTIC
                    if floating and (al2 != al or pe2 != pe):
                        pc = pc[2] * (Kinv @ np.r_[e_ + al2 * u + pe2 * nn_, 1]); PT[i] = Rcw.T @ (pc - tcw); attached += 1
                    r1 = Kinv @ np.r_[e_, 1]; r2 = Kinv @ np.r_[e_ + 50 * u, 1]; nrm = np.cross(r1, r2); nrm /= np.linalg.norm(nrm)
                    xc = Rc[:, 0]; d = xc - (xc @ nrm) * nrm
                    if np.linalg.norm(d) < 0.2:
                        d = (r2 - r1) - ((r2 - r1) @ nrm) * nrm
                    d /= np.linalg.norm(d)
                    if (pj(pc + 0.05 * d) - pj(pc)) @ u < 0:
                        d = -d
                    phi = np.arccos(np.clip(xc @ d, -1, 1)); lim = np.radians(a.dev_deg)
                    if phi > lim:                                          # turn toward the line until within the wrist's deviation
                        ax = np.cross(xc, d); ax /= np.linalg.norm(ax) + 1e-12
                        Rc2 = Rotation.from_rotvec(ax * (phi - lim)).as_matrix() @ Rc
                        QT[i] = Rotation.from_matrix(Rcw.T @ Rc2).as_quat(); clamped += 1
                for i in range(1, n):
                    if QT[i] @ QT[i - 1] < 0:
                        QT[i] = -QT[i]
                W2 = np.where(hl, a.w_arm, W); V2 = np.where(hl[:-1] | hl[1:], 0.0, V)   # along the forearm the hand moves with the arm
                Qs = track(QT, W2, a.lam_rot, a.robust_q, V2); Qs /= np.linalg.norm(Qs, axis=1, keepdims=True); Rs = Rotation.from_quat(Qs).as_matrix()
                WP2 = np.where(hl, a.w_arm, 1e4)                           # the wrist moves only where it is hidden; seen frames stay put
                P = track(PT, WP2, a.lam_pos, 1e3, V2); attached_all += attached   # (smoothing them too cost 20 mm in the camera frame on ARCTIC)
            Jn = np.einsum("tjk,tlk->tjl", Ls, Rs) + P[:, None]
            moved_f.append(np.linalg.norm(Jn - J[h, s:e], axis=2).mean(1)); J[h, s:e] = Jn
            moved_r.append(np.degrees([np.linalg.norm((Rotation.from_matrix(F[s + i, :3, :3]).inv() * Rotation.from_matrix(Rs[i])).as_rotvec()) for i in range(n)]))
        mf = np.concatenate(moved_f) if moved_f else np.zeros(0); mr = np.concatenate(moved_r) if moved_r else np.zeros(0)
        sh_ = shown[h][have]
        rep["hands"][["left", "right"][h]] = dict(frames=int(have.sum()), shown=int(shown[h].sum()),
                                                  joints_moved_mm=dict(shown=[round(float(np.median(mf[sh_])) * 1000, 1), round(float(np.percentile(mf[sh_], 90)) * 1000, 1)] if sh_.any() else [],
                                                                       not_shown=[round(float(np.median(mf[~sh_])) * 1000, 1), round(float(np.percentile(mf[~sh_], 90)) * 1000, 1)] if (~sh_).any() else []),
                                                  turn_moved_deg_p90=round(float(np.percentile(mr, 90)), 1) if len(mr) else None,
                                                  hidden=int(hidden[h].sum()), forearm_line=int(np.isfinite(LA[h]).sum()), turned_to_forearm=clamped, wrist_moved_onto_forearm=attached_all)
    # no forearm in the picture and no detector shows the hand: the hand is out of the picture (the user's rule, 8 Dec:
    # "when the forearm is out of frame then you know the hand is out of frame"). Slide it sideways at its own depth,
    # in the camera's frame, past the picture's nearest edge; the shift is held over +-3 frames so it does not flicker.
    outv = np.zeros((2, T), bool); src = np.array(src).copy()
    if AM is not None:
        area = np.zeros((2, T)); n_ = min(T, AM.shape[1]); area[:, :n_] = (AM[:, :n_, ::4, ::4]).reshape(2, n_, -1).sum(2) * 16
        outv = ~shown & (area <= a.out_px) & np.isfinite(J).all((2, 3))
        for h in range(2):
            sh_c = np.zeros((T, 3))
            for t in np.where(outv[h])[0]:
                Rcw, tcw = Tcw[t, :3, :3], Tcw[t, :3, 3]; q = J[h, t] @ Rcw.T + tcw
                if (q[:, 2] <= 0.02).any():
                    continue
                uv = q[:, :2] / q[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
                c0 = uv.mean(0); dists = [c0[0], W_ - c0[0], c0[1], H_ - c0[1]]; k_ = int(np.argmin(dists))
                need = {0: uv[:, 0].max() + a.out_margin_px, 1: W_ - uv[:, 0].min() + a.out_margin_px,
                        2: uv[:, 1].max() + a.out_margin_px, 3: H_ - uv[:, 1].min() + a.out_margin_px}[k_]
                if need <= 0:
                    continue
                dpx = np.array([[-need, 0], [need, 0], [0, -need], [0, need]][k_], float)
                z = float(np.median(q[:, 2])); sh_c[t, :2] = dpx * z / np.array([K[0, 0], K[1, 1]])   # pixels to metres at the hand's depth
            for t in np.where(outv[h])[0]:
                w_ = [u for u in range(max(0, t - 3), min(T, t + 4)) if outv[h, u]]
                k_ = max(w_, key=lambda u: np.linalg.norm(sh_c[u]))
                Rcw, tcw = Tcw[t, :3, :3], Tcw[t, :3, 3]
                J[h, t] = J[h, t] + Rcw.T @ sh_c[k_]
                src[h, t] = min(int(src[h, t]), clipdata.SOURCE_INFILLED)
            rep["hands"][["left", "right"][h]]["out_of_picture"] = int(outv[h].sum())
    oc = dict(c); oc["hand_joints"] = J; oc["hand_source"] = src.astype(np.asarray(c["hand_source"]).dtype) if "hand_source" in c else src
    if "hand_observed" in c:
        oc["hand_observed"] = src >= clipdata.OBSERVED_FROM
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k != "hand_joints" and k in oc:
            oc.pop(k)
    meta = dict(meta); meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in oc}
    meta["fields"]["hand_joints"] = dict(meta["fields"].get("hand_joints", {}), hand_steady="hand_steady.py: fingers and turn held where no second detector shows the hand")
    out = os.path.join(R, a.out); clipdata.save(out, meta, oc)
    for f in ("stage5_labels.npz", "check_det_boxes.npz"):
        if os.path.exists(os.path.join(R, a.clip, f)):
            import shutil; shutil.copy(os.path.join(R, a.clip, f), os.path.join(out, f))
    np.savez_compressed(os.path.join(out, "hand_steady.npz"), shown=shown, mp_px=mpd, hidden=hidden, on_arm=on_arm, line_angle=LA, line_end=LE, out_of_picture=outv)
    json.dump(dict(rep, args=vars(a)), open(os.path.join(out, "hand_steady.json"), "w"), indent=1)
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
