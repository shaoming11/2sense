"""Size each drawn hand to its SAM 2 hand mask, in a measure-resize-measure loop. PROPOSED. CPU.

    python pipeline/hand_mask_size.py --clip clip_final_mano --hand_masks hand_masks_sam2.npz --mano <MANO folder> --out <clip out>
                                      [--obj_masks obj_masks_meshed.npz --obj_poses <kept poses>] [--shift 0] [--gt <sequence folder>]

Why: nothing in the hand chain looks at the hand's mask, and the drawn mesh comes out beside the hand in the
picture, or smaller or larger than it (5 Dec, the user's overlays). The hand's shape is given, so a mesh that draws
too small is moved nearer, not made bigger.

Measure, per hand per frame that has a mesh and a mask:
  * the mesh's outline is drawn; mask and outline are both cut at the mesh's wrist line (through the drawn wrist,
    square to wrist -> middle knuckle), because the mask runs on down the wrist and the mesh stops there. An area
    ratio without that cut reads the hand 15 to 25% too near (5 Dec dead end);
  * under an object mask or the other hand's mask no hand mask is expected (a held object hides part of the hand), and
    outline drawn there costs half: when it was free, the fit grew the mesh 30 to 40% over a tablecloth track. Tracks the
    clean-up dropped (--obj_poses) and masks over --max_obj_area of the image are not objects. Everything outside the
    image is left out of both;
  * a scale about the hand's drawn centre and a shift in the image are searched (coarse grid, then two finer ones)
    for the most overlap (intersection over union) of the scaled, shifted outline with the cut mask. The cut line
    moves with the outline. Scale and shift are fitted together: an outline that sits beside its mask would
    otherwise read as the wrong size.
  * a frame counts only if the fitted overlap reaches --min_iou (below that the finger pose is too unlike the mask,
    or the mesh is drawn too far from the mask for the search to reach). Hands cut by the image border count too:
    their fits agree with the whole-hand frames next to them within about 15% (--max_border_px keeps them out).
Resize: the per-frame scale is median-filtered and smoothed over time and applied by moving the hand along the
camera ray through its centre: distance / scale. The fitted image shift is applied too, at the new distance
(--shift 0 leaves it out: the mesh then has the mask's size but can sit 5 to 20 px beside it). Frames with no
measure: between two measured frames at most --gap apart the change is carried (straight line); elsewhere it fades
to nothing over --carry frames. It is not held further: a scale held 60 frames back from a fast-changing stretch
drew a hand 20% too big (5 Dec, scene_03 A007). Finger pose, wrist rotation and shape stay.
Then it measures again, up to --rounds times, stopping when the scale left over is within --tol of 1.

Writes the clip with hand_transl and hand_joints moved (MANO parameters and joints stay in step), and
<out>/hand_mask_size.npz: scale (2, T) applied in all, shift_px (2, T, 2), measured (2, T), and the fitted scale
and as-drawn overlap before and after. --gt prints the joint error in the camera frame before and after; it is
for the notebook, the test of this step is the match to the mask.
Limits: frames with no usable mask are only changed near a measured frame; a mesh drawn far from its mask is not
pulled onto it; a hand whose finger pose is wrong still matches badly. Matching the mask is not the same as the
true distance: on the two clips this was built on, a mesh the size of its mask sits 5% (A004) and 15% (A007) farther
than the true hand, so either the given hand shape is bigger than the hand in the picture or the truth is off there.
"""
import argparse, copy, os, sys
import multiprocessing as mp
import numpy as np, cv2
from scipy.ndimage import gaussian_filter1d

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

WRIST, KNUCKLE = 0, 9


def project(X, K):
    uv = X @ K.T
    return uv[:, :2] / uv[:, 2:]


