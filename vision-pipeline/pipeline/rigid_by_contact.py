"""Rigid or deformable, from what an object does while a hand is on it. PROPOSED (the user's idea, 8 Dec).

    python pipeline/rigid_by_contact.py <run folder> [--out rigid_by_contact.json]

The user: "when ur manipulating an object and the object changes shape, then that means that its deformable. and that is
detectable." The first check (classify_objects.py, 7 Dec) compared depth points on frame pairs all over the clip and
failed: a towel lying untouched aligns with itself, a bottle turned in the hand shows a different side, and the depth
is 3 to 8 cm off. Here:

  when     only while the object is handled: frames where its mask (obj_masks_found.npz, obj_masks_big.npz) touches a
           hand mask (hand_masks_sam2.npz, grown --touch_px), runs of --min_run frames or more, gaps of --bridge closed,
           --pad frames added either side.
  what     points on the object, followed in the picture, not in depth: corners inside the mask and off the hands on
           frame t, followed to frame t + --gap with Lucas-Kanade both ways (kept when the way back lands within 1 px,
           still inside the mask and off the hands).
  test     a rigid thing moving in front of a camera moves its points by one rigid motion, so the pairs satisfy one
           essential matrix (the camera's K from inputs.json). It is fitted with RANSAC; a point more than --tol of the
           object's size (square root of its mask area) off its epipolar line is not explained. The pair's score is
           the share of points not explained.
  evidence a pair says nothing when the points just slide: if one shift, turn and zoom in the picture (a similarity)
           already explains 90% of them, a rigid thing and a cloth look the same, and the pair is left out.
  verdict  the median score over the pairs with evidence: under --rigid_below rigid, over --deform_above deformable,
           else uncertain; too few pairs (--min_pairs): no evidence.

RESULT (8 Dec) [bench, 5 tracks on the user's three iPhone clips and 12 on five OakInk2 clips, all of OakInk2's rigid]:
it does not separate the classes, so classify_objects.py reports it and the label still decides.
  the user's clips   towel 0.087, bag 0.029; laptop 0.006; eraser and bottle no evidence (4 pairs each: the hand covers them)
  OakInk2, all rigid 0.000 on six tracks, 0.021 and 0.023 on two, 0.033 (a mug), 0.053 (a box), 0.053; two with no pairs
A rigid mug and box score as high as the bag. Reasons seen: an object's mask track often holds a second thing that moves
on its own (the toothbrush in the mug); points at the hand's edge and on shadows slide; and a bag crinkles on a small
part of its area, which a rigid motion fitted to the rest calls a few outliers. With --gap 8 everything scored under
0.1 and the eraser came out highest. The thresholds below are where the laptop and the towel fall; they are not a bar.

Limits: the epipolar test lets a point move along its line, so a deformation in that one direction passes; a thing
with no texture gives no points (clear plastic, a plain cloth); a deformable thing carried without changing shape reads
rigid, which is how it behaved in that clip. Thresholds were set on the user's three iPhone clips (5 tracks).
"""
import argparse, json, os, sys
import cv2, numpy as np

LK = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))


def runs(m):
    e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return list(zip(e[::2], e[1::2]))


def handled_frames(M, HM, touch_px=15, min_px=300, min_run=8, bridge=10, pad=10):
    T = len(M); ker = np.ones((2 * touch_px + 1, 2 * touch_px + 1), np.uint8); h = np.zeros(T, bool)
    for t in range(min(T, len(HM))):
        if M[t].sum() >= min_px and HM[t].any():
            h[t] = bool((cv2.dilate(M[t].astype(np.uint8), ker).astype(bool) & HM[t]).any())
    for s, e in runs(~h):                                                   # close short gaps inside a handling
        if 0 < s and e < T and e - s <= bridge:
            h[s:e] = True
    out = np.zeros(T, bool)
    for s, e in runs(h):
        if e - s >= min_run:
            out[max(0, s - pad):min(T, e + pad)] = True
    return out, [(int(s), int(e)) for s, e in runs(h) if e - s >= min_run]


def pair_score(g0, g1, m0, m1, h0, h1, K, tol, max_pts=400, tol_px=1.0):
    """-> (share of points one rigid motion does not explain, points, share a picture similarity explains) or None"""
    ker = np.ones((5, 5), np.uint8); size = float(np.sqrt(m0.sum()))
    ok0 = cv2.erode(m0.astype(np.uint8), ker) & ~cv2.dilate(h0.astype(np.uint8), np.ones((9, 9), np.uint8))
    p = cv2.goodFeaturesToTrack(g0, maxCorners=max_pts, qualityLevel=0.005, minDistance=4, mask=ok0)
    if p is None or len(p) < 25:
        return None
    q, st, _ = cv2.calcOpticalFlowPyrLK(g0, g1, p, None, **LK); r, st2, _ = cv2.calcOpticalFlowPyrLK(g1, g0, q, None, **LK)
    p, q, r = p[:, 0], q[:, 0], r[:, 0]; H, W = m1.shape
    qi = np.round(q).astype(int); inb = (qi[:, 0] >= 0) & (qi[:, 0] < W) & (qi[:, 1] >= 0) & (qi[:, 1] < H); qi = np.clip(qi, 0, [W - 1, H - 1])
    m1d = cv2.dilate(m1.astype(np.uint8), ker).astype(bool); h1d = cv2.dilate(h1.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    keep = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm(r - p, axis=1) < 1.0) & inb & m1d[qi[:, 1], qi[:, 0]] & ~h1d[qi[:, 1], qi[:, 0]]
    p, q = p[keep], q[keep]
    if len(p) < 25:
        return None
    thr = max(tol_px, tol * size)
    A, inl = cv2.estimateAffinePartial2D(p, q, method=cv2.RANSAC, ransacReprojThreshold=thr)
    sim = float(inl.mean()) if inl is not None else 0.0
    E, inl = cv2.findEssentialMat(p, q, K, method=cv2.RANSAC, prob=0.999, threshold=thr)
    if E is None or inl is None:
        return None
    return 1.0 - float(inl.mean()), int(len(p)), sim


