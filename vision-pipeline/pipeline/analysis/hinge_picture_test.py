"""Can the picture add anything to the mask for a hinged object's opening? Tested against truth before building. Nothing is built.

    python pipeline/analysis/hinge_picture_test.py <run folder> <truth sequence folder> <frames folder> [--poses obj_pose_hinge.npz] [--object 0]

obj_hinge.py asks for a see-through gap between the jaws and misses an opening where the mask shows none. Two questions:

  1. Is there a gap in the picture that the mask has filled in? Per frame the object's colours are taken from the
     inside of its mask and the background's from a ring round it (hands and other objects left out), four colour
     centres each (Lab). A pixel well inside the mask counts as background-coloured when it is nearer a background
     centre than 0.7 times its distance to an object centre. Check that the test can see a gap at all: on the frames
     the mask does read as open, the share of the pixels between the jaws (the mask's hull minus the mask) it calls
     background.
  2. Without the see-through test, do the other tests alone (open beats shut, angle, both jaws on the mask, the run
     rule) read the missed opening without reading openings that are not there? Recomputed from the per-frame scores
     obj_hinge.py saved; no new fit.

Truth (the angle between the truth's two parts) only scores.
"""
import argparse, os, sys
import cv2, numpy as np
from scipy.spatial.transform import Rotation

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("gt"); ap.add_argument("frames"); ap.add_argument("--poses", default="obj_pose_hinge.npz"); ap.add_argument("--masks", default="obj_masks_clean.npz")
ap.add_argument("--object", type=int, default=0); a = ap.parse_args(); R = a.run.rstrip("/"); o = a.object
z = np.load(os.path.join(R, a.poses), allow_pickle=True); read = z["joint_read"][o]; T = len(read); f = np.load(os.path.join(R, a.poses.replace(".npz", "_fit%d.npz" % o))); fr = f["frames"]
g = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True); ids = [str(x) for x in g["obj_ids"]]; tr = None
for i in range(len(ids)):
    for k in range(i + 1, len(ids)):
        if ids[i].rsplit("@", 1)[0] == ids[k].rsplit("@", 1)[0]:
            rel = np.einsum("tji,tjk->tik", g["obj_T_world"][i][:, :3, :3], g["obj_T_world"][k][:, :3, :3]); x = np.degrees(np.linalg.norm(Rotation.from_matrix(np.einsum("ij,tjk->tik", rel[0].T, rel)).as_rotvec(), axis=1))[:T]
            tr = x if tr is None or x.max() > tr.max() else tr
big = np.where(tr >= 10)[0]; spans = [(int(r[0]), int(r[-1])) for r in np.split(big, np.where(np.diff(big) > 15)[0] + 1)]; last = spans[-1]

print("1. Background-coloured pixels inside the mask")
M = np.load(os.path.join(R, a.masks))["masks"]; HM = np.load(os.path.join(R, "hand_masks_sam2.npz"))["masks"].any(0); el = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))  # noqa: E731
def centres(px):
    return cv2.kmeans(px.astype(np.float32), min(4, len(px)), None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5), 2, cv2.KMEANS_PP_CENTERS)[2]
def frame(t):
    m = M[o, t].astype(np.uint8); oth = HM[t].copy()
    for i in range(len(M)):
        if i != o:
            oth |= M[i, t]
    inner = cv2.erode(m, el(5)) > 0; ring = (cv2.dilate(m, el(25)) > 0) & ~(cv2.dilate(m, el(7)) > 0) & ~(cv2.dilate(oth.astype(np.uint8), el(5)) > 0)
    if inner.sum() < 60 or ring.sum() < 60:
        return None
    lab = cv2.cvtColor(cv2.imread(os.path.join(a.frames, "%04d.jpg" % t)), cv2.COLOR_BGR2LAB).astype(np.float32); co, cb = centres(lab[inner]), centres(lab[ring])
    d = lambda c: np.linalg.norm(lab[:, :, None] - c[None, None], axis=3).min(2); bg = d(cb) < 0.7 * d(co)  # noqa: E731
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); hull = np.zeros_like(m); cv2.fillConvexPoly(hull, cv2.convexHull(max(cs, key=cv2.contourArea)), 1)
    between = (cv2.erode(hull, el(3)) > 0) & ~(cv2.dilate(m, el(3)) > 0) & ~oth
    return int((bg & (cv2.erode(m, el(3)) > 0)).sum()), int(m.sum()), int(between.sum()), int((bg & between).sum())
def group(name, ts):
    r = [x for x in (frame(t) for t in ts) if x is not None]
    if r:
        r = np.array(r); print("  %-58s %3d frames: background-coloured inside the mask, median %3.0f px of %4.0f (most %3d); between the jaws (hull minus mask) %4.0f px, %2.0f%% called background" % (
            name, len(r), np.median(r[:, 0]), np.median(r[:, 1]), r[:, 0].max(), np.median(r[:, 2]), 100 * r[:, 3].sum() / max(r[:, 2].sum(), 1)))
fitted = set(int(x) for x in fr); seen = dict(zip((int(x) for x in fr), f["seen"]))
group("mask reads open (the check that a gap can be seen)", np.where(read)[0])
group("missed opening %d to %d, both jaws on the mask" % last, [t for t in range(last[0], last[1] + 1) if seen.get(t, 0) >= 0.6])
group("missed opening %d to %d, a jaw hidden" % last, [t for t in range(last[0], last[1] + 1) if t in fitted and seen[t] < 0.6])
group("held, truth under 3 degrees", [int(t) for t in fr if tr[t] < 3][::3])

print("\n2. The other tests without the see-through test (from the saved per-frame scores)")
gain = f["s_open"] - f["s_shut"]; th = np.degrees(f["th"])
def rule(g_, deg, run_, notch):
    ok = np.zeros(T, bool); ok[fr] = (gain >= g_) & (th >= deg) & (f["seen"] >= 0.6) & (((f["npx"] >= 25) & (f["clear"] >= 0.5)) | (not notch))
    keep = ok & (np.convolve(ok, np.ones(2 * run_ + 3), "same") >= run_); est = np.zeros(T); est[fr] = th; est[~keep] = 0
    row = "  gain %.2f, %d readings close together, %s: " % (g_, run_, "with see-through test" if notch else "no see-through test  ")
    row += "; ".join("truth open %d to %d: read on %2d of %2d frames" % (s[0], s[1], keep[s[0]:s[1] + 1][tr[s[0]:s[1] + 1] >= 10].sum(), (tr[s[0]:s[1] + 1] >= 10).sum()) for s in spans)
    print(row + "; read open where truth is under 3 degrees: %3d of %d frames; mean angle error %.1f (always shut %.1f)" % (keep[tr < 3].sum(), (tr < 3).sum(), np.abs(est - tr).mean(), tr.mean()))
    return keep
rule(0.03, 4, 3, True); k = rule(0.03, 4, 3, False)
for g_, r_ in ((0.05, 3), (0.03, 8), (0.05, 8), (0.07, 8)):
    rule(g_, 4, r_, False)
bad = np.where(k & (tr < 3))[0]; print("  frames read open where truth is under 3 degrees (gain 0.03, 3 readings, no see-through test): " + (", ".join("%d to %d" % (r[0], r[-1]) for r in np.split(bad, np.where(np.diff(bad) > 3)[0] + 1)) if len(bad) else "none"))