class Frame:
    """One hand on one frame, cropped and shrunk to a small window: the outline, the mask, where they may be compared."""

    def __init__(self, v, j, faces, K, M, X, xw=0.5, max_side=150):
        self.ok = False
        if not (np.isfinite(v).all() and np.isfinite(j).all()) or (v[:, 2] < 0.05).any():
            return
        H, W = M.shape; uv = project(v, K); ju = project(j, K)
        ys, xs = np.where(M)
        if len(xs) < 300 or np.linalg.norm(ju[KNUCKLE] - ju[WRIST]) < 12:
            return
        lo = np.minimum(uv.min(0), [xs.min(), ys.min()]); hi = np.maximum(uv.max(0), [xs.max(), ys.max()]); pad = 0.45 * (hi - lo).max()
        lo = np.floor(lo - pad); hi = np.ceil(hi + pad); g = min(1.0, max_side / (hi - lo).max()); w, h = (np.ceil((hi - lo) * g)).astype(int)
        if (hi - lo).max() > 4000:
            return
        A = np.array([[g, 0, -lo[0] * g], [0, g, -lo[1] * g]])        # image pixels -> window pixels
        self.S = np.zeros((h, w), np.uint8); cv2.fillPoly(self.S, list(np.round((uv - lo) * g).astype(np.int32)[faces]), 1)
        self.M = cv2.warpAffine(M.astype(np.uint8), A, (w, h), flags=cv2.INTER_NEAREST).astype(bool)
        inimg = cv2.warpAffine(np.ones((H, W), np.uint8), A, (w, h), flags=cv2.INTER_NEAREST).astype(bool)
        other = cv2.warpAffine(X.astype(np.uint8), A, (w, h), flags=cv2.INTER_NEAREST).astype(bool)
        self.valid = inimg & ~other; self.other = inimg & other; self.xw = xw
        n = int(np.ceil(3 * g)) + 1; self.rim = ~cv2.erode(np.pad(inimg, 1).astype(np.uint8), np.ones((2 * n + 1, 2 * n + 1), np.uint8))[1:-1, 1:-1].astype(bool)   # outside the image or within about 3 px of its border
        self.g = g; self.c = (ju.mean(0) - lo) * g; self.w0 = (ju[WRIST] - lo) * g
        d = ju[KNUCKLE] - ju[WRIST]; self.d = d / np.linalg.norm(d)
        gy, gx = np.mgrid[0:h, 0:w]; self.along = gx * self.d[0] + gy * self.d[1]    # how far along wrist -> knuckle each pixel is
        self.L = float(np.sqrt(max(self.S.sum(), 1))); self.size = (w, h)
        self.ok = (self.S.astype(bool) & inimg).sum() >= 150 and (self.M & self.valid).sum() >= 300

    def overlap(self, s, dx, dy):
        """Intersection over union of the outline scaled by s about the hand's centre and shifted (window pixels), against the mask, both cut at the wrist line."""
        c = self.c; S = cv2.warpAffine(self.S, np.array([[s, 0, c[0] * (1 - s) + dx], [0, s, c[1] * (1 - s) + dy]]), self.size, flags=cv2.INTER_NEAREST).astype(bool)
        w = c + s * (self.w0 - c) + (dx, dy); keep = self.valid & (self.along >= w @ self.d)
        u = ((S | self.M) & keep).sum() + self.xw * (S & self.other & (self.along >= w @ self.d)).sum()   # outline over an object: part cost (it may be hidden there, or just too big)
        return ((S & self.M) & keep).sum() / u if u else 0.0

    def area_ratio(self):
        """Width ratio from areas with no wrist cut: the measure that reads too near. Printed only."""
        a = (self.S.astype(bool) & self.valid).sum()
        return float(np.sqrt((self.M & self.valid).sum() / a)) if a else np.nan

    def fit(self, smin, smax, max_shift):
        """(scale, du, dv in image pixels, overlap as drawn, overlap fitted, mask pixels at the image border)."""
        L = self.L; best = (-1.0, 1.0, 0.0, 0.0)
        grids = [(np.geomspace(smin, smax, 11), np.arange(-4, 5) * max_shift / 4), (np.geomspace(0.92, 1 / 0.92, 7), np.arange(-4, 5) * 0.025), (np.array([0.98, 0.99, 1, 1.01, 1.02]), np.arange(-2, 3) * 0.01)]
        s0, x0, y0 = 1.0, 0.0, 0.0
        for n, (ss, sh) in enumerate(grids):
            for s in (ss if n == 0 else s0 * ss):
                if not smin <= s <= smax:
                    continue
                for dx in x0 + sh * L:
                    for dy in y0 + sh * L:
                        q = self.overlap(s, dx, dy) - 0.03 * (dx * dx + dy * dy) / L ** 2 - 0.01 * np.log(s) ** 2    # the small costs only break ties
                        if q > best[0]:
                            best = (q, s, dx, dy)
            _, s0, x0, y0 = best
        cut = (self.M & self.rim & (self.along >= (self.c + s0 * (self.w0 - self.c) + (x0, y0)) @ self.d)).sum() / self.g ** 2   # mask pixels at the image border, on the hand side of the wrist line
        return s0, x0 / self.g, y0 / self.g, self.overlap(1.0, 0.0, 0.0), self.overlap(s0, x0, y0), cut


