"""Stage 6.6, last step: a hinged object opens the way its mask shows it. PROPOSED.

    python pipeline/obj_hinge.py --clip <clip> --poses <poses with mesh_scale> --points obj_points.npz --masks obj_masks_clean.npz \
        --out obj_pose_hinge.npz [--hand_masks hand_masks_sam2.npz] [--objects 0] [--side 1] [--gt <sequence folder>] [--sheet joint.png]

Every earlier step draws an object as one rigid shape, so a clamp or clothespin that is squeezed open is still
drawn shut. Four parts:

  1. The hinge, from the object's own mesh (find_joint). The points are looked at from the side, turned about the
     long axis until the most empty space shows between the outer edges. A gap that is widest at one of its ends
     is the wedge between two arms: its narrow end is the pivot, its wide end is where the lever's tail stops.
     The points between that tail end and the far tip, on one side of the line through the gaps, are the lever;
     everything else is the base. Squeezing closes the wedge, so the angle can go from 0 (as meshed) to about the
     wedge's own angle. No gap of that kind: the object is left rigid. Only long objects are tried (--min_long).
  2. The angle, per frame, from the mask (_frame). The two parts are drawn filled in a window round the mask, at
     full picture size. The pose as given is tried all four ways round (a shut clamp draws nearly the same turned
     end for end), each also with its jaws slid onto the mask, and nudged (turn, slide, nearer or farther) to its
     best overlap with the angle at 0. Then the angle is freed, from the two best of those, each turned in eighths
     about the long axis (an opening only shows from the side). The frame reads as open only if
       * the open drawing beats the best shut one by --gain,
       * the angle is at least --min_deg,
       * the space the drawing leaves between the jaws is really see-through in the picture: at least
         --notch_px pixels of it, --notch_clear of them outside the object's mask and outside what could hide it, and
       * both jaws are drawn on the object's own mask (--jaw_seen), not under a hand.
     A blurred or fat mask can be covered better by an open shape; it has no gap in it.
     Pixels drawn under a hand, or under another object whose centre is not clearly farther away (--behind), do
     not count against a drawing. A frame where the object keeps one pose and no hand is at it is not fitted.
  3. Over time: an opening must be read on --min_run frames close together, the angles are median filtered,
     gaps of up to --carry frames between two readings are filled in between them, and every other frame is 0.
     An opening is never carried further than that: where the jaws are hidden the object is drawn shut.
  4. Which way round (which_way, --repose 1). Every fitted frame has a best shut pose each of the four ways round,
     and each stretch where the object keeps one pose has that pose four ways round. One is picked per frame and
     per stretch so the object does not turn over between frames; the frames read as open fix which end is which.
     The picked poses replace the given ones on the fitted frames and are averaged over --smooth frames either
     side. --repose 0 changes poses on open frames only.

Writes the poses file's layout plus joint_part (N, P) 1 = lever, joint_point (N, 3) and joint_axis (N, 3) in
obj_points coordinates (NaN = rigid), joint_angle (N, T) radians, joint_read (N, T). bend() applies them;
render_chain.py and analysis/obj_sheet.py draw with it. A file without these fields is all rigid objects.
<out>_fit<object>.npz holds the per-frame scores. --gt only prints the angle against the truth's two-part
objects; nothing is fitted to it.
"""
import argparse, os, sys
import cv2, numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

K2 = np.ones((2, 2), np.uint8); K3 = np.ones((3, 3), np.uint8); K7 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))


def bend(pts, part, point, axis, angle):
    """pts (P, 3) with the lever's points (part == 1) turned by angle (radians) about the line through point along axis."""
    if not np.isfinite(angle) or angle == 0 or not np.isfinite(point).all() or not (part == 1).any():
        return pts
    q = np.array(pts, float); R = Rotation.from_rotvec(np.asarray(axis, float) * angle).as_matrix(); g = part == 1; q[g] = (q[g] - point) @ R.T + point
    return q