def check_track(M, HM, gray, K, a):
    use, segs = handled_frames(M, HM, a.touch_px, a.min_px, a.min_run, a.bridge, a.pad)
    sc, npt, skipped = [], [], 0
    for t in np.where(use)[0][::a.step]:
        u = t + a.gap
        if u >= len(M) or not use[u] or M[t].sum() < a.min_px or M[u].sum() < a.min_px:
            continue
        r = pair_score(gray[t], gray[u], M[t], M[u], HM[t], HM[u], K, a.tol, tol_px=a.tol_px)
        if r is None:
            continue
        if r[2] >= a.slide:                                                 # the points only slide in the picture: no evidence either way
            skipped += 1; continue
        sc.append(r[0]); npt.append(r[1])
    res = dict(handled_frames=int(use.sum()), handlings=segs[:20], pairs=len(sc), pairs_only_sliding=skipped,
               score_median=round(float(np.median(sc)), 3) if sc else None, score_p25=round(float(np.percentile(sc, 25)), 3) if sc else None,
               score_p75=round(float(np.percentile(sc, 75)), 3) if sc else None, score_p90=round(float(np.percentile(sc, 90)), 3) if sc else None,
               share_over_02=round(float((np.array(sc) > 0.2).mean()), 3) if sc else None, points_median=int(np.median(npt)) if npt else 0)
    if len(sc) < a.min_pairs:
        res["verdict"] = "no evidence"
    else:
        res["verdict"] = "rigid" if res["score_median"] < a.rigid_below else "deformable" if res["score_median"] > a.deform_above else "uncertain"
    return res


def load_gray(run, shape, T):
    cap = cv2.VideoCapture(os.path.join(run, "video.mp4")); out = []
    while len(out) < T:
        ok, im = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); out.append(cv2.resize(g, (shape[1], shape[0])) if g.shape != tuple(shape) else g)
    return out, (int(cap.get(3)), int(cap.get(4)))


def add_args(ap):
    ap.add_argument("--gap", type=int, default=20); ap.add_argument("--step", type=int, default=3); ap.add_argument("--tol", type=float, default=0.015); ap.add_argument("--tol_px", type=float, default=2.0)
    ap.add_argument("--touch_px", type=int, default=15); ap.add_argument("--min_px", type=int, default=300); ap.add_argument("--min_run", type=int, default=8)
    ap.add_argument("--bridge", type=int, default=10); ap.add_argument("--pad", type=int, default=10); ap.add_argument("--slide", type=float, default=0.9)
    ap.add_argument("--min_pairs", type=int, default=6); ap.add_argument("--rigid_below", type=float, default=0.02); ap.add_argument("--deform_above", type=float, default=0.03)


def run_check(run, a, log=print):
    """-> {track id: result}; tracks as classify_objects.py names them (found_<i>, big_<i>)"""
    tracks = []
    for f, pre in (("obj_masks_found.npz", "found_"), ("obj_masks_big.npz", "big_")):
        if os.path.exists(os.path.join(run, f)):
            tracks += [(pre + str(i), m) for i, m in enumerate(np.load(os.path.join(run, f))["masks"])]
    if not tracks or not os.path.exists(os.path.join(run, "hand_masks_sam2.npz")):
        return {}
    HM = np.load(os.path.join(run, "hand_masks_sam2.npz"))["masks"].any(0); shape = tracks[0][1].shape[1:]; T = min(len(HM), len(tracks[0][1]))
    gray, vsize = load_gray(run, shape, T); T = min(T, len(gray))
    fx, fy, cx, cy = json.load(open(os.path.join(run, "inputs.json")))["K"]; sx, sy = shape[1] / vsize[0], shape[0] / vsize[1]
    K = np.array([[fx * sx, 0, cx * sx], [0, fy * sy, cy * sy], [0, 0, 1.0]])
    if HM.shape[1:] != tuple(shape):
        return {}
    out = {}
    for tid, M in tracks:
        out[tid] = check_track(M[:T], HM[:T], gray, K, a)
        r = out[tid]; log("%-8s %-11s score %s (p25 %s, p75 %s, p90 %s, over 0.2: %s) over %d pairs, %d only sliding; handled on %d frames, %d points" % (
            tid, r["verdict"], r["score_median"], r["score_p25"], r["score_p75"], r["score_p90"], r["share_over_02"], r["pairs"], r["pairs_only_sliding"], r["handled_frames"], r["points_median"]))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--out", default="rigid_by_contact.json"); add_args(ap); a = ap.parse_args()
    res = run_check(a.run.rstrip("/"), a)
    json.dump(dict(tracks=res, args={k: v for k, v in vars(a).items() if k not in ("run", "out")}, source="rigid_by_contact.py (Proposed)"),
              open(os.path.join(a.run, a.out), "w"), indent=1)
