"""Why does a long object draw too wide? A diagnosis against truth; changes nothing.

    python pipeline/analysis/obj_width_diag.py <run folder> <truth sequence folder> --poses obj_pose_hinge6_orig.npz --masks obj_masks_glass_orig.npz \
        --object 4 --truth 1 [--mesh_masks obj_masks_found.npz] [--depth depth_metric3d.npz] [--sheet out.jpg] [--frames lo-hi]

Three places the width could come from, measured apart:
  1. the picture: on each frame, the width (across the long axis, px) of the drawn points, of the mask, and of the truth object's outline;
  2. the parts of the drawn width: the mesh's own width against the true object's (metres), and the distance it is posed at against the true one;
  3. where the mesh's width came from: the one frame the mesh was made on (objects_found.json): the mask's length and width there against the
     truth outline's, and the depth map's reading at the mask against the true distance. The mesh is the mask's shape at the depth map's distance.
Width of a point set = twice the 90th percentile of the distance from its long axis; length = its spread along that axis (2nd to 98th percentile).
"""
import argparse, json, os
import cv2, numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("gt"); ap.add_argument("--poses", required=True); ap.add_argument("--masks", required=True); ap.add_argument("--object", type=int, required=True); ap.add_argument("--truth", type=int, required=True)
ap.add_argument("--mesh_masks", default="obj_masks_found.npz"); ap.add_argument("--points", default="obj_points.npz"); ap.add_argument("--depth", default="depth_metric3d.npz"); ap.add_argument("--sheet", default=""); ap.add_argument("--frames", default=""); a = ap.parse_args(); R = a.run.rstrip("/"); o = a.object


def lw(x):
    """Length and width of points (n, 2 or 3) about their long axis."""
    q = x - x.mean(0); e = np.linalg.eigh(q.T @ q)[1][:, -1]; s = q @ e; r = np.linalg.norm(q - np.outer(s, e), axis=1)
    return float(np.percentile(s, 98) - np.percentile(s, 2)), float(2 * np.percentile(r, 90))


z = np.load(os.path.join(R, a.poses), allow_pickle=True); P = z["T_cam_obj"].astype(float); sc = z["mesh_scale"]; pts = np.load(os.path.join(R, a.points), allow_pickle=True)["obj_points"][o] * sc[o]; pin = z["pinned"][o] if "pinned" in z.files else np.zeros(P.shape[1], bool)
M = np.load(os.path.join(R, a.masks))["masks"][o]; HM = np.load(os.path.join(R, "hand_masks_sam2.npz"))["masks"].any(0); g = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True); gt = np.load(os.path.join(a.gt, "gt.npz")); C = gt["cam_T_cam_world"]; K = gt["cam_K"]; tp = g["obj_points"][a.truth]; T = min(len(C), P.shape[1])
ml, mw = lw(pts); tl, tw = lw(tp); print("2. the mesh as drawn (size factor %.2f): %.0f mm long, %.0f mm wide (length / width %.1f). The true object: %.0f mm long, %.0f mm wide (%.1f). The mesh is %.2f times too long and %.2f times too wide." % (sc[o], 1000 * ml, 1000 * mw, ml / mw, 1000 * tl, 1000 * tw, tl / tw, ml / tl, mw / tw))
proj = lambda X, t: (X @ K[t].T)[:, :2] / (X @ K[t].T)[:, 2:]  # noqa: E731
tcam = lambda t: tp @ (C[t] @ g["obj_T_world"][a.truth][t])[:3, :3].T + (C[t] @ g["obj_T_world"][a.truth][t])[:3, 3]  # noqa: E731
lo, hi = (int(x) for x in a.frames.split("-")) if a.frames else (0, T - 1); rows = []
for t in range(lo, hi + 1):
    if pin[t] or M[t].sum() < 300 or not np.isfinite(P[o, t]).all():
        continue
    X = pts @ P[o, t, :3, :3].T + P[o, t, :3, 3]; Xt = tcam(t)
    if (X[:, 2] < 0.05).any() or (Xt[:, 2] < 0.05).any():
        continue
    ys, xs = np.where(M[t]); dl, dw = lw(proj(X, t)); kl, kw = lw(np.stack([xs, ys], 1).astype(float)); ul, uw = lw(proj(Xt, t)); rows.append((t, dw, kw, uw, dl, kl, ul, np.median(X[:, 2]) / np.median(Xt[:, 2])))