def find_joint(p, cell=0.0015, side=1):
    """The hinge of a long object from its surface points p (P, 3), or None. See the module text, part 1."""
    c = p.mean(0); q = p - c; ev, E = np.linalg.eigh(q.T @ q); eL, e1, e2 = E[:, 2], E[:, 0], E[:, 1]; L = q @ eL
    l0 = L.min(); nL = int((L.max() - l0) / cell) + 1; iL = ((L - l0) / cell).astype(int); best = None
    for phi in np.radians(np.arange(0, 180, 10)):
        eb = np.cos(phi) * e1 + np.sin(phi) * e2; b = q @ eb; b0 = b.min(); nb = int((b.max() - b0) / cell) + 1
        occ = np.zeros((nb + 2, nL + 2), np.uint8); occ[((b - b0) / cell).astype(int) + 1, iL + 1] = 1
        occ = cv2.morphologyEx(occ, cv2.MORPH_CLOSE, K3) > 0; has = occ.any(0); first = occ.argmax(0); last = occ.shape[0] - 1 - occ[::-1].argmax(0)
        r = np.arange(occ.shape[0])[:, None]; void = cv2.morphologyEx(((r > first) & (r < last) & has & ~occ).astype(np.uint8), cv2.MORPH_OPEN, K2) > 0
        if best is None or void.sum() > best[0]:
            best = (int(void.sum()), eb, b, b0, void)
    _, eb, b, b0, void = best; n, lab = cv2.connectedComponents(void.astype(np.uint8)); cand = []; col_L = lambda j: l0 + (j - 0.5) * cell; row_b = lambda i: b0 + (i - 0.5) * cell  # noqa: E731
    for i in range(1, n):
        m = lab == i; cols = np.where(m.any(0))[0]; w = m.sum(0)[cols] * cell
        if len(cols) >= 6:
            k = max(2, len(cols) // 4); ends = (w[:k].mean(), w[-k:].mean())
            if max(ends) >= 0.6 * w.max() and min(ends) <= 0.5 * max(ends):       # widest at one end, narrow at the other: a wedge
                cand.append((int(m.sum()), i, cols, w, ends))
    if not cand:
        return None
    _, wi, cols, w, ends = max(cand); m = lab == wi; rows = np.arange(m.shape[0])[:, None]; Lc = col_L(cols); gc = row_b((m * rows).sum(0)[cols] / m.sum(0)[cols])
    hi = ends[1] > ends[0]; sl, ic = np.polyfit(Lc, w, 1); L_apex = float(np.clip(-ic / sl, Lc.min() - 0.02, Lc.max() + 0.02)); k = max(2, len(cols) // 4)
    L_tail = Lc[-1] if hi else Lc[0]; b_apex = float(gc[:k].mean() if hi else gc[-k:].mean()); jd = -1.0 if hi else 1.0   # jd: which way along L the jaws lie from the pivot
    slope = 0.0; ov = [(lab == j) for j in range(1, n) if j != wi and (col_L(np.where((lab == j).any(0))[0].mean()) - L_apex) * jd > 0 and (lab == j).sum() >= 12]
    if ov:                                                    # other gaps on the jaw side (a hole between the jaws): the seam runs through them
        mo = np.any(ov, 0); ys, xs = np.where(mo); slope = float((row_b(ys.mean()) - b_apex) / (col_L(xs.mean()) - L_apex))
    def split(x):
        return np.where((x - L_apex) * jd > 0, b_apex + slope * (x - L_apex), np.interp(x, Lc, gc))
    inr = (L - L_tail) * jd > 0; beyond = ((L_tail - L) * jd > 0.006) & ((L_tail - L) * jd < 0.03)        # the handle just past the lever's tail, clear of the step
    base_side = np.sign(np.median(b[beyond]) - float(split(np.array([L_tail]))[0])) if beyond.sum() > 20 else -1.0   # the base is the arm that carries on into the handle
    s = -(base_side or -1.0) * side; part = (inr & (s * (b - split(L)) > 0)).astype(np.int8)
    point = c + L_apex * eL + b_apex * eb; axis = np.cross(eL, eb); tip = c + (L[inr].max() if jd > 0 else L[inr].min()) * eL + (b_apex + s * 0.005) * eb
    moved = bend(tip[None], np.ones(1, np.int8), point, axis, 0.2)[0]
    if s * ((moved - c) @ eb - (tip - c) @ eb) < 0:          # a positive angle moves the lever's jaw away from the base
        axis = -axis
    mx = float(min(1.3 * np.arctan2(max(ends), abs(Lc[-1] - Lc[0])), 0.6))
    return dict(part=part, point=point, axis=axis, max=mx, axes=E, jaw=(L - L_apex) * jd > 0, L=L, b=b, split=split(L), L_apex=L_apex, b_apex=b_apex, L_tail=L_tail, wedge_deg=np.degrees(mx / 1.3))


def joint_sheet(j, path, sc=4500):
    """Side view of the split: base grey, lever orange, the lever at the wedge's full angle in blue, the pivot red."""
    L, b = j["L"], j["b"]; g = j["part"] == 1; w = int((np.ptp(L) + 0.04) * sc); h = int((np.ptp(b) + 0.08) * sc); im = np.full((h, w, 3), 255, np.uint8)
    piv = np.array([j["L_apex"], j["b_apex"]]); X = np.stack([L, b], 1); s = np.sign((b - j["split"])[g].mean()); th = j["max"] / 1.3; best = None
    for sg in (1, -1):                                       # the turn that lifts the lever's jaw off the base
        R = np.array([[np.cos(sg * th), -np.sin(sg * th)], [np.sin(sg * th), np.cos(sg * th)]]); O = (X[g] - piv) @ R.T + piv; lift = s * (O[j["jaw"][g], 1] - X[g][j["jaw"][g], 1]).mean()
        if best is None or lift > best[0]:
            best = (lift, O)
    px = lambda x: np.round((x - (L.min() - 0.02, b.min() - 0.04)) * sc).astype(int)  # noqa: E731
    for x, y in px(best[1]):
        cv2.circle(im, (x, y), 1, (230, 150, 60), -1)
    for (x, y), gg in zip(px(X), g):
        cv2.circle(im, (x, y), 1, (0, 140, 255) if gg else (120, 120, 120), -1)
    x, y = px(piv[None])[0]; cv2.circle(im, (x, y), 5, (0, 0, 255), -1); cv2.imwrite(path, im)


class Shape:
    def __init__(self, p, j, scale):
        self.p = p * scale; self.part = j["part"]; self.hp = j["point"] * scale; self.ax = j["axis"]; self.max = j["max"]; self.jaw = j["jaw"]
        self.c0 = self.p.mean(0); self.length = float(np.ptp(j["L"]) * scale); self.sel = (self.part == 0, self.part == 1)
        self.flips = [np.eye(3)] + [Rotation.from_rotvec(np.pi * j["axes"][:, i]).as_matrix() for i in range(3)]      # the same box the other three ways round
        self.spins = [Rotation.from_rotvec(j["axes"][:, 2] * np.pi * i / 4).as_matrix() for i in range(8)]                # turns about the long axis

    def bent(self, th):
        return bend(self.p, self.part, self.hp, self.ax, th)


class Ctx:
    """One frame's window: the mask with room round it, and what could hide the object there. Kept at full size up to 360 px a side.
    What the drawing puts outside the window is not counted: with a held object that is the part inside the hand."""
    def __init__(self, m, oc, K):
        ys, xs = np.where(m); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        pad = int(0.4 * max(x1 - x0, y1 - y0)) + 20; x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
        self.k = k = min(1.0, 360.0 / max(x1 - x0, y1 - y0)); self.w, self.h = int((x1 - x0) * k) + 1, int((y1 - y0) * k) + 1; self.x0, self.y0, self.K = x0, y0, K
        A = np.array([[k, 0, -x0 * k], [0, k, -y0 * k]], np.float32)
        self.mm = cv2.warpAffine(m.astype(np.uint8), A, (self.w, self.h), flags=cv2.INTER_NEAREST) > 0
        self.oc = (cv2.warpAffine(oc.astype(np.uint8), A, (self.w, self.h), flags=cv2.INTER_NEAREST, borderValue=1) > 0) & ~self.mm
        n, lab, stat, cen = cv2.connectedComponentsWithStats(self.mm.astype(np.uint8)); i = 1 + int(np.argmax(stat[1:, cv2.CC_STAT_AREA])) if n > 1 else 0
        self.big = cen[i] / k + (x0, y0)                                 # centre of the mask's largest piece, full-picture px


def to_state(T, shp, K, th=0.0):
    """Pose (4, 4) of the object's points in the camera -> [R, u, v, z, angle]: (u, v) is where the object's centre draws, z its depth."""
    X = T[:3, :3] @ shp.c0 + T[:3, 3]
    return [T[:3, :3].copy(), K[0, 0] * X[0] / X[2] + K[0, 2], K[1, 1] * X[1] / X[2] + K[1, 2], float(X[2]), float(th)]


def to_pose(st, shp, K):
    R, u, v, z, _ = st; X = z * np.array([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], 1.0]); T = np.eye(4); T[:3, :3] = R; T[:3, 3] = X - R @ shp.c0
    return T


def sil(shp, st, cx):
    """The two parts drawn filled in the window, and every point's window position."""
    R, u, v, z, th = st; K = cx.K; X = (shp.bent(th) - shp.c0) @ R.T + z * np.array([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], 1.0]); zz = np.maximum(X[:, 2], 0.02)
    uv = np.stack([(K[0, 0] * X[:, 0] / zz + K[0, 2] - cx.x0) * cx.k, (K[1, 1] * X[:, 1] / zz + K[1, 2] - cx.y0) * cx.k], 1); q = np.round(uv).astype(int)
    ok = (X[:, 2] > 0.02) & (q[:, 0] >= 0) & (q[:, 0] < cx.w) & (q[:, 1] >= 0) & (q[:, 1] < cx.h); out = []
    for g in shp.sel:
        im = np.zeros((cx.h, cx.w), np.uint8); im[q[g & ok, 1], q[g & ok, 0]] = 1; out.append(cv2.morphologyEx(cv2.dilate(im, K3), cv2.MORPH_CLOSE, K7) > 0)
    return out, uv, ok


