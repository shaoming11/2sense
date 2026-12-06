"""One object's poses against truth, by stretch of the clip, for two or more poses files. Scoring only.

    python pipeline/analysis/obj_vs_truth_spans.py <run folder> <truth sequence folder> --poses a.npz b.npz --object 4 --truth 1 \
        [--holder 1 --holder_truth 4] --spans 0-173 174-814 815-1030

Per stretch and file: frames with a pose, centre error (median), distance / true distance (median), and with --holder
the error of the object's offset from the holder (ours minus truth's), which leaves out a depth error the two share.
"""
import argparse, os
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("gt"); ap.add_argument("--poses", nargs="+", required=True); ap.add_argument("--object", type=int, required=True); ap.add_argument("--truth", type=int, required=True)
ap.add_argument("--holder", type=int, default=-1); ap.add_argument("--holder_truth", type=int, default=-1); ap.add_argument("--spans", nargs="+", required=True); a = ap.parse_args(); R = a.run.rstrip("/")
g = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True); C = np.load(os.path.join(a.gt, "gt.npz"))["cam_T_cam_world"]; pts = np.load(os.path.join(R, "obj_points.npz"), allow_pickle=True)["obj_points"]; T = len(C)
tc = lambda i: np.einsum("tij,tj->ti", C[:, :3, :3], np.einsum("tij,j->ti", g["obj_T_world"][i][:T, :3, :3], g["obj_points"][i].mean(0)) + g["obj_T_world"][i][:T, :3, 3]) + C[:, :3, 3]  # noqa: E731
for sp in a.spans:
    lo, hi = (int(x) for x in sp.split("-")); m = np.zeros(T, bool); m[lo:hi + 1] = True
    for pf in a.poses:
        z = np.load(os.path.join(R, pf), allow_pickle=True); P = z["T_cam_obj"].astype(float)[:, :T]; sc = z["mesh_scale"] if "mesh_scale" in z.files else np.ones(len(P))
        oc = lambda i: np.einsum("tij,j->ti", P[i][:, :3, :3], sc[i] * pts[i].mean(0)) + P[i][:, :3, 3]  # noqa: E731
        e = np.linalg.norm(oc(a.object) - tc(a.truth), axis=1); ok = m & np.isfinite(e); row = "frames %-9s %-24s pose on %3d of %3d" % (sp, pf, ok.sum(), m.sum())
        if ok.sum():
            row += " | centre error %4.0f mm | distance / true %.2f" % (1000 * np.median(e[ok]), np.median(oc(a.object)[ok, 2] / tc(a.truth)[ok, 2]))
            if a.holder >= 0:
                row += " | offset from the holder against truth's %4.0f mm" % (1000 * np.nanmedian(np.linalg.norm((oc(a.object) - oc(a.holder)) - (tc(a.truth) - tc(a.holder_truth)), axis=1)[ok]))
        print(row)