r = np.array(rows); med = lambda x: float(np.median(x))  # noqa: E731
print("1. the picture, %d carried frames with a mask and a pose (frames %d to %d):" % (len(r), lo, hi))
print("   width px, median: drawn %.0f, mask %.0f, truth outline %.0f. Drawn / truth %.2f; drawn / mask %.2f; mask / truth %.2f" % (med(r[:, 1]), med(r[:, 2]), med(r[:, 3]), med(r[:, 1] / r[:, 3]), med(r[:, 1] / r[:, 2]), med(r[:, 2] / r[:, 3])))
print("   length px, median: drawn %.0f, mask %.0f, truth outline %.0f. Drawn / truth %.2f; mask / truth %.2f" % (med(r[:, 4]), med(r[:, 5]), med(r[:, 6]), med(r[:, 4] / r[:, 6]), med(r[:, 5] / r[:, 6])))
print("   parts of drawn / truth width %.2f: mesh width / true width %.2f, times true distance / posed distance %.2f (posed distance / true %.2f) = %.2f; the rest is foreshortening and the 1 px dots" % (med(r[:, 1] / r[:, 3]), mw / tw, med(1 / r[:, 7]), med(r[:, 7]), mw / tw * med(1 / r[:, 7])))
obj = [x for x in json.load(open(os.path.join(R, "objects_found.json"))) if x["index"] == o][0]; t = obj["frame"]; Mm = np.load(os.path.join(R, a.mesh_masks))["masks"][o][t]; D = np.load(os.path.join(R, a.depth))["depth"][t].astype(np.float32)
ys, xs = np.where(Mm); kl, kw = lw(np.stack([xs, ys], 1).astype(float)); Xt = tcam(t); ul, uw = lw(proj(Xt, t)); zt = float(np.median(Xt[:, 2])); f = K[t][0, 0]
zm = cv2.resize(D, (Mm.shape[1], Mm.shape[0]), interpolation=cv2.INTER_NEAREST)[Mm]; zm = float(np.median(zm[zm > 0.05])); ref = np.zeros(Mm.shape, np.uint8); cv2.fillConvexPoly(ref, cv2.convexHull(np.round(proj(Xt, t)).astype(np.int32)), 1); ref = ref > 0
print("3. the frame the mesh was made on, %d (mesh extents %s mm):" % (t, np.round(1000 * np.array(obj["extents_m"])).astype(int).tolist()))
print("   mask there: %d px, %.0f px long, %.0f px wide. Truth outline: %.0f px long, %.0f px wide. Mask / truth: length %.2f, width %.2f; %.0f%% of the mask is on the truth outline, %.0f%% under a hand" % (
    Mm.sum(), kl, kw, ul, uw, kl / ul, kw / uw, 100 * (Mm & ref).sum() / Mm.sum(), 100 * (Mm & HM[t]).sum() / Mm.sum()))
print("   depth map at the mask %.2f m; true distance %.2f m; ratio %.2f" % (zm, zt, zm / zt))
print("   the mask's size at the depth map's distance: %.0f mm long, %.0f mm wide. At the true distance: %.0f mm long, %.0f mm wide. True object: %.0f by %.0f mm" % (1000 * kl * zm / f, 1000 * kw * zm / f, 1000 * kl * zt / f, 1000 * kw * zt / f, 1000 * tl, 1000 * tw))
if a.sheet:
    im = cv2.imread(os.path.join(a.gt, "video/extracted_images/%04d.jpg" % t)); ys, xs = np.where(Mm | ref); x0, x1, y0, y1 = max(xs.min() - 30, 0), xs.max() + 30, max(ys.min() - 30, 0), ys.max() + 30; k = 4; tiles = []
    for what in ("frame %d" % t, "mask given to the mesh maker (yellow), truth (red)"):
        c = cv2.resize(im[y0:y1, x0:x1], None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        if "mask" in what:
            for m, col in ((Mm, (0, 255, 255)), (ref, (0, 0, 255))):
                cs, _ = cv2.findContours(cv2.resize(m[y0:y1, x0:x1].astype(np.uint8), (c.shape[1], c.shape[0]), interpolation=cv2.INTER_NEAREST), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); cv2.drawContours(c, cs, -1, col, 2)
        cv2.putText(c, what, (6, 22), 0, 0.6, (255, 255, 255), 2); tiles.append(c)
    cv2.imwrite(a.sheet, np.hstack(tiles), [cv2.IMWRITE_JPEG_QUALITY, 90])