_G = {}


def _one(ht):
    h, t = ht; Vc, Jc, faces, K, HM, X, a = _G["args"]
    f = Frame(Vc[h][t], Jc[h, t], faces[h], K, HM[h, t], (X[t] | HM[1 - h, t]) & ~HM[h, t], a.obj_weight)
    return (h, t) + (f.fit(a.smin, a.smax, a.max_shift) + (f.area_ratio(),) if f.ok else ())


def measure(Vc, Jc, faces, K, HM, X, a):
    """Per hand per frame: fitted scale, shift (2), overlap as drawn, overlap fitted, mask pixels at the border, uncut area ratio. NaN where there is nothing to measure."""
    T = Vc[0].shape[0]; out = np.full((2, T, 7), np.nan); _G["args"] = (Vc, Jc, faces, K, HM, X, a)
    todo = [(h, t) for h in (0, 1) for t in range(min(T, HM.shape[1])) if HM[h, t].sum() >= a.min_px and np.isfinite(Vc[h][t]).all()]
    with mp.get_context("fork").Pool(a.jobs) as pool:               # forked after _G is set, so the arrays are shared, not copied
        for r in pool.imap_unordered(_one, todo, chunksize=4):
            if len(r) > 2:
                out[r[0], r[1]] = r[2:]
    return out


def usable(m, a):
    """A measure counts when the fitted outline overlaps the cut mask well (and, with --max_border_px, the hand is whole in the image)."""
    return np.isfinite(m[..., 0]) & (m[..., 4] >= a.min_iou) & (m[..., 5] <= a.max_border_px)


def smooth(x, ok, T, med=4, sigma=2.0):
    """Median over the measured frames within +-med, a straight line across frames with no measure, then a light blur."""
    k = np.where(ok)[0]
    if not len(k):
        return np.zeros((T,) + x.shape[1:])
    m = np.array([np.median(x[k[(k >= t - med) & (k <= t + med)]], 0) for t in k]); tt = np.arange(T)
    full = np.stack([np.interp(tt, k, m[:, i]) for i in range(m.shape[1])], 1) if m.ndim == 2 else np.interp(tt, k, m)
    return gaussian_filter1d(full, sigma, axis=0, mode="nearest")


