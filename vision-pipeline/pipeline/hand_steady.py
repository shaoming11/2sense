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
object it stops at the object's edge). By default every not-shown frame counts (see --on_arm_max). On those frames the
forearm's axis in the picture is read from the mask: its skeleton from where the arm comes into the picture (--axis; cuts
parallel to that edge for a stub the skeleton refuses, --stub_axis), started at the end far from Dyn-HaMR's wrist (--toward).
Only a forearm gets an axis (the user, 8 Dec: "the new axis is still wrong"; analysis/forearm_axis_truth.py): Dyn-HaMR's
wrist must be inside the picture (--wrist_in_px), the piece with the hand's own mask cut out (--hand_masks) must reach
--forearm_reach px into the picture, and where some piece touches the picture's edge only such pieces count (--enter_edge);
one piece per frame is chosen over the whole stretch (--pieces, --piece_switch, contact from --h23). The axis is smoothed
over the stretch (robust least acceleration of its angle and end), and becomes a target of the same solve, weight --w_arm:
  turn      the hand's long axis (wrist to middle knuckle) turned the least that brings it within --dev_deg of the plane
            through the camera and that line, pointing on along the arm; its roll stays.
  wrist     where Dyn-HaMR draws it more than --float_px from its own arm's mask (floating off the arm), it is put back
            on the forearm: at most --off_line_px across the line and between --back_len hand lengths short of the mask's
            far end and --fwd_len past it, at its own depth. Elsewhere it stays where Dyn-HaMR put it (moving every
            not-shown wrist cost 10 mm of world error on ARCTIC), and seen frames never move. (Pushing every hidden wrist to the mask's end was tried and was wrong: the true wrist lies about
            110 px short of it on ARCTIC s01, hidden-frame error 34 to 39 mm. Leaving the wrist free let a hidden hand
            float a hand-length off its forearm, s01 469 to 484, which the user caught.)
  snap      (--hard_snap 1, off by default: the user's choice after seeing its cost) after the solve a hidden wrist still
            more than --float_px off its arm is moved onto the axis, so no hidden hand floats; it costs smoothness.
Size (--fit_wrist, the user's rule, 8 Dec: "scale so the hand wrist fits the outline of the forearms"): a not-shown hand's depth
drifts, so it is drawn the wrong size. It is moved along the ray through its wrist (its place in the picture stays) until its
wrist is as wide as the arm's outline within --wrist_win px of it. The forearm's width in the hand's own scale is the median,
over the clip's shown frames, of that outline width times the wrist's depth over the focal length. Where the width cannot be
read or is more than --wrist_agree from the depth carried across from the shown frames on either side, the carried depth is
the target; only a hand at least --wrist_off from the target is rescaled, and the change is smoothed over time.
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


def centre_axis(m, ang, end, step=8.0, widen=1.5, iters=2):
    """Re-centre a rough forearm line on the arm (the user's point, 8 Dec: the axis must run down the middle of the forearm
    even when the arm enters at a corner or the mask holds part of the hand). Cut the mask across the rough direction every
    --step px from where it starts, take the midpoint of each cut (the run of mask pixels nearest the rough line), stop where
    the cut gets --widen times wider than the forearm's median (the hand starts), and fit a line through the midpoints
    (least squares, then again without the worst fifth). The end stays the furthest midpoint. -> (angle, end) or None."""
    vv, uu = np.nonzero(m)
    if len(uu) < 50:
        return None
    P = np.stack([uu, vv], 1).astype(float)
    for _ in range(iters):
        u = np.array([np.cos(ang), np.sin(ang)]); nn_ = np.array([-u[1], u[0]])
        al = (P - end) @ u; pe = (P - end) @ nn_
        lo = al.min(); mids, widths = [], []
        for c in np.arange(lo + step / 2, 0 + 1e-6, step):
            sel = np.abs(al - c) < step / 2
            if sel.sum() < 4:
                continue
            x = np.sort(pe[sel]); gaps = np.where(np.diff(x) > 3)[0]          # runs of mask across the cut; keep the one nearest the line
            runs_ = np.split(x, gaps + 1); r_ = min(runs_, key=lambda r: abs(r.mean()))
            mids.append(end + c * u + 0.5 * (r_[0] + r_[-1]) * nn_); widths.append(r_[-1] - r_[0])
        if len(mids) < 4:
            return None
        mids = np.array(mids); widths = np.array(widths)
        wmed = np.median(widths[: max(3, len(widths) * 2 // 3)])
        keep = np.ones(len(mids), bool)
        big = np.where(widths > widen * wmed)[0]
        big = big[big > len(mids) // 3]
        if len(big):
            keep[big[0]:] = False                                          # the hand starts: the forearm ends here
        M = mids[keep]
        if len(M) < 4:
            return None
        for _k in range(2):
            c0 = M.mean(0); _, _, Vt = np.linalg.svd(M - c0); d = Vt[0]
            if d @ u < 0:
                d = -d
            res = np.abs((M - c0) @ np.array([-d[1], d[0]]))
            if _k == 0 and len(M) >= 8:
                M = M[res <= np.percentile(res, 80)]
        ang = float(np.arctan2(d[1], d[0])); far_ = M[np.argmax((M - c0) @ d)]
        end = c0 + ((far_ - c0) @ d) * d
    return ang, end


def thin(m):
    """Zhang-Suen thinning (the skeleton of a binary mask), vectorised."""
    I = np.pad(m.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            P2, P3, P4, P5 = I[:-2, 1:-1], I[:-2, 2:], I[1:-1, 2:], I[2:, 2:]
            P6, P7, P8, P9 = I[2:, 1:-1], I[2:, :-2], I[1:-1, :-2], I[:-2, :-2]
            nb = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(x.astype(int) for x in nb)
            A = sum(((nb[k] == 0) & (nb[(k + 1) % 8] == 1)).astype(int) for k in range(8))
            c = (P2 * P4 * P6 == 0) & (P4 * P6 * P8 == 0) if step == 0 else (P2 * P4 * P8 == 0) & (P2 * P6 * P8 == 0)
            rm = (I[1:-1, 1:-1] == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            if rm.any():
                I[1:-1, 1:-1][rm] = 0; changed = True
        if not changed:
            return I[1:-1, 1:-1] > 0


def skeleton_axis(m, edge_px=6, min_elong=2.5, min_cross_deg=30.0, toward=None):
    """The forearm's axis down its middle (the user's point, 8 Dec), with no starting direction needed: the skeleton of the
    arm mask (its medial line), the path along it from where the arm enters the picture (else its widest point) to the
    furthest tip, and on that path the half-width (distance to the outline). The forearm is the stretch before the path
    narrows to the wrist (half-width under 0.7 of the forearm's median, past the first third); the axis is the line fitted
    through those path points (the first tenth, bent by the picture's edge, left out); the end is the wrist, the
    narrowest point there. -> (angle, end, width_px) or None."""
    import cv2 as _cv, heapq
    if m.sum() < 200:
        return None
    f = 2                                                                  # on a half-size mask (speed), back to full pixels after
    ms = _cv.resize(m.astype(np.uint8), (m.shape[1] // f, m.shape[0] // f), interpolation=_cv.INTER_NEAREST)
    sk = thin(ms); D = _cv.distanceTransform(ms * 255, _cv.DIST_L2, 5)
    m = ms
    ys, xs = np.nonzero(sk)
    if len(xs) < 10:
        return None
    H, W = m.shape; idx = {(y, x): i for i, (y, x) in enumerate(zip(ys, xs))}
    bd = np.minimum.reduce([xs, W - 1 - xs, ys, H - 1 - ys]).astype(float)
    start = int(np.argmin(bd)) if bd.min() <= edge_px + D[ys, xs].max() else int(np.argmax(D[ys, xs]))
    if toward is not None and np.isfinite(toward).all() and bd.min() <= edge_px + D[ys, xs].max():
        cand = np.where(bd <= D[ys, xs] + edge_px)[0]                      # an arm that touches the picture's edge at both ends (the hand lies at an
        if len(cand) > 1:                                                  # edge too): it comes in at the end far from the hand, so the axis never
            tw = np.asarray(toward, float) / f                             # points from hand to elbow (s01 left 95, 540: 180 deg off, then smeared
            start = int(cand[np.argmax(np.hypot(xs[cand] - tw[0], ys[cand] - tw[1]))])   # over the next frames by the line's smoothing)
    dist = np.full(len(xs), np.inf); prev = np.full(len(xs), -1); dist[start] = 0; pq = [(0.0, start)]
    while pq:                                                              # shortest paths along the skeleton from the entry
        d0, i = heapq.heappop(pq)
        if d0 > dist[i]:
            continue
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                j = idx.get((ys[i] + dy, xs[i] + dx))
                if j is not None and j != i:
                    nd = d0 + (1.414 if dy and dx else 1.0)
                    if nd < dist[j]:
                        dist[j] = nd; prev[j] = i; heapq.heappush(pq, (nd, j))
    fin = np.isfinite(dist)
    tip = int(np.argmax(np.where(fin, dist, -1)))
    path = []; i = tip
    while i >= 0:
        path.append(i); i = prev[i]
    path = path[::-1]
    if len(path) < 15:
        return None
    Pp = np.stack([xs[path], ys[path]], 1).astype(float); r = D[ys[path], xs[path]]
    n = len(path); s0 = max(1, n // 10)
    rmed = np.median(r[s0: max(s0 + 3, n // 2)])
    if n < min_elong * 2 * rmed:                                           # a scrap of hand or a strip, not a forearm: no axis
        return None
    narrow = [k for k in range(n // 3, n) if r[k] < 0.7 * rmed]
    stop = narrow[0] if narrow else n
    seg = Pp[s0:stop]
    if len(seg) < 8:
        seg = Pp[:stop] if stop >= 8 else Pp
    c0 = seg.mean(0); _, _, Vt = np.linalg.svd(seg - c0); d = Vt[0]
    if (Pp[-1] - Pp[0]) @ d < 0:
        d = -d
    lo_, hi_ = int(0.35 * n), max(int(0.35 * n) + 1, int(0.95 * n))       # the wrist: the narrowest point in the middle stretch (a visible
    k = lo_ + int(np.argmin(r[lo_:hi_]))                                   # hand widens after it, so the end never runs into the fingers)
    end = c0 + ((Pp[k] - c0) @ d) * d
    st_ = Pp[0]; Hs, Ws = m.shape                                          # running along the picture's edge it enters through: not a forearm
    if min(st_[0], Ws - 1 - st_[0], st_[1], Hs - 1 - st_[1]) <= edge_px:
        side = int(np.argmin([st_[0], Ws - 1 - st_[0], st_[1], Hs - 1 - st_[1]]))
        nrm = [np.array([1.0, 0]), np.array([-1.0, 0]), np.array([0, 1.0]), np.array([0, -1.0])][side]
        if d @ nrm < np.sin(np.radians(min_cross_deg)):
            return None
    return float(np.arctan2(d[1], d[0])), end * f, float(2 * r[min(k, n - 1)]) * f


def chord_axis(m, step=4, tol=(0.8, 1.25), min_slices=5, toward=None):
    """The forearm's axis where it comes in through the picture's edge, right for a short stub too (ARCTIC s01 left hand,
    540 to 582: a stub as wide as it is long, where the skeleton runs corner to corner). Cut the piece with lines parallel
    to the edge it enters through: the midpoints of parallel cuts across a straight band lie on the band's centre line
    whatever its slant. Cuts that touch another edge of the picture, or are narrower or wider than the forearm's median
    cut (the object hides part of it, or the hand starts), are left out; a line is fitted through the rest.
    -> (angle, end, width_px) or None when the piece does not come in through an edge or too few cuts are whole."""
    H, W = m.shape
    cnt = [int(m[:, :3].sum()), int(m[:, -3:].sum()), int(m[:3, :].sum()), int(m[-3:, :].sum())]   # left, right, top, bottom
    side = int(np.argmax(cnt))
    if cnt[side] < 30:
        return None
    if toward is not None and np.isfinite(toward).all():                   # touching two edges: it comes in through the one far from the hand
        dist = [toward[0], W - 1 - toward[0], toward[1], H - 1 - toward[1]]
        ok_s = [k for k in range(4) if cnt[k] >= 30]
        side = max(ok_s, key=lambda k: dist[k])
    A = [m.T, m.T[::-1], m, m[::-1]][side]                                 # row 0 is the entry edge, rows go into the picture
    nr, nc = A.shape; mids, wid, clip = [], [], []
    for r in range(step // 2, nr, step):
        xs = np.nonzero(A[r])[0]
        if len(xs) < 4:
            if mids:
                break
            continue
        run = max(np.split(xs, np.where(np.diff(xs) > 2)[0] + 1), key=len)
        mids.append((0.5 * (run[0] + run[-1]), r)); wid.append(run[-1] - run[0] + 1); clip.append(run[0] <= 1 or run[-1] >= nc - 2)
    if len(mids) < min_slices:
        return None
    mids = np.array(mids, float); wid = np.array(wid, float); free = ~np.array(clip)
    if free.sum() < min_slices:
        return None
    wmed = np.median(wid[free][: max(min_slices, int(free.sum()) // 2)])
    ok = free & (wid >= tol[0] * wmed) & (wid <= tol[1] * wmed)
    first = int(np.argmax(ok)) if ok.any() else 0; miss = 0; last = first
    for k in range(first, len(ok)):                                        # the forearm: whole cuts from the edge inward, until three in a row are not
        if ok[k]:
            last = k; miss = 0
        else:
            miss += 1
            if miss >= 3:
                break
    keep = ok.copy(); keep[last + 1:] = False
    if keep.sum() < min_slices:
        return None
    M = mids[keep]; c0 = M.mean(0); _, _, Vt = np.linalg.svd(M - c0); d = Vt[0]
    if d[1] < 0:
        d = -d                                                             # into the picture
    if d[1] < 0.2:
        return None                                                        # running along the entry edge: not a line through parallel cuts
    vv, uu = np.nonzero(A[::2, ::2]); P = np.stack([uu * 2.0, vv * 2.0], 1)
    endA = c0 + float(((P - c0) @ d).max()) * d
    def back(pt):                                                          # from the turned mask to picture coordinates (x, y)
        x, y = pt
        return [np.array([y, x]), np.array([W - 1 - y, x]), np.array([x, y]), np.array([x, H - 1 - y])][side]
    e0, e1 = back(endA), back(endA - 50 * d); dv = e0 - e1
    return float(np.arctan2(dv[1], dv[0])), e0, float(wmed * d[1])


def outline_width(m, w, d, win):
    """The arm outline's width near the wrist, px, whatever its direction: twice the largest circle that fits inside the mask,
    centred within --wrist_win px of the wrist w and not ahead of it along the hand's direction d (so the palm is left out).
    nan when too little of the mask is there."""
    import cv2 as _cv
    x0, x1 = int(max(0, w[0] - win)), int(min(m.shape[1], w[0] + win + 1)); y0, y1 = int(max(0, w[1] - win)), int(min(m.shape[0], w[1] + win + 1))
    if x1 <= x0 or y1 <= y0:
        return np.nan
    D = _cv.distanceTransform(m.astype(np.uint8), _cv.DIST_L2, 5)
    yy, xx = np.mgrid[y0:y1, x0:x1]; rel = np.stack([xx - w[0], yy - w[1]], -1)
    sel = (np.hypot(rel[..., 0], rel[..., 1]) <= win) & (rel @ d <= 5) & m[y0:y1, x0:x1]
    if sel.sum() < 20:
        return np.nan
    return 2.0 * float(D[y0:y1, x0:x1][sel].max())


def arm_width(m, ang, end, near=10.0, far=70.0):
    """The forearm's diameter on screen at its visible end: the spread of its mask across the axis, between --near and
    --far px back from the end (5th to 95th percentile). The wrist is about this wide."""
    vv, uu = np.nonzero(m[::2, ::2]); P = np.stack([uu, vv], 1).astype(float) * 2
    u = np.array([np.cos(ang), np.sin(ang)]); nn_ = np.array([-u[1], u[0]]); rel = P - end
    al = rel @ u; sel = (al <= -near) & (al >= -far)
    if sel.sum() < 30:
        return np.nan
    pe = rel[sel] @ nn_
    return float(np.percentile(pe, 95) - np.percentile(pe, 5))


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
    ap.add_argument("--max_turn_deg", type=float, default=90.0, help="a forearm axis more than this far, in the picture, from where the hand itself points is not used on that frame")
    ap.add_argument("--w_arm", type=float, default=10.0, help="weight of the forearm's line on hidden frames (turn and wrist)")
    ap.add_argument("--arm_min_px", type=int, default=1500); ap.add_argument("--arm_elong", type=float, default=2.0, help="the forearm's pixels at least this much longer than wide")
    ap.add_argument("--float_back_len", type=float, default=0.6, help="a floating wrist goes at most this many hand lengths short of where the forearm disappears [bench, s01 truth: about 0.6]")
    ap.add_argument("--h23", default="", help="hands23.npz: contact (held or used) per hand; bridged across hidden gaps of up to --bridge frames")
    ap.add_argument("--bridge", type=int, default=45)
    ap.add_argument("--axis", default="skeleton", choices=["chords", "skeleton", "slices", "edge"], help="the forearm's axis: down the mask's skeleton (default; ARCTIC truth: true wrist "
                    "14.7 px off it at the median, 27 at p75), slice midpoints, or edge entry to far point (18.7, 45)")
    ap.add_argument("--stub_axis", default="chords", choices=["chords", "edge"], help="where the skeleton refuses a piece (a stub as wide as it is long): cuts parallel to "
                    "the edge it comes in through, or the old line from the edge entry to the far point")
    ap.add_argument("--toward", type=int, default=1, help="1: an arm touching the picture's edge twice comes in at the end far from Dyn-HaMR's wrist")
    ap.add_argument("--pieces", type=int, default=1, help="1: each separate piece of the arm mask (forearm stub, a thumb past an object's edge) is a candidate forearm; "
                    "the one whose hand is a plausible size and stays with the hand's last sighting (strongly when it is holding) wins (the user's rule)")
    ap.add_argument("--piece_min_px", type=int, default=300)
    ap.add_argument("--enter_edge", type=int, default=1, help="1: where some piece of the arm mask touches the picture's edge, only such pieces can be the forearm")
    ap.add_argument("--hand_masks", default="", help="hand_masks_sam2.npz: the hand's own mask is cut out of its arm's mask (the arm mask is prompted on the hand too), so the "
                    "forearm test and the axis see the forearm alone")
    ap.add_argument("--forearm_reach", type=float, default=60.0, help="a piece is a forearm only if, with the hand cut out, it reaches this far into the picture from the nearest "
                    "edge (px at 840 wide, scaled to the picture). Thinner than that it is a strip of hand or wrist at the edge and gets no axis "
                    "[bench, 3 ARCTIC clips against the true elbow-to-wrist line: see analysis/forearm_axis_truth.py]")
    ap.add_argument("--wrist_in_px", type=float, default=0.0, help="and only if Dyn-HaMR's wrist is at least this far inside the picture: a wrist outside it has no forearm in view")
    ap.add_argument("--cut_hand", type=int, default=0, help="1: fit the axis to the arm mask with the hand cut out; 0: to the whole piece (0: the angle off the true "
                    "forearm is 3.1 deg at the median against 6.6, 3 ARCTIC clips [bench]; the cut is still used for the forearm test)")
    ap.add_argument("--place_from_outline", type=int, default=0, help="1: a hidden hand drawn off its forearm or across it is redrawn from the forearm's outline (the user's rule). Off: on 3 ARCTIC clips the frames it fired on were mostly visible hands MediaPipe missed (77 of 124), and error there went 177 to 463 mm")
    ap.add_argument("--place_deg", type=float, default=30.0, help="a hidden hand pointing this far off the outline's axis on screen counts as drawn across it")
    ap.add_argument("--wrist_share", type=float, default=0.75, help="wrist width as a share of the palm's knuckle width (index to little finger) [est]")
    ap.add_argument("--hard_snap", type=int, default=0, help="1: after all smoothing, a hidden wrist still off its arm is moved onto the forearm. Off (the user's choice, "
                    "8 Dec, after seeing its cost): no hidden hand floated with it, but acceleration error rose 9.7 to 12.0 mm/frame^2 on 3 ARCTIC clips; "
                    "without it 22 hidden hand-frames stay more than --float_px off their arm [bench]")
    ap.add_argument("--lam_snap", type=float, default=0.0, help="smoothing of that move over time. Off: on 3 ARCTIC clips it cut the snap's jitter (acceleration error 13.0 to "
                    "9.9 mm/frame^2) only by letting 18 of the 22 floating hand-frames float again, and with the snapped frames held fixed 22 still floated "
                    "and world error rose 5 mm [bench]")
    ap.add_argument("--piece_switch", type=float, default=1.0, help="cost of the chosen piece's end jumping 200 px between two frames (the choice is made over a whole hidden "
                    "stretch, so it does not flip frame to frame); 0: each frame on its own")
    ap.add_argument("--w_float", type=float, default=10.0, help="weight of a floating wrist's place on the forearm (300 left 20 floating hand-frames on s01 instead of 26 but cost 2.5 mm of world error on seen hands)")
    ap.add_argument("--fit_wrist", type=int, default=1, help="1: a not-shown hand is moved along its wrist's ray (its place in the picture kept) until its wrist is as wide as "
                    "the forearm's outline there (the user's rule, 8 Dec: 'scale so the hand wrist fits the outline of the forearms'). The outline's width in "
                    "the hand's own scale is measured on the same clip's shown frames")
    ap.add_argument("--wrist_win", type=float, default=80.0, help="the outline's width is read within this of the wrist (px at 840 wide; 40 left a quarter of truly hidden "
                    "hand-frames over 57%% off, 80: 9%% [bench, 3 ARCTIC clips])")
    ap.add_argument("--wrist_agree", type=float, default=0.30, help="the width's depth is used when within this (log ratio) of the depth carried across from the shown frames "
                    "on either side; else the carried depth")
    ap.add_argument("--wrist_off", type=float, default=0.10, help="only a hand whose depth is at least this far (log ratio) from that target is rescaled: where Dyn-HaMR's "
                    "size already fits, the width only adds noise (hidden frames with an axis: 3%% / 7%% as it is, 5%% / 10%% if always refitted [bench])")
    ap.add_argument("--lam_scale", type=float, default=10.0, help="smoothing of the rescaling over time (shown frames stay as they are)")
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
    HM = np.load(os.path.join(R, a.hand_masks))["masks"] if a.hand_masks and os.path.exists(os.path.join(R, a.hand_masks)) else None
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
    LX = np.zeros((2, T), bool); LW = np.full((2, T), np.nan)              # LW: the forearm's width at its end, px                                            # the line runs along the picture's edge (may be a hand lying there)
    held = np.zeros((2, T), bool)                                          # contact: Hands23 held/used, bridged across gaps where it saw no hand
    if a.h23 and os.path.exists(os.path.join(R, a.h23)):
        from contact_segments import h23_tracks
        con, _ = h23_tracks(os.path.join(R, a.h23), T, kinds={"held", "used"})
        for h in range(2):
            held[h] = con[h] == 1
            for s0, e0 in runs(con[h] == -1):
                if e0 - s0 <= a.bridge and s0 > 0 and e0 < T and con[h, s0 - 1] == 1 and con[h, e0] == 1:
                    held[h, s0:e0] = True
    PIECE = {}                                                             # (h, t) -> the chosen piece's mask
    piece_rep = dict(frames_with_pieces=0, chose_not_largest=0, wrist_outside_picture=0, no_forearm_in_picture=0)
    wrist_in = np.full((2, T), -np.inf)                                    # Dyn-HaMR's wrist: px inside the picture (negative: outside)
    ok_ = np.isfinite(wuv).all(2)
    wrist_in[ok_] = np.minimum.reduce([wuv[..., 0], W_ - 1 - wuv[..., 0], wuv[..., 1], H_ - 1 - wuv[..., 1]])[ok_]
    if AM is not None:
        import cv2 as _cv
        yy_, xx_ = np.mgrid[0:AM.shape[2], 0:AM.shape[3]]
        bdist = np.minimum.reduce([xx_, AM.shape[3] - 1 - xx_, yy_, AM.shape[2] - 1 - yy_])   # each pixel's distance from the picture's nearest edge
        reach_min = a.forearm_reach * max(AM.shape[2:]) / 840.0
        for h in range(2):
            seen_t = np.where(shown[h])[0]; CAND = {}                      # frame -> candidate pieces (score, index, line, mask, width)
            for t in np.where(hidden[h])[0]:
                if t >= AM.shape[1]:
                    continue
                if wrist_in[h, t] < a.wrist_in_px:                         # the wrist is outside the picture: no forearm is in view, so no axis
                    piece_rep["wrist_outside_picture"] += 1                # (3 ARCTIC clips: with an arm mask alone, 559 of 596 hand-frames with no
                    continue                                               # true forearm in view got an axis; the mask there is the hand itself)
                hm_ = _cv.dilate(HM[h, t].astype(np.uint8), np.ones((9, 9), np.uint8)) > 0 if HM is not None and t < HM.shape[1] else None
                masks = [AM[h, t]]
                if a.pieces:
                    nlab, lab_, st_, _ = _cv.connectedComponentsWithStats(AM[h, t].astype(np.uint8), 8)
                    comps = [k for k in range(1, nlab) if st_[k, 4] >= a.piece_min_px]
                    if len(comps) > 1:
                        masks = [lab_ == k for k in sorted(comps, key=lambda k: -st_[k, 4])]
                        piece_rep["frames_with_pieces"] += 1
                cand_ = []; any_piece = False
                edge_ = [bool(bdist[m].min() <= 2) if m.any() else False for m in masks]
                if not any(edge_):
                    edge_ = [True] * len(masks)
                for j, m in enumerate(masks):
                    fore = m
                    if hm_ is not None and (m & hm_).any():                # the forearm alone: this piece with the hand's own mask cut out,
                        nl2, lab2, st2, _ = _cv.connectedComponentsWithStats((m & ~hm_).astype(np.uint8), 8)   # its largest part
                        fore = lab2 == 1 + int(np.argmax(st2[1:, 4])) if nl2 > 1 else np.zeros_like(m)
                    if fore.sum() < a.piece_min_px or bdist[fore].max() < reach_min:   # a strip at the picture's edge, or only hand: not a forearm
                        continue
                    any_piece = True
                    if a.enter_edge and not edge_[j]:                      # a piece that touches no edge of the picture while another does is not the
                        continue                                           # forearm: the arm comes in from outside (s01 left 550 to 570: fingers past
                    fit = fore if a.cut_hand else m                        # the box's edge were chosen over the forearm stub, wrist 150 px off)
                    r = arm_line(fit, wuv[h, t], min(a.arm_min_px, a.piece_min_px) if len(masks) > 1 else a.arm_min_px, a.arm_elong, min_cross_deg=-90.0)
                    if r is None:
                        continue
                    wpx = None
                    if a.axis in ("skeleton", "chords"):                   # down the middle of the forearm: cuts parallel to the edge it enters
                        tw_ = wuv[h, t] if a.toward else None
                        rs = chord_axis(fit, toward=tw_) if a.axis == "chords" else skeleton_axis(fit, toward=tw_)   # through, or the mask's skeleton
                        if rs is None and (a.axis == "chords" or a.stub_axis == "chords"):   # each stands in when the other refuses (the skeleton refuses a stub)
                            rs = skeleton_axis(fit, toward=tw_) if a.axis == "chords" else chord_axis(fit, toward=tw_)
                        if rs is not None:
                            r = rs[:2]; wpx = rs[2]
                    elif a.axis == "slices":
                        rc = centre_axis(fit, r[0], r[1]); r = rc if rc is not None else r
                    if wpx is None:
                        wpx = arm_width(fit, r[0], r[1])
                    score = 0.0
                    q_ = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
                    if np.isfinite(wpx) and wpx > 3 and q_[0, 2] > 0.02:       # size: the hand this piece implies against Dyn-HaMR's distance
                        zw = K[0, 0] * a.wrist_share * np.linalg.norm(q_[5] - q_[17]) / wpx
                        score += abs(np.log(zw / q_[0, 2]))
                    else:
                        score += 2.0
                    if len(seen_t):                                        # continuity: the piece's end near the hand's nearest sighting
                        k = seen_t[np.argmin(np.abs(seen_t - t))]
                        if abs(int(k) - int(t)) <= 60 and np.isfinite(wuv[h, k]).all():
                            score += (1.0 if held[h, t] else 0.3) * np.linalg.norm(r[1] - wuv[h, k]) / 200.0
                    cand_.append((score, j, r, m, wpx))
                if cand_:
                    CAND[t] = cand_
                elif not any_piece:
                    piece_rep["no_forearm_in_picture"] += 1
            ts_ = np.array(sorted(CAND), int); tb = np.zeros(T, bool); tb[ts_] = True
            for s0, e0 in runs(tb):                                        # one piece per frame, chosen over the whole stretch: each frame's own score
                cost = [np.array([c_[0] for c_ in CAND[s0]])]; back_ = []  # plus the cost of its end jumping from the frame before (--piece_switch)
                for t in range(s0 + 1, e0):
                    E0 = np.array([c_[2][1] for c_ in CAND[t - 1]]); E1 = np.array([c_[2][1] for c_ in CAND[t]])
                    tr = cost[-1][None] + a.piece_switch * np.linalg.norm(E1[:, None] - E0[None], axis=2) / 200.0
                    back_.append(tr.argmin(1)); cost.append(np.array([c_[0] for c_ in CAND[t]]) + tr.min(1))
                k = int(np.argmin(cost[-1]))
                for t in range(e0 - 1, s0 - 1, -1):
                    _, j, r, m, wpx = CAND[t][k]
                    LA[h, t], LE[h, t] = r; LW[h, t] = wpx; PIECE[(h, t)] = m
                    LX[h, t] = arm_line(m, wuv[h, t], a.arm_min_px, a.arm_elong) is None
                    piece_rep["chose_not_largest"] += int(j > 0)
                    if t > s0:
                        k = int(back_[t - s0 - 1][k])
    Kinv = np.linalg.inv(K)
    rep = dict(hands={}, pieces=piece_rep, held_frames=[int(x) for x in held.sum(1)])
    for h in range(2):
        have = np.isfinite(J[h]).all((1, 2)); F = hand_frame(J[h])
        L = np.einsum("tjk,tkl->tjl", J[h] - F[:, None, :3, 3], F[:, :3, :3])
        moved_f, moved_r = [], []; clamped = 0; attached_all = 0; snapped = 0; placed = 0; backwards = 0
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
                QT = Qs.copy(); PT = P.copy(); attached = 0; flo = np.zeros(n, bool)
                def pj(x):
                    return (K @ x)[:2] / x[2]
                for i in np.where(hl)[0]:
                    t = s + i; Rcw, tcw = Tcw[t, :3, :3], Tcw[t, :3, 3]
                    Rc = Rcw @ Rs[i]; pc = Rcw @ P[i] + tcw; u = np.array([np.cos(LA[h, t]), np.sin(LA[h, t])]); e_ = LE[h, t]
                    nn_ = np.array([-u[1], u[0]]); Lpx = np.linalg.norm(pj(Rcw @ (F[t, :3, 3] + 0.18 * F[t, :3, 0]) + tcw) - pj(Rcw @ F[t, :3, 3] + tcw)) if np.isfinite(F[t]).all() else 150.0
                    hd_ = pj(pc + 0.05 * Rc[:, 0]) - pj(pc)                # the hand's own direction in the picture
                    if np.linalg.norm(hd_) > 1e-6 and (hd_ / np.linalg.norm(hd_)) @ u < np.cos(np.radians(a.max_turn_deg)):
                        backwards += 1; continue                           # the axis points away from where the hand points: it is the axis that
                                                                           # is wrong, not the hand (OakInk2 scene_03 A007 left hand, 782 to 795: the
                                                                           # hand on the rack was turned 151 deg to follow a backwards axis; Dyn-HaMR
                                                                           # itself turns 4 to 14 deg there). The frame keeps its held pose
                    w2 = pj(pc); al = float((w2 - e_) @ u); pe = float((w2 - e_) @ nn_)      # the wrist kept on the forearm: near the line, near its end
                    al2 = np.clip(al, -a.back_len * Lpx, a.fwd_len * Lpx); pe2 = np.clip(pe, -a.off_line_px, a.off_line_px)
                    floating = True
                    if AM is not None and t < AM.shape[1]:                  # only a hand drawn off its own arm is moved (the user's frame: the left hand
                        vv_, uu_ = np.nonzero(PIECE.get((h, t), AM[h, t])[::4, ::4])          # floating on the box, s01 544 to 581); moving every not-shown wrist cost
                        floating = (not len(uu_)) or np.hypot(uu_ * 4 - w2[0], vv_ * 4 - w2[1]).min() > a.float_px   # 10 mm world error on ARCTIC
                    if floating:                                           # off its arm: back onto the forearm, near where it disappears
                        al2 = np.clip(al, -a.float_back_len * Lpx, a.fwd_len * Lpx)
                    if floating and (al2 != al or pe2 != pe):
                        pc = pc[2] * (Kinv @ np.r_[e_ + al2 * u + pe2 * nn_, 1]); PT[i] = Rcw.T @ (pc - tcw); attached += 1; flo[i] = True
                    r1 = Kinv @ np.r_[e_, 1]; r2 = Kinv @ np.r_[e_ + 50 * u, 1]; nrm = np.cross(r1, r2); nrm /= np.linalg.norm(nrm)
                    xc = Rc[:, 0]; d = xc - (xc @ nrm) * nrm
                    if np.linalg.norm(d) < 0.2:
                        d = (r2 - r1) - ((r2 - r1) @ nrm) * nrm
                    d /= np.linalg.norm(d)
                    if (pj(pc + 0.05 * d) - pj(pc)) @ u < 0:
                        d = -d
                    phi = np.arccos(np.clip(xc @ d, -1, 1)); lim = np.radians(a.dev_deg)
                    if phi > lim and (floating or not LX[h, t]):          # a line along the edge turns only a hand that floats off its arm
                                                                           # (OakInk2 A004: a visible hand lying at the edge; ARCTIC s01: forearms coming in at a corner)                                          # turn toward the line until within the wrist's deviation
                        ax = np.cross(xc, d); ax /= np.linalg.norm(ax) + 1e-12
                        Rc2 = Rotation.from_rotvec(ax * (phi - lim)).as_matrix() @ Rc
                        QT[i] = Rotation.from_matrix(Rcw.T @ Rc2).as_quat(); clamped += 1
                for i in range(1, n):
                    if QT[i] @ QT[i - 1] < 0:
                        QT[i] = -QT[i]
                W2 = np.where(hl, a.w_arm, W); V2 = np.where(hl[:-1] | hl[1:], 0.0, V)   # along the forearm the hand moves with the arm
                Qs = track(QT, W2, a.lam_rot, a.robust_q, V2); Qs /= np.linalg.norm(Qs, axis=1, keepdims=True); Rs = Rotation.from_quat(Qs).as_matrix()
                WP2 = np.where(flo, a.w_float, np.where(hl, a.w_arm, 1e4))                          # the wrist moves only where it is hidden; seen frames stay put
                P = track(PT, WP2, a.lam_pos, 1e3, V2); attached_all += attached   # (smoothing them too cost 20 mm in the camera frame on ARCTIC)
            Jn = np.einsum("tjk,tlk->tjl", Ls, Rs) + P[:, None]
            if AM is not None and a.place_from_outline:                    # the user's rule (8 Dec): where a hidden hand is drawn off its forearm or
                for i in range(n):                                         # across it, redraw it from the forearm's outline: wrist at the outline's end,
                    t = s + i                                              # long axis along the outline's axis, size (so depth) from the forearm's width
                    if not hidden[h, t] or not np.isfinite(LA[h, t]) or not np.isfinite(LW[h, t]) or LW[h, t] < 8:
                        continue
                    Rcw, tcw = Tcw[t, :3, :3], Tcw[t, :3, 3]; q = Jn[i] @ Rcw.T + tcw
                    if (q[:, 2] <= 0.02).any():
                        continue
                    uvq = q[:, :2] / q[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
                    u = np.array([np.cos(LA[h, t]), np.sin(LA[h, t])]); e_ = LE[h, t]
                    dh = uvq[9] - uvq[0]; off_axis = np.degrees(np.arccos(np.clip((dh / (np.linalg.norm(dh) + 1e-9)) @ u, -1, 1)))
                    vv_, uu_ = np.nonzero(PIECE.get((h, t), AM[h, t])[::2, ::2])
                    off_arm = (not len(uu_)) or np.hypot(uu_ * 2 - uvq[0, 0], vv_ * 2 - uvq[0, 1]).min() > a.float_px
                    if not (off_arm or off_axis > a.place_deg):
                        continue
                    Fq = hand_frame(q[None])[0]; Lq = (q - Fq[:3, 3]) @ Fq[:3, :3]          # the hand in its own frame (fingers as they are)
                    wrist_m = a.wrist_share * np.linalg.norm(q[5] - q[17])                    # the hand's wrist width from its own palm
                    z = float(np.clip(K[0, 0] * wrist_m / LW[h, t], 0.12, 1.5))               # as wide on screen as the forearm's end
                    p_new = z * (Kinv @ np.r_[e_, 1])
                    d = z * (Kinv @ np.r_[e_ + 50 * u, 1]) - p_new; d /= np.linalg.norm(d)   # along the axis, parallel to the picture
                    R_new = rot_to(Fq[:3, 0], d) @ Fq[:3, :3]
                    qn = Lq @ R_new.T + p_new
                    Jn[i] = (qn - tcw) @ Rcw; placed += 1
            if AM is not None and a.hard_snap:                             # the user's rule (8 Dec): a hidden hand never floats off its arm. After every
                shc = np.zeros((n, 3)); on_ = np.zeros(n, bool)
                for i in range(n):                                         # smoothing step, a hidden wrist still more than --float_px off its own arm's
                    t = s + i                                              # mask is moved, with the whole hand at its own depth, onto the forearm
                    if not hidden[h, t] or t >= AM.shape[1] or wrist_in[h, t] < a.wrist_in_px:   # a wrist outside the picture is not floating
                        continue
                    Rcw, tcw = Tcw[t, :3, :3], Tcw[t, :3, 3]; q = Jn[i] @ Rcw.T + tcw
                    if q[0, 2] <= 0.02:
                        continue
                    w = q[0, :2] / q[0, 2] * [K[0, 0], K[1, 1]] + K[:2, 2]
                    vv_, uu_ = np.nonzero(PIECE.get((h, t), AM[h, t])[::2, ::2])
                    if not len(uu_):
                        continue
                    dd_ = np.hypot(uu_ * 2 - w[0], vv_ * 2 - w[1]); k_ = int(np.argmin(dd_))
                    if dd_[k_] <= a.float_px:
                        continue
                    tgt = np.array([uu_[k_] * 2.0, vv_[k_] * 2.0])              # no line: the nearest arm pixel
                    if np.isfinite(LA[h, t]):                              # a line: on it, near where the forearm disappears
                        u = np.array([np.cos(LA[h, t]), np.sin(LA[h, t])]); nn_ = np.array([-u[1], u[0]]); e_ = LE[h, t]
                        Lpx = np.linalg.norm(q[9, :2] / q[9, 2] * [K[0, 0], K[1, 1]] + K[:2, 2] - w) / 0.5 if q[9, 2] > 0.02 else 150.0
                        al = float((w - e_) @ u); pe = float((w - e_) @ nn_)
                        t2 = e_ + np.clip(al, -a.float_back_len * Lpx, a.fwd_len * Lpx) * u + np.clip(pe, -a.off_line_px, a.off_line_px) * nn_
                        if np.hypot(uu_ * 2 - t2[0], vv_ * 2 - t2[1]).min() <= a.float_px:   # else the line's point is off the arm too: nearest arm pixel
                            tgt = t2
                    pc2 = q[0, 2] * (Kinv @ np.r_[tgt, 1])
                    shc[i] = pc2 - q[0]; on_[i] = True; snapped += 1
                if on_.any():                                              # the moves, in the camera's frame
                    if a.lam_snap > 0:                                     # (optionally smoothed over time: see --lam_snap, off)
                        shc = track(shc, np.where(on_, 1.0, np.where(sh, 1e3, 0.05)), a.lam_snap, 1e3)
                    for i in np.where(hidden[h, s:e])[0]:
                        Jn[i] = Jn[i] + Tcw[s + i, :3, :3].T @ shc[i]
            moved_f.append(np.linalg.norm(Jn - J[h, s:e], axis=2).mean(1)); J[h, s:e] = Jn
            moved_r.append(np.degrees([np.linalg.norm((Rotation.from_matrix(F[s + i, :3, :3]).inv() * Rotation.from_matrix(Rs[i])).as_rotvec()) for i in range(n)]))
        mf = np.concatenate(moved_f) if moved_f else np.zeros(0); mr = np.concatenate(moved_r) if moved_r else np.zeros(0)
        sh_ = shown[h][have]
        rep["hands"][["left", "right"][h]] = dict(frames=int(have.sum()), shown=int(shown[h].sum()),
                                                  joints_moved_mm=dict(shown=[round(float(np.median(mf[sh_])) * 1000, 1), round(float(np.percentile(mf[sh_], 90)) * 1000, 1)] if sh_.any() else [],
                                                                       not_shown=[round(float(np.median(mf[~sh_])) * 1000, 1), round(float(np.percentile(mf[~sh_], 90)) * 1000, 1)] if (~sh_).any() else []),
                                                  turn_moved_deg_p90=round(float(np.percentile(mr, 90)), 1) if len(mr) else None,
                                                  hidden=int(hidden[h].sum()), forearm_line=int(np.isfinite(LA[h]).sum()), turned_to_forearm=clamped, wrist_moved_onto_forearm=attached_all, hard_snapped=snapped, placed_from_outline=placed, axis_backwards=backwards)
    # Scale (the user's rule, 8 Dec): the hidden hand is placed well but drawn the wrong size, because its depth drifts where it is
    # not seen (3 ARCTIC clips, truly hidden hand-frames against the same hand's shown frames: 14% too far at the median, over
    # 55% on a quarter). Its wrist should be as wide as the forearm's outline. The outline's width in the hand's own scale comes
    # from the clip's shown frames (width in px times depth over focal length: 58 to 64 mm on ARCTIC, quartiles within 8%).
    if AM is not None and a.fit_wrist:
        win = a.wrist_win * max(AM.shape[2:]) / 840.0
        for h in range(2):
            ok = np.isfinite(J[h]).all((1, 2))
            q = np.einsum("tij,tkj->tki", Tcw[:, :3, :3], np.nan_to_num(J[h])) + Tcw[:, None, :3, 3]
            ok &= (q[:, :, 2] > 0.05).all(1); z = np.where(ok, q[:, 0, 2], np.nan); wpx = np.full(T, np.nan)
            for t in np.where(ok)[0]:
                if t >= AM.shape[1]:
                    continue
                uv = q[t, :, :2] / q[t, :, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]; d = uv[9] - uv[0]; nd = np.linalg.norm(d)
                if nd >= 5 and 0 <= uv[0, 0] < W_ and 0 <= uv[0, 1] < H_:
                    wpx[t] = outline_width(AM[h, t], uv[0], d / nd, win)
            cal = shown[h] & ok & np.isfinite(wpx) & (wpx > 8); idx = np.where(shown[h] & ok)[0]
            if cal.sum() < 10 or len(idx) < 2:
                rep["hands"][["left", "right"][h]]["fit_wrist"] = "not enough shown frames"; continue
            cm = float(np.median(wpx[cal] * z[cal] / K[0, 0]))
            with np.errstate(divide="ignore", invalid="ignore"):
                zw = K[0, 0] * cm / wpx                                    # the depth at which the wrist is as wide as the outline
                zi = np.exp(np.interp(np.arange(T), idx, np.log(z[idx])))  # the depth carried across from the shown frames on either side
                tgt = np.where(np.isfinite(zw) & (wpx > 8) & (np.abs(np.log(zw / zi)) < a.wrist_agree), zw, zi)
                cr = np.log(tgt / z)
            cr[~ok | shown[h] | ~np.isfinite(cr) | (np.abs(cr) < a.wrist_off)] = 0.0
            cs = cr.copy()
            for s0, e0 in runs(ok):                                        # the correction smoothed over time; shown frames stay as they are
                if e0 - s0 >= 4 and np.abs(cr[s0:e0]).sum() > 0:
                    cs[s0:e0] = track(cr[s0:e0, None], np.where(shown[h, s0:e0], 1e3, 1.0), a.lam_scale, 1e3)[:, 0]
            moved = np.where(ok & ~shown[h] & (np.abs(cs) > 1e-4))[0]
            for t in moved:                                                # along the wrist's ray: its place in the picture stays, its size changes
                J[h, t] = J[h, t] + Tcw[t, :3, :3].T @ ((np.exp(cs[t]) - 1.0) * q[t, 0])
            big = np.abs(cs[moved]) > 0.05
            rep["hands"][["left", "right"][h]]["fit_wrist"] = dict(forearm_width_mm=round(cm * 1000, 1), shown_frames_used=int(cal.sum()), rescaled=int(big.sum()),
                                                                 depth_factor_median=round(float(np.exp(np.median(cs[moved][big]))), 3) if big.any() else None)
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
    if AM is not None:                                                     # what is left floating: hidden wrists in the picture, more than --float_px off their arm
        for h in range(2):
            fl = 0
            for t in np.where(hidden[h])[0]:
                if t >= AM.shape[1] or not np.isfinite(J[h, t]).all():
                    continue
                q = J[h, t, 0] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
                if q[2] <= 0.02:
                    continue
                w = q[:2] / q[2] * [K[0, 0], K[1, 1]] + K[:2, 2]
                if min(w[0], W_ - 1 - w[0], w[1], H_ - 1 - w[1]) < 0:
                    continue
                vv_, uu_ = np.nonzero(AM[h, t][::2, ::2])
                fl += int(len(uu_) > 0 and np.hypot(uu_ * 2 - w[0], vv_ * 2 - w[1]).min() > a.float_px)
            rep["hands"][["left", "right"][h]]["still_floating"] = fl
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
    np.savez_compressed(os.path.join(out, "hand_steady.npz"), shown=shown, mp_px=mpd, hidden=hidden, on_arm=on_arm, line_angle=LA, line_end=LE, line_width=LW, held=held, out_of_picture=outv, wrist_uv=wuv)
    json.dump(dict(rep, args=vars(a)), open(os.path.join(out, "hand_steady.json"), "w"), indent=1)
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
