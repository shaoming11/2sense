"""Two other sources for a hinged object's opening angle, tested against truth before building either. Neither is built.

    python pipeline/analysis/hinge_other_sources.py <run folder> <truth sequence folder> [--poses obj_pose_hinge.npz] [--object 0] [--hand 1] [--other 4]

obj_hinge.py reads the angle from the mask and misses a squeeze whose gap the mask does not show. Tested here:

  1. The holding hand's squeeze. Feature: thumb tip to a fingertip (index, middle, ring or little; the one that follows
     the mask-read angle best on the calibration frames). Calibration: the frames obj_hinge.py read as open, and the
     fitted frames it read as shut in the 25 frames before the first of them. A line is fitted there and applied to
     every held frame. Run twice: with the clip's hand track, and with the truth's hand joints as an upper bound
     (what a perfect hand track would give; not usable in the pipeline).
  2. The object the jaws hold (--other). When it stops touching the hinged object's mask the jaws must have opened.
     Printed: the stretches where the two masks touch, to compare the end of the last one with truth's opening.

Truth (the angle between the truth's two parts of the same object) only scores; nothing is calibrated on it.
The thumb-to-fingertip family was picked after looking at which joint distances follow the truth angle on this clip.
"""
import argparse, os, sys
import cv2, numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("gt"); ap.add_argument("--poses", default="obj_pose_hinge.npz"); ap.add_argument("--clip", default="clip_final_mano_sized")
ap.add_argument("--masks", default="obj_masks_clean.npz"); ap.add_argument("--object", type=int, default=0); ap.add_argument("--hand", type=int, default=1); ap.add_argument("--other", type=int, default=4)
a = ap.parse_args(); R = a.run.rstrip("/")
z = np.load(os.path.join(R, a.poses), allow_pickle=True); ang = np.degrees(z["joint_angle"][a.object]); read = z["joint_read"][a.object]; T = len(ang); t = np.arange(T)
fz = np.load(os.path.join(R, a.poses.replace(".npz", "_fit%d.npz" % a.object))); fitted = np.zeros(T, bool); fitted[fz["frames"]] = True
g = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True); ids = [str(x) for x in g["obj_ids"]]; tr = None
for i in range(len(ids)):                                              # the truth pair of parts that opens the most
    for k in range(i + 1, len(ids)):
        if ids[i].rsplit("@", 1)[0] == ids[k].rsplit("@", 1)[0]:
            rel = np.einsum("tji,tjk->tik", g["obj_T_world"][i][:, :3, :3], g["obj_T_world"][k][:, :3, :3])
            x = np.degrees(np.linalg.norm(Rotation.from_matrix(np.einsum("ij,tjk->tik", rel[0].T, rel)).as_rotvec(), axis=1))[:T]
            if tr is None or x.max() > tr.max():
                tr = x
big = np.where(tr >= 10)[0]; spans = [(int(r[0]), int(r[-1])) for r in np.split(big, np.where(np.diff(big) > 15)[0] + 1)]
print("truth open 10 degrees or more on: " + ", ".join("%d to %d" % s for s in spans)); print("mask-read openings (obj_hinge.py): frames %d to %d, median %.1f degrees, truth on those frames %.1f" % (
    np.where(read)[0][0], np.where(read)[0][-1], np.median(ang[read]), tr[read].mean()))

print("\n1. The holding hand's squeeze")
_, c = clipdata.load(os.path.join(R, a.clip)); first = np.where(read)[0][0]; has = np.where(np.isfinite(z["T_cam_obj"][a.object]).all((1, 2)) & fitted)[0]; lo, hi = has[0], has[-1]
rows = [("all held frames with a hand reading", (t >= lo) & (t <= hi))] + [("truth open 10+, frames %d to %d" % s, (t >= s[0]) & (t <= s[1]) & (tr >= 10)) for s in spans]
if len(spans) >= 2:
    rows += [("the hold between them", (t > spans[0][1] + 10) & (t < spans[1][0] - 10)), ("after the last, to frame %d" % hi, (t > spans[-1][1] + 10) & (t <= hi))]
for name, J, obs in (("the clip's hand track", c["hand_joints"][a.hand][:T], c["hand_source"][a.hand][:T] >= clipdata.OBSERVED_FROM),
                     ("truth hand joints (upper bound)", np.load(os.path.join(a.gt, "gt.npz"))["hand_joints_world"][a.hand][:T], np.ones(T, bool))):
    F = np.stack([1000 * np.linalg.norm(J[:, 4] - J[:, b], axis=1) for b in (8, 12, 16, 20)], 1); ok = np.isfinite(F).all(1) & obs
    shut = fitted & ~read & (t < first) & (t >= first - 25) & ok; opn = read & ok; cal = shut | opn
    cc = [abs(np.corrcoef(F[cal, i], ang[cal])[0, 1]) for i in range(4)]; i = int(np.argmax(cc)); w = np.linalg.lstsq(np.stack([F[cal, i], np.ones(cal.sum())], 1), ang[cal], rcond=None)[0]
    pred = np.clip(w[0] * F[:, i] + w[1], 0, 33); pred[~ok] = np.nan
    print("  %s: %d open and %d shut calibration frames; thumb tip to joint %d (|r| %.2f there); angle = %.2f * mm + %.1f" % (name, opn.sum(), shut.sum(), (8, 12, 16, 20)[i], cc[i], w[0], w[1]))
    for lab, m in rows:
        m = m & ok
        if m.sum():
            print("    %-36s %3d frames: truth %4.1f | hand reads %4.1f, error %4.1f | mask only, error %4.1f | always shut, error %4.1f" % (
                lab, m.sum(), tr[m].mean(), np.nanmean(pred[m]), np.abs(pred[m] - tr[m]).mean(), np.abs(ang[m] - tr[m]).mean(), tr[m].mean()))

print("\n2. The object in the jaws (track %d)" % a.other)
M = np.load(os.path.join(R, a.masks))["masks"]; k9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
on = np.array([(cv2.dilate(M[a.object, x].astype(np.uint8), k9) > 0)[M[a.other, x]].sum() >= 10 for x in range(min(T, M.shape[1]))]); idx = np.where(on)[0]
runs = [r for r in (np.split(idx, np.where(np.diff(idx) > 8)[0] + 1) if len(idx) else []) if len(r) >= 5]
print("  its mask touches the hinged object's mask on frames: " + ", ".join("%d to %d" % (r[0], r[-1]) for r in runs))
if runs and spans:
    pk = spans[-1][0] + int(np.argmax(tr[spans[-1][0]:spans[-1][1] + 1]))
    print("  last touch frame %d; truth's last opening runs %d to %d and is widest (%.0f degrees) at frame %d: the masks part %d frames before the widest point, %d before the jaws shut" % (
        runs[-1][-1], spans[-1][0], spans[-1][1], tr[pk], pk, pk - runs[-1][-1], spans[-1][1] - runs[-1][-1]))
    print("  mask area of track %d every 10 frames from the last touch: %s" % (a.other, " ".join(str(int(M[a.other, x].sum())) for x in range(runs[-1][-1] - 20, min(T, runs[-1][-1] + 70), 10))))