def score(shp, st, cx):
    (b, l), _, _ = sil(shp, st, cx); d = b | l; un = ((d & ~cx.oc) | cx.mm).sum()
    return float((d & cx.mm).sum() / un) if un else 0.0


def compass(shp, st, cx, free_th, zlim, rounds=5):
    """Try each of turn (about the camera's three axes), slide, depth and (free_th) angle a step either way; keep what scores better; halve the steps."""
    st = list(st); s = score(shp, st, cx); rot, px, lz, dth = 0.12, 6.0 / cx.k, 0.06, 0.08
    for _ in range(rounds):
        for _ in range(6):
            moved = False
            for i in range(7 if free_th else 6):
                for sg in (1, -1):
                    c = list(st)
                    if i < 3:
                        e = np.zeros(3); e[i] = sg * rot; c[0] = Rotation.from_rotvec(e).as_matrix() @ st[0]
                    elif i < 5:
                        c[i - 2] = st[i - 2] + sg * px
                    elif i == 5:
                        c[3] = float(np.clip(st[3] * np.exp(sg * lz), *zlim))
                    else:
                        c[4] = float(np.clip(st[4] + sg * dth, 0, shp.max))
                    if i >= 5 and c[i - 2] == st[i - 2]:
                        continue
                    sc = score(shp, c, cx)
                    if sc > s + 1e-4:
                        st, s, moved = c, sc, True; break
            if not moved:
                break
        rot /= 2; px /= 2; lz /= 2; dth /= 2
    return st, s