def run(a):
    import render_compare as rc
    meta, c, Vc, faces = rc.clip_vertices(a.clip, a.mano); K = c["cam_K"]; Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = meta["n_frames"]
    Jc = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], c["hand_joints"]) + Tcw[None, :, None, :3, 3]; have = np.isfinite(c["hand_joints"]).all((2, 3))
    HM = np.load(a.hand_masks)["masks"]; H, W = HM.shape[2:]; X = np.zeros((T, H, W), bool)
    if a.obj_masks and os.path.exists(a.obj_masks):
        om = np.load(a.obj_masks)["masks"]; n = min(T, om.shape[1]); keep = np.ones(len(om), bool)
        if a.obj_poses and os.path.exists(a.obj_poses):               # a track the clean-up dropped (no pose on any frame) is not an object
            P = np.load(a.obj_poses)["T_cam_obj"]; keep[:len(P)] = np.isfinite(P).any((1, 2, 3))[:len(om)]
        for o in np.where(keep)[0]:
            X[:n] |= om[o, :n] & (om[o, :n].sum((1, 2)) <= a.max_obj_area * H * W)[:, None, None]   # a mask that large is a surface (cloth, mat), not something held
    Jc0 = Jc.copy(); scale = np.ones((2, T)); shift = np.zeros((2, T, 2)); first = None

    def report(tag, m):
        for h in (0, 1):
            ok = usable(m[h], a)
            if ok.any():
                s = m[h, ok, 0]; d = np.linalg.norm(m[h, ok, 1:3], axis=1)
                print("  %s %-5s %4d frames: mask / mesh size p10 %.2f median %.2f p90 %.2f | overlap as drawn %.2f | shift %.0f px | uncut area ratio %.2f" % (
                    tag, clipdata.HAND_ORDER[h], ok.sum(), np.percentile(s, 10), np.median(s), np.percentile(s, 90), np.median(m[h, ok, 3]), np.median(d), np.nanmedian(m[h, ok, 6])))
    for rnd in range(a.rounds + 1):
        m = measure(Vc, Jc, faces, K, HM, X, a)
        if first is None:
            first = m; print("hand mask size: as the clip came"); report("before", m)
        ok = usable(m, a); left = np.abs(np.log(m[..., 0][ok])); px = np.linalg.norm(m[..., 1:3][ok], axis=1)
        done = rnd == a.rounds or not ok.any() or (np.median(left) < a.tol and np.percentile(left, 90) < 3 * a.tol and (not a.shift or np.median(px) < 3))
        if done:
            print("hand mask size: after %d round%s" % (rnd, "" if rnd == 1 else "s")); report("after ", m); break
        for h in (0, 1):
            if not ok[h].any():
                continue
            k = np.where(ok[h])[0]; tt = np.arange(T); i = np.clip(np.searchsorted(k, tt), 1, max(len(k) - 1, 1)); inside = (len(k) > 1) & (tt >= k[0]) & (tt <= k[-1]) & (k[np.minimum(i, len(k) - 1)] - k[i - 1] <= a.gap)
            near = np.abs(tt[:, None] - k[None]).min(1); fade = np.where(inside, 1.0, np.clip(1 - near / a.carry, 0, 1))   # between two measured frames a short gap apart: carried; otherwise fading to no change
            s = np.exp(smooth(np.log(m[h, :, 0]), ok[h], T) * fade); cen = Jc[h].mean(1); move = cen * (1 / s - 1)[:, None]      # along the ray through the hand's centre
            if a.shift:
                d = smooth(m[h, :, 1:3], ok[h], T) * fade[:, None]
                z = cen[:, 2] / s; move[:, 0] += d[:, 0] * z / K[0, 0]; move[:, 1] += d[:, 1] * z / K[1, 1]; shift[h] += d
            move[~have[h]] = 0; scale[h] *= np.where(have[h], s, 1.0)
            Vc[h] = Vc[h] + move[:, None]; Jc[h] = Jc[h] + move[:, None]
    out = {k: v.copy() for k, v in c.items()}; dw = np.einsum("tij,htj->hti", Twc[:, :3, :3], np.nan_to_num(Jc - Jc0).mean(2))
    out["hand_joints"] = c["hand_joints"] + dw[:, :, None]; out["hand_transl"] = c["hand_transl"] + dw
    meta = copy.deepcopy(meta); mk = usable(first, a)
    meta["hand_mask_size"] = {"masks": os.path.basename(a.hand_masks), "measured_hand_frames": int(mk.sum()), "shift_applied": bool(a.shift),
                              "note": "hand_transl and hand_joints moved along the camera ray so the drawn mesh is the size of its SAM 2 mask; rotation, finger pose and shape unchanged"}
    clipdata.save(a.out, meta, out)
    np.savez_compressed(os.path.join(a.out, "hand_mask_size.npz"), scale=scale, shift_px=shift, measured=mk, fit_before=first[..., 0], iou_before=first[..., 3], fit_after=m[..., 0], iou_after=m[..., 3], border_px=first[..., 5])
    for f in ("stage5_labels.npz", "fit_mano_joints.npz"):
        if os.path.exists(os.path.join(a.clip, f)):
            np.savez_compressed(os.path.join(a.out, f), **np.load(os.path.join(a.clip, f)))
    for e in clipdata.validate(a.out)[0]:
        print("ERROR: " + e)
    for h in (0, 1):
        if have[h].any():
            z0 = Jc0[h, have[h], :, 2].mean(1); z1 = Jc[h, have[h], :, 2].mean(1); acc = lambda J: 1000 * np.nanmedian(np.linalg.norm(np.diff(J[h].mean(1), 2, axis=0), axis=1))  # noqa: E731
            print("  %-5s distance now / before: median %.2f (p10 %.2f, p90 %.2f); centre's second difference %.1f -> %.1f mm per frame squared" % (
                clipdata.HAND_ORDER[h], np.median(z1 / z0), np.percentile(z1 / z0, 10), np.percentile(z1 / z0, 90), acc(np.where(have[..., None, None], Jc0, np.nan)), acc(np.where(have[..., None, None], Jc, np.nan))))
    if a.gt:
        gt = np.load(a.gt + "/gt.npz"); G = gt["cam_T_cam_world"]; n = min(T, len(G)); Jw = gt["hand_joints_world"][:, :n]
        Jt = np.einsum("tij,htnj->htni", G[:n, :3, :3], np.nan_to_num(Jw)) + G[None, :n, None, :3, 3]; okg = np.isfinite(Jw).all((2, 3)) & have[:, :n]
        for name, sel in (("measured frames", okg & mk[:, :n]), ("all frames", okg)):
            if sel.any():
                e0 = 1000 * np.linalg.norm(Jc0[:, :n][sel] - Jt[sel], axis=2).mean(1); e1 = 1000 * np.linalg.norm(Jc[:, :n][sel] - Jt[sel], axis=2).mean(1)
                r0 = Jc0[:, :n][sel][..., 2].mean(1) / Jt[sel][..., 2].mean(1); r1 = Jc[:, :n][sel][..., 2].mean(1) / Jt[sel][..., 2].mean(1)
                print("  truth, %-15s %5d: joint error mm mean %.0f -> %.0f, median %.0f -> %.0f | distance / true median %.2f -> %.2f" % (name, sel.sum(), e0.mean(), e1.mean(), np.median(e0), np.median(e1), np.median(r0), np.median(r1)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "hand_masks", "mano", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--obj_masks", default="", help="object masks (N, T, H, W): the mask is not expected under them, and outline drawn over them costs --obj_weight"); ap.add_argument("--gt", default="")
    ap.add_argument("--obj_poses", default="", help="object pose file: tracks with no pose on any frame (dropped by the clean-up) are left out of --obj_masks")
    ap.add_argument("--obj_weight", type=float, default=0.5); ap.add_argument("--max_obj_area", type=float, default=0.08, help="an object mask covering more than this share of the image on a frame is a surface and is ignored there")
    ap.add_argument("--shift", type=int, default=1, help="1 = also apply the fitted image shift (sideways move at the new distance); 0 = distance only")
    ap.add_argument("--rounds", type=int, default=3); ap.add_argument("--tol", type=float, default=0.03, help="stop when the median scale left over is within this of 1")
    ap.add_argument("--min_px", type=int, default=500); ap.add_argument("--min_iou", type=float, default=0.5, help="a frame's measure counts only if the fitted outline overlaps the cut mask this much")
    ap.add_argument("--smin", type=float, default=0.6); ap.add_argument("--smax", type=float, default=1.67); ap.add_argument("--max_shift", type=float, default=0.4, help="largest shift searched, in hand sizes (square root of the outline's area)")
    ap.add_argument("--max_border_px", type=float, default=1e9, help="a frame's measure counts only if at most this many mask pixels, on the hand side of the wrist line, lie within 3 px of the image border. 20 = whole hands only; default: no limit")
    ap.add_argument("--jobs", type=int, default=min(16, os.cpu_count() or 1))
    ap.add_argument("--carry", type=int, default=15, help="frames over which the change fades to nothing away from a measured frame")
    ap.add_argument("--gap", type=int, default=30, help="between two measured frames at most this far apart the change is carried in full (straight line)")
    run(ap.parse_args())
