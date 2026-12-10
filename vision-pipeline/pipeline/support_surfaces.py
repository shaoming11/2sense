"""Stage 4.5: the support surface, from the plane fitted to feature-track points (stage 1.5's fit). PROPOSED.

    python pipeline/support_surfaces.py --tracks gravity_tracks.npz --out support.npz [--gt <sequence folder>]

On table-top clips the largest plane in the feature tracks is the table. Writes the plane in the
clip's world: normal (3,), d (points x on it satisfy normal.x + d = 0), and floor_d when stage 1.6
found a floor. One surface only: a second one (a shelf) is not looked for.
--gt: tilt against the true up, and the height of the plane against the true table, taken as the
lowest surface point of each object on its first frame (objects start resting on the table); median.
"""
import argparse
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("--tracks", required=True); ap.add_argument("--out", required=True); ap.add_argument("--gt", default=""); ap.add_argument("--gt_up", nargs=3, type=float, default=[0, 1, 0])
ap.add_argument("--clip", default="", help="the clip the tracks were fitted on (needed with --gt to move truth into its world)")
a = ap.parse_args(); g = np.load(a.tracks); n, d = g["up_world_fused"], float(g["plane_d_world"])
fl = float(g["floor_below_plane_m"]) if "floor_below_plane_m" in g.files else np.nan
np.savez(a.out, normal=n, d=d, floor_d=d - fl if np.isfinite(fl) else np.nan)
print("plane normal %s, d %.3f, floor %s" % (np.round(n, 3).tolist(), d, "%.2f m below it" % -fl if np.isfinite(fl) else "not found"))
if a.gt:
    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import clipdata
    gt = np.load(a.gt + "/gt.npz"); og = np.load(a.gt + "/obj_gt.npz", allow_pickle=True); _, c = clipdata.load(a.clip)
    Tw = c["cam_T_world_cam"]; G = gt["cam_T_cam_world"]; up = np.array(a.gt_up, float); h = []
    for i in range(len(og["obj_points"])):
        t = int(np.where(np.isfinite(og["obj_T_world"][i]).all((1, 2)))[0][0]); P = og["obj_points"][i] @ og["obj_T_world"][i, t, :3, :3].T + og["obj_T_world"][i, t, :3, 3]
        low = P[np.argsort(P @ up)[:20]]                                  # the object's lowest points in the true world
        lc = low @ G[t, :3, :3].T + G[t, :3, 3]; lw = lc @ Tw[t, :3, :3].T + Tw[t, :3, 3]   # into the clip's world through that frame's camera
        h.append(np.median(lw @ n + d))
    up_cam_true = np.einsum("tij,j->ti", G[:, :3, :3], up); up_cam_est = np.einsum("tji,j->ti", Tw[:, :3, :3], n)
    ang = np.degrees(np.arccos(np.clip((up_cam_true * up_cam_est).sum(1), -1, 1)))
    print("tilt median %.1f deg; object bottoms above the plane: %s mm, median %.0f mm" % (np.median(ang), [int(1000 * x) for x in h], 1000 * np.median(h)))
