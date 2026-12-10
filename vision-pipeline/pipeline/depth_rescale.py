"""Stage 1.3: Metric3D's depth rescaled frame by frame against the camera path. PROPOSED. Runs on a Mac.

    python pipeline/depth_rescale.py <sequence folder> --clip clip_hawor --tracks gravity_tracks.npz [--gt]

Metric3D's depth is off by a different factor on each frame. The feature-track points of
gravity_tracks.py are fixed in the world and sit at the camera path's scale, so on each frame the
points being tracked there give the depth the map should read at their pixels. Per frame: the median
of (point depth / Metric3D depth) over those points, when there are at least 20.

Frames with fewer (6 Dec): the table plane of the same tracks file instead. Each pixel's ray is cut with
the plane; the median of (distance to the plane / Metric3D depth) over pixels whose cut is in front and
within --plane_max metres, not under a hand or object mask (hand_masks_sam2.npz, obj_masks_found.npz
in the sequence folder, when present). Before this, such frames took the nearest frame's factor: on
sweep 2 scene_01 O001 6713 frames 640 to 689 had no tracked point at all, the copy switched from 0.84 to
1.08 at frame 665, and the table in the depth fell 136 mm below the plane. Frames with neither are
interpolated in time. Then a running median over 15 frames. The absolute size is still the camera
path's own scale (stage 1.1 and 1.4): this step removes the frame-to-frame error only.
Writes <sequence>/depth_metric3d_rs.npz (same layout as depth_metric3d.npz, plus scale (T,) and
scale_source (T,): 2 points, 1 plane, 0 interpolated).
--gt prints the depth error at the true hand wrists before and after (reads gt.npz, for the table only).
"""
import argparse, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--clip", default="clip_hawor"); ap.add_argument("--tracks", required=True); ap.add_argument("--gt", action="store_true")
ap.add_argument("--plane_max", type=float, default=1.5, help="farthest plane cut (m) used for frames without tracked points")
ap.add_argument("--min_points", type=int, default=20); ap.add_argument("--min_plane_px", type=int, default=5000)
a = ap.parse_args(); d = a.seq.rstrip("/")
m = np.load(d + "/depth_metric3d.npz"); D = m["depth"]; Kh = m["K_half"]; T, H, W = D.shape
_, c = clipdata.load(d + "/" + a.clip); Tcw = np.linalg.inv(c["cam_T_world_cam"])
g = np.load(a.tracks if os.path.isabs(a.tracks) or os.path.exists(a.tracks) else d + "/" + a.tracks); P, f0, f1 = g["points"], g["point_first_frame"], g["point_last_frame"]
s = np.full(T, np.nan); n = np.zeros(T, int)
for t in range(T):
    X = P[(f0 <= t) & (f1 >= t)] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
    uv = X @ Kh.T; u, v = (uv[:, 0] / uv[:, 2]).round().astype(int), (uv[:, 1] / uv[:, 2]).round().astype(int)
    ok = (X[:, 2] > 0.05) & (u >= 0) & (u < W) & (v >= 0) & (v < H)
    z = D[t, v[ok], u[ok]].astype(float); ok2 = z > 0.05; n[t] = ok2.sum()
    if n[t] >= a.min_points:
        s[t] = np.median(X[ok, 2][ok2] / z[ok2])
src = np.where(np.isfinite(s), 2, 0)

def small_mask(f):
    if not os.path.exists(d + "/" + f):
        return None
    mk = np.load(d + "/" + f)["masks"]                                   # (n, T, h, w), full image size
    return mk[:, :, ::mk.shape[2] // H, ::mk.shape[3] // W][:, :, :H, :W].any(0)
moving = None
if (src == 0).any() and "plane_d_world" in g.files:
    for f in ("hand_masks_sam2.npz", "obj_masks_found.npz"):
        mk = small_mask(f)
        if mk is not None:
            moving = mk if moving is None else moving | mk
    up, pd = g["up_world_fused"], float(g["plane_d_world"]); Twc = c["cam_T_world_cam"]
    uu, vv = np.meshgrid(np.arange(W), np.arange(H))
    rays = np.stack([(uu - Kh[0, 2]) / Kh[0, 0], (vv - Kh[1, 2]) / Kh[1, 1], np.ones_like(uu, float)], -1)
    for t in np.where(src == 0)[0]:
        if not np.isfinite(Twc[t]).all():
            continue
        den = rays @ Twc[t, :3, :3].T @ up
        with np.errstate(divide="ignore", invalid="ignore"):
            lam = -(Twc[t, :3, 3] @ up + pd) / den                     # depth along z at which the ray meets the plane
        zt = D[t].astype(float); ok = np.isfinite(lam) & (lam > 0.05) & (lam < a.plane_max) & (zt > 0.05)
        if moving is not None:
            ok &= ~moving[t]
        if ok.sum() >= a.min_plane_px:
            s[t] = np.median(lam[ok] / zt[ok]); src[t] = 1
have = np.where(np.isfinite(s))[0]
if len(have) == 0:
    sys.exit("no frame has %d tracked points or a usable plane" % a.min_points)
s = np.interp(np.arange(T), have, s[have])                             # ends held at the first and last value
s = np.array([np.median(s[max(0, t - 7):t + 8]) for t in range(T)])
np.savez_compressed(d + "/depth_metric3d_rs.npz", depth=(D.astype(np.float32) * s[:, None, None]).astype(np.float16), K_half=Kh, frames=m["frames"], scale=s,
                    scale_source=src.astype(np.int8),
                    producer=str(m["producer"]) + "; rescaled per frame against feature-track points, the table plane where there are none")
print("%s: %d of %d frames from %d points, %d from the plane, %d interpolated; scale median %.3f, 5th to 95th %.3f to %.3f" % (
    os.path.basename(d), (src == 2).sum(), T, a.min_points, (src == 1).sum(), (src == 0).sum(), np.median(s), *np.percentile(s, [5, 95])))
if a.gt:
    gt = np.load(d + "/gt.npz"); J = np.einsum("tij,htj->hti", gt["cam_T_cam_world"][:, :3, :3], np.nan_to_num(gt["hand_joints_world"][:, :, 0])) + gt["cam_T_cam_world"][None, :, :3, 3]
    for name, sc in (("as is", np.ones(T)), ("rescaled", s)):
        e = []
        for h in (0, 1):
            for t in range(T):
                X = J[h, t]
                if not np.isfinite(gt["hand_joints_world"][h, t, 0]).all() or X[2] <= 0.05:
                    continue
                uv = Kh @ X; u, v = int(round(uv[0] / uv[2])), int(round(uv[1] / uv[2]))
                if 0 <= u < W and 0 <= v < H:
                    e.append(float(D[t, v, u]) * sc[t] - X[2])
        e = 1000 * np.array(e); print("  depth at the true wrist pixel, %s: mean %+.0f mm, median %+.0f, median abs %.0f (%d hand-frames)" % (name, e.mean(), np.median(e), np.median(np.abs(e)), len(e)))