def notch(shp, st, cx):
    """The space this drawing leaves between the jaws that the same pose drawn shut does not: its size (full-picture px), the share of it
    that is see-through, and the smaller of the two jaws' shares that lie on the object's own mask (a jaw drawn under a hand was not seen)."""
    def gap(th):
        (b, l), uv, ok = sil(shp, st[:4] + [th], cx); g = shp.jaw & ok; im = np.zeros((cx.h, cx.w), np.uint8)
        if g.sum() >= 3:
            cv2.fillConvexPoly(im, cv2.convexHull(np.round(uv[g]).astype(np.int32)), 1)
        return (im > 0) & ~(b | l), uv, ok
    g1, uv, ok = gap(st[4]); g = cv2.erode((g1 & ~(cv2.dilate(gap(0.0)[0].astype(np.uint8), K3) > 0)).astype(np.uint8), K3) > 0; n = int(g.sum()); seen = 1.0; q = np.round(uv).astype(int)
    for sel in shp.sel:
        im = np.zeros((cx.h, cx.w), np.uint8); w = sel & shp.jaw & ok; im[q[w, 1], q[w, 0]] = 1; im = cv2.morphologyEx(cv2.dilate(im, K3), cv2.MORPH_CLOSE, K7) > 0
        seen = min(seen, float((im & cx.mm).sum() / im.sum()) if im.sum() else 0.0)
    return n / cx.k ** 2, (float((g & ~cx.mm & ~cx.oc).sum() / n) if n else 0.0), seen


_G = {}


def _frame(t):
    o, shp, P, M, OC, K, a = _G["a"]; cx = Ctx(M[o, t], OC[t], K)
    if cx.mm.sum() < 12:
        return t, None
    st0 = to_state(P[o, t], shp, K); zlim = (st0[3] / a.z_range, st0[3] * a.z_range); starts = []
    for F in shp.flips:                                                  # the pose as given and the other three ways round
        st = [st0[0] @ F] + st0[1:]; starts.append(st); _, uv, ok = sil(shp, st, cx); g = shp.jaw & (uv[:, 0] > -1e4)
        d = cx.big - (uv[g].mean(0) / cx.k + (cx.x0, cx.y0)); starts.append([st[0], st[1] + d[0], st[2] + d[1], st[3], 0.0])   # and with its jaws slid onto the mask
    fits = [compass(shp, st, cx, False, zlim) for st in starts]; cands = [max(fits[2 * i:2 * i + 2], key=lambda r: r[1]) for i in range(4)]   # the best shut drawing each way round
    shut = sorted(cands, key=lambda r: -r[1]); tries = []
    for r in shut[:2]:                                                   # an opening only shows from the side: each start is also turned about the long axis
        for S in shp.spins:
            tries.append(compass(shp, [r[0][0] @ S] + r[0][1:4] + [0.6 * shp.max], cx, True, zlim))
    op = max(tries, key=lambda r: r[1]); npx, clear, seen = notch(shp, op[0], cx) if op[0][4] > 0 else (0.0, 0.0, 0.0)
    ok = op[1] - shut[0][1] >= a.gain and op[0][4] >= np.radians(a.min_deg) and npx >= a.notch_px and clear >= a.notch_clear and seen >= a.jaw_seen
    return t, dict(s_base=score(shp, st0, cx), s_shut=shut[0][1], s_open=op[1], th=op[0][4], npx=npx, clear=clear, seen=seen, ok=bool(ok), shut=shut[0][0], open=op[0], zlim=zlim, cands=cands)


