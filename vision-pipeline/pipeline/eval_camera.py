"""Score a camera path against ground truth: the rows of spec step 1.1.

    python pipeline/eval_camera.py <root> <file name in each sequence folder> [sequence ...]

The file is an npz with cam_T_world_cam (T, 4, 4), camera to world, one pose per video frame (NaN
where the candidate gave none); a clip folder (clip.npz) works too. Printed per sequence: path
error after a rigid fit and after a fit with scale (mm, RMS), the fitted scale (1.0 = right size),
relative rotation error per frame, the share of frames with a pose. Bar: rigid error under 30 mm
and scale within 0.8 to 1.2.
"""
import glob, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world_metrics  # noqa: E402

root, name, only = sys.argv[1], sys.argv[2], sys.argv[3:]
ok_n = n = 0
for d in sorted(glob.glob(root + "/*__*/")):
    s = os.path.basename(d.rstrip("/")); f = d + name
    if (only and s not in only) or not os.path.exists(f):
        continue
    P = np.load(f + "/clip.npz" if os.path.isdir(f) else f)["cam_T_world_cam"]; G = np.linalg.inv(np.load(d + "gt.npz")["cam_T_cam_world"])
    T = min(len(P), len(G)); m = np.isfinite(P[:T]).all((1, 2)) & np.isfinite(G[:T]).all((1, 2))
    r = world_metrics.camera_rows(G[:T][m], P[:T][m]); good = r["ate_rigid_mm"] < 30 and 0.8 <= r["scale_pred_to_gt"] <= 1.2; n += 1; ok_n += good
    print("%-34s path %.2f m | rigid %6.1f mm | with scale %6.1f mm | scale %.3f | rotation %.3f deg/frame | frames with a pose %.0f%% | bar %s" % (
        s, r["path_length_m"], r["ate_rigid_mm"], r["ate_sim_mm"], r["scale_pred_to_gt"], r["rot_rel_deg_per_frame"], 100 * m.mean(), "met" if good else "missed"))
print("bar met on %d of %d sequences" % (ok_n, n))