def fit(o, shp, P, M, OC, K, a, rest):
    """Per frame with a mask and a pose, unless the object lies at rest untouched: the best shut drawing each way round, the best open one, and whether the frame reads as open."""
    import multiprocessing as mp
    _G["a"] = (o, shp, P, M, OC, K, a); fr = [t for t in range(min(P.shape[1], M.shape[1])) if M[o, t].sum() >= a.min_px and np.isfinite(P[o, t]).all() and not rest[t]]
    with mp.get_context("fork").Pool(a.jobs) as pool:
        return {t: r for t, r in pool.imap_unordered(_frame, fr, chunksize=4) if r is not None}


def over_time(res, T, a):
    """Angle (T,) and which frames were read: openings read on enough frames close together, median filtered, short gaps filled, the rest 0."""
    ok = np.zeros(T, bool); th = np.zeros(T)
    for t, r in res.items():
        ok[t] = r["ok"]; th[t] = r["th"]
    keep = ok & (np.convolve(ok, np.ones(2 * a.min_run + 3), "same") >= a.min_run); idx = np.where(keep)[0]; ang = np.zeros(T)
    for j, t in enumerate(idx):
        nb = idx[max(0, j - 2):j + 3]; ang[t] = np.median(th[nb[np.abs(nb - t) <= 6]])
    for p, q in zip(idx[:-1], idx[1:]):
        if 1 < q - p <= a.carry:
            ang[p + 1:q] = np.interp(np.arange(p + 1, q), [p, q], [ang[p], ang[q]])
    return ang, keep, ok


def which_way(res, keep, Po, rest_nodes, Twc, shp, K, lam):
    """One pose per fitted frame, and one way round per stretch at rest, chosen so that the object does not turn over from one frame to the next.
    A shut object draws nearly the same either way round, so a mask alone cannot say which end is which. A frame read as open can (its pose is
    taken as it is). Everything else is a choice among candidates: a fitted frame's best shut pose each of the four ways round, a rest stretch's
    one pose each of the four ways round. Cost: 1 - overlap, plus lam per half turn between neighbours in time (less across a gap).
    Returns {frame: pose} for the fitted frames and {stretch number: which of shp.flips} for the rest stretches."""
    nodes = [(t, t, [(to_pose(r["open"], shp, K), 0.0)] if keep[t] else [(to_pose(st, shp, K), 1 - sc) for st, sc in r["cands"]], ("fit", t)) for t, r in res.items()]
    nodes += [(t0, t1, c, ("rest", i)) for i, (t0, t1, c) in enumerate(rest_nodes)]; nodes.sort(key=lambda n: n[0])
    if not nodes:
        return {}, {}
    cost = [np.array([u for _, u in nodes[0][2]])]; back = []
    for (s0, e0, c0, _), (s1, _, c1, _) in zip(nodes[:-1], nodes[1:]):     # a node's poses are for its first frame; at rest the world pose is the same on its last
        R0 = [Twc[s0, :3, :3] @ T[:3, :3] for T, _ in c0]; R1 = [Twc[s1, :3, :3] @ T[:3, :3] for T, _ in c1]
        tr = np.array([[np.arccos(np.clip((np.trace(a.T @ b) - 1) / 2, -1, 1)) for a in R0] for b in R1]) * lam / np.pi / (1 + max(s1 - e0 - 1, 0) / 30.0)
        tot = tr + cost[-1][None]; back.append(tot.argmin(1)); cost.append(tot.min(1) + np.array([u for _, u in c1]))
    i = int(cost[-1].argmin()); pick = {}; way = {}
    for n in range(len(nodes) - 1, -1, -1):
        kind, key = nodes[n][3]
        if kind == "fit":
            pick[key] = nodes[n][2][i][0]
        else:
            way[key] = i
        if n:
            i = int(back[n - 1][i])
    return pick, way


def rest_stretches(o, shp, P, M, OC, K, rest, a):
    """Each stretch at rest as (first frame, last frame, [(pose at the first frame, 1 - overlap) for each of the four ways round])."""
    idx = np.where(rest)[0]; out = []
    for run_ in (np.split(idx, np.where(np.diff(idx) > 1)[0] + 1) if len(idx) else []):
        fr = [t for t in run_ if t < M.shape[1] and M[o, t].sum() >= a.min_px][::max(1, len(run_) // 5)][:5]; c = []
        for F in shp.flips:
            Tf = lambda t: P[o, t] @ np.block([[F, (shp.c0 - F @ shp.c0)[:, None]], [np.zeros((1, 3)), np.ones((1, 1))]])  # noqa: E731
            c.append((Tf(run_[0]), 1 - float(np.mean([score(shp, to_state(Tf(t), shp, K), Ctx(M[o, t], OC[t], K)) for t in fr])) if fr else 0.5))
        out.append((int(run_[0]), int(run_[-1]), c))
    return out


def smooth(Pc, Twc, frames, half):
    """Pc (T, 4, 4) with the poses on `frames` averaged in the world over up to `half` frames either side, within runs of consecutive frames."""
    fr = np.array(sorted(frames)); out = Pc.copy()
    for run_ in (np.split(fr, np.where(np.diff(fr) > 1)[0] + 1) if len(fr) else []):
        Tw = np.einsum("tij,tjk->tik", Twc[run_], Pc[run_])
        for n, t in enumerate(run_):
            w = slice(max(0, n - half), n + half + 1); Tn = np.eye(4); Tn[:3, :3] = Rotation.from_matrix(Tw[w, :3, :3]).mean().as_matrix(); Tn[:3, 3] = Tw[w, :3, 3].mean(0)
            out[t] = np.linalg.inv(Twc[t]) @ Tn
    return out


def report_gt(gt_dir, o, ang, read, T):
    g = np.load(os.path.join(gt_dir, "obj_gt.npz"), allow_pickle=True); ids = [str(x) for x in g["obj_ids"]]; G = g["obj_T_world"]
    for i in range(len(ids)):
        for k in range(i + 1, len(ids)):
            if ids[i].rsplit("@", 1)[0] != ids[k].rsplit("@", 1)[0]:
                continue
            rel = np.einsum("tji,tjk->tik", G[i][:, :3, :3], G[k][:, :3, :3]); tr = np.degrees(np.linalg.norm(Rotation.from_matrix(np.einsum("ij,tjk->tik", rel[0].T, rel)).as_rotvec(), axis=1))[:T]
            if tr.max() < 3:
                print("  truth %s and %s: never more than %.1f degrees apart from their first frame (rigid)" % (ids[i], ids[k], tr.max())); continue
            e = np.degrees(ang[:len(tr)]); big = tr >= 10; shut = tr < 3
            print("  truth %s and %s open up to %.1f degrees. Object %d against it, %d frames:" % (ids[i], ids[k], tr.max(), o, len(tr)))
            print("    mean angle error %.1f degrees (drawing it always shut: %.1f)" % (np.abs(e - tr).mean(), tr.mean()))
            print("    truth open 10 degrees or more on %d frames: drawn open (3 degrees or more) on %d of them, mean error there %.1f degrees (always shut: %.1f)" % (
                big.sum(), (e[big] >= 3).sum(), np.abs(e - tr)[big].mean() if big.any() else 0, tr[big].mean() if big.any() else 0))
            print("    truth shut (under 3 degrees) on %d frames: drawn open on %d of them" % (shut.sum(), (e[shut] >= 3).sum()))
            print("    truth, every 10th frame:   " + " ".join("%2.0f" % x for x in tr[::10]))
            print("    drawn, every 10th frame:   " + " ".join("%2.0f" % x for x in e[::10]))


def run(a):
    import clipdata
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; K = c["cam_K"]
    po = np.load(a.poses, allow_pickle=True); out = {f: po[f] for f in po.files}; P = po["T_cam_obj"].astype(float).copy(); N, T = P.shape[0], min(P.shape[1], len(Twc))
    sc = po["mesh_scale"] if "mesh_scale" in po.files else np.ones(N); pts = np.load(a.points, allow_pickle=True)["obj_points"]; M = np.load(a.masks)["masks"]
    HM = np.load(a.hand_masks)["masks"].any(0) if a.hand_masks and os.path.exists(a.hand_masks) else np.zeros(M.shape[1:], bool); k9 = np.ones((9, 9), np.uint8)
    part = np.zeros((N, pts.shape[1]), np.int8); jp = np.full((N, 3), np.nan); ja = np.full((N, 3), np.nan); ang = np.zeros((N, P.shape[1])); read = np.zeros((N, P.shape[1]), bool)
    want = [int(x) for x in a.objects.split(",")] if a.objects else list(range(min(N, len(M))))
    for o in want:
        if not np.isfinite(P[o]).any():
            continue
        q = pts[o] - pts[o].mean(0); ev = np.linalg.eigvalsh(q.T @ q); ratio = float(np.sqrt(ev[2] / max(ev[1], 1e-12)))
        if ratio < a.min_long and not a.objects:
            print("object %d: long axis %.1f times the next; only long objects are tried (--min_long %.1f)" % (o, ratio, a.min_long)); continue
        j = find_joint(pts[o], side=a.side)
        if j is None:
            print("object %d: no wedge-shaped gap between two arms in its mesh; left rigid" % o); continue
        print("object %d: hinge found in the mesh: lever %d of %d points, pivot %.0f mm along the long axis from the middle, wedge %.1f degrees, angle allowed 0 to %.1f" % (
            o, j["part"].sum(), len(j["part"]), 1000 * j["L_apex"] * sc[o], j["wedge_deg"], np.degrees(j["max"])))
        if a.sheet:
            joint_sheet(j, a.sheet if len(want) == 1 else a.sheet.replace(".png", "_%d.png" % o))
        shp = Shape(pts[o], j, sc[o]); oth = HM[:M.shape[1]].copy(); zc = lambda i: (P[i][:, :3, :3] @ (sc[i] * pts[i].mean(0)) + P[i][:, :3, 3])[:, 2]; behind = 0  # noqa: E731
        for i in range(len(M)):
            if i != o:                                                   # another object can hide this one unless its centre is clearly farther away
                far = (zc(i) > zc(o) + a.behind) if i < N else np.zeros(P.shape[1], bool); far = far[:M.shape[1]]; oth[~far] |= M[i][~far]; behind += int((far & M[i].any((1, 2))).sum())
        Tw = np.einsum("tij,tjk->tik", Twc[:T], P[o, :T]); mv = np.linalg.norm(np.diff(Tw[:, :3, 3], axis=0), axis=1) < 2e-4; rest = np.zeros(P.shape[1], bool); rest[1:T] |= mv; rest[:T - 1] |= mv
        k31 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)); touch = np.array([(cv2.dilate(HM[t].astype(np.uint8), k31) > 0)[M[o, t]].sum() >= 20 if M[o, t].any() else False for t in range(M.shape[1])])
        still = rest.copy(); rest = still & ~touch                        # still = one pose over neighbouring frames; untouched as well = nobody can be squeezing it
        OC = np.array([cv2.dilate(x.astype(np.uint8), k9) > 0 for x in oth]); res = fit(o, shp, P, M, OC, K, a, rest); an, keep, ok = over_time(res, P.shape[1], a)
        moving = {t: r for t, r in res.items() if not still[t]}           # a still object keeps its one pose; its frames with a hand on it are fitted only to read the angle
        fr = sorted(res); why = dict(gain=0, angle=0, gap=0, jaw=0)
        for t in fr:
            r = res[t]
            if not r["ok"]:
                why["gain" if r["s_open"] - r["s_shut"] < a.gain else "angle" if r["th"] < np.radians(a.min_deg) else "gap" if r["npx"] < a.notch_px or r["clear"] < a.notch_clear else "jaw"] += 1
        print("  %d frames with one unchanging pose, %d of them with no hand at the object (not fitted: nobody is squeezing it)" % ((still & np.isfinite(P[o]).all((1, 2))).sum(), (rest & np.isfinite(P[o]).all((1, 2))).sum()))
        print("  %d frames fitted. Overlap with the mask (median): pose as given %.2f, best shut %.2f, best open %.2f" % (
            len(fr), np.nanmedian([res[t]["s_base"] for t in fr]), np.median([res[t]["s_shut"] for t in fr]), np.median([res[t]["s_open"] for t in fr])))
        print("  read as open on %d frames (not open: %d no gain over shut, %d angle too small, %d no see-through gap, %d a jaw not on the mask); %d kept after the run rule; %d more filled in between" % (
            ok.sum(), why["gain"], why["angle"], why["gap"], why["jaw"], keep.sum(), ((an > 0) & ~keep).sum()))
        np.savez_compressed(a.out.replace(".npz", "_fit%d.npz" % o), frames=np.array(fr), **{k_: np.array([res[t][k_] for t in fr]) for k_ in ("s_base", "s_shut", "s_open", "th", "npx", "clear", "seen", "ok")},
                            T_shut=np.array([to_pose(res[t]["shut"], shp, K) for t in fr]))
        if keep.sum() < a.min_open:
            print("  fewer than --min_open %d frames: object %d left rigid" % (a.min_open, o)); continue
        runs = np.split(np.where(an > 0)[0], np.where(np.diff(np.where(an > 0)[0]) > 1)[0] + 1)
        print("  openings: " + "; ".join("frames %d to %d, up to %.0f degrees" % (r_[0], r_[-1], np.degrees(an[r_].max())) for r_ in runs))
        if a.repose:                                                     # every fitted frame, and each rest stretch: the candidate that keeps the object the same way round over time
            Pg = P[o].copy(); rs = rest_stretches(o, shp, P, M, OC, K, still, a); pick, way = which_way(moving, keep, Pg, rs, Twc, shp, K, a.turn_cost)
            for t, Tn in pick.items():
                P[o, t] = Tn
            for i, w in way.items():
                if w:
                    F = shp.flips[w]; t0, t1, _ = rs[i]; P[o, t0:t1 + 1] = Pg[t0:t1 + 1] @ np.block([[F, (shp.c0 - F @ shp.c0)[:, None]], [np.zeros((1, 3)), np.ones((1, 1))]])
                    print("  still on frames %d to %d: turned the other way round to agree with the frames around it" % (t0, t1))
            d = [np.degrees(np.arccos(np.clip((np.trace(Pg[t, :3, :3].T @ pick[t][:3, :3]) - 1) / 2, -1, 1))) for t in pick]
            print("  pose refitted on %d frames; turned more than 90 degrees from the pose as given on %d of them" % (len(pick), (np.array(d) > 90).sum()))
        for t in np.where(an > 0)[0]:                                     # an open frame: the pose fitted with the hinged shape at the frame's final angle
            if t in res:
                r = res[t]; cx = Ctx(M[o, t], OC[t], K); st0 = r["open"] if keep[t] or not a.repose else to_state(P[o, t], shp, K)
                st, _ = compass(shp, st0[:4] + [float(an[t])], cx, False, r["zlim"], rounds=3); P[o, t] = to_pose(st, shp, K)
        if a.repose and a.smooth:                                         # each frame was fitted on its own: average out the frame-to-frame shake
            P[o] = smooth(P[o], Twc, [t for t in moving if t < T], a.smooth)
        part[o] = j["part"]; jp[o] = j["point"]; ja[o] = j["axis"]; ang[o] = an; read[o] = keep
        if a.gt:
            report_gt(a.gt, o, an, keep, T)
    out["T_cam_obj"] = P; Tw = np.full(P.shape, np.nan); Tw[:, :T] = np.einsum("tij,ntjk->ntik", Twc[:T], P[:, :T]); out["T_world_obj"] = Tw
    np.savez_compressed(a.out, joint_part=part, joint_point=jp, joint_axis=ja, joint_angle=ang, joint_read=read, **out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k_ in ("clip", "poses", "points", "masks", "out"):
        ap.add_argument("--" + k_, required=True)
    ap.add_argument("--hand_masks", default=""); ap.add_argument("--gt", default=""); ap.add_argument("--sheet", default="", help="write a side view of the split to this .png")
    ap.add_argument("--objects", default="", help="object indices, comma separated; default: every object at least --min_long times longer than wide")
    ap.add_argument("--min_long", type=float, default=2.5); ap.add_argument("--side", type=int, default=1, help="-1: take the other arm as the lever")
    ap.add_argument("--min_px", type=int, default=300); ap.add_argument("--jobs", type=int, default=min(14, os.cpu_count() or 1))
    ap.add_argument("--behind", type=float, default=0.05, help="another object's mask does not hide this one when its centre is this many metres farther from the camera")
    ap.add_argument("--gain", type=float, default=0.03); ap.add_argument("--min_deg", type=float, default=4.0); ap.add_argument("--notch_px", type=float, default=25); ap.add_argument("--notch_clear", type=float, default=0.5); ap.add_argument("--jaw_seen", type=float, default=0.6)
    ap.add_argument("--z_range", type=float, default=1.15, help="the fit may move the object nearer or farther by at most this factor")
    ap.add_argument("--repose", type=int, default=1, help="1: every fitted frame takes its fitted pose, kept the same way round over time; 0: only open frames change")
    ap.add_argument("--smooth", type=int, default=2, help="refitted poses are averaged over this many frames either side (0 = off)")
    ap.add_argument("--turn_cost", type=float, default=0.3, help="overlap a half turn between neighbouring frames must buy")
    ap.add_argument("--min_run", type=int, default=3); ap.add_argument("--carry", type=int, default=10); ap.add_argument("--min_open", type=int, default=8, help="an object read as open on fewer frames than this stays rigid")
    run(ap.parse_args())
