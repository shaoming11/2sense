"""Stage 1.3: Metric3D's depth rescaled frame by frame against the camera path. PROPOSED. Runs on a Mac.

    python pipeline/depth_rescale.py <sequence folder> --clip clip_hawor --tracks gravity_tracks.npz [--gt]

Metric3D's depth is off by a different factor on each frame. The feature-track points of
gravity_tracks.py are fixed in the world and sit at the camera path's scale, so on each frame the
points being tracked there give the depth the map should read at their pixels. Per frame: the median
of (point depth / Metric3D depth) over those points, when there are at least 20; then a running median
over 15 frames; frames without enough points take the nearest frame that has. The absolute size is
still the camera path's own scale (stage 1.1 and 1.4): this step removes the frame-to-frame error only.
Writes <sequence>/depth_metric3d_rs.npz (same layout as depth_metric3d.npz, plus scale (T,)).
--gt prints the depth error at the true hand wrists before and after (reads gt.npz, for the table only).
"""
import argparse, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--clip", default="clip_hawor"); ap.add_argument("--tracks", required=True); ap.add_argument("--gt", action="store_true")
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
    if n[t] >= 20:
        s[t] = np.median(X[ok, 2][ok2] / z[ok2])
have = np.where(np.isfinite(s))[0]
if len(have) == 0:
    sys.exit("no frame has 20 tracked points")
s = s[have[np.abs(np.arange(T)[:, None] - have[None]).argmin(1)]]
s = np.array([np.median(s[max(0, t - 7):t + 8]) for t in range(T)])
np.savez_compressed(d + "/depth_metric3d_rs.npz", depth=(D.astype(np.float32) * s[:, None, None]).astype(np.float16), K_half=Kh, frames=m["frames"], scale=s,
                    producer=str(m["producer"]) + "; rescaled per frame against feature-track points")
print("%s: %d of %d frames had 20 points; scale median %.3f, 5th to 95th %.3f to %.3f" % (os.path.basename(d), len(have), T, np.median(s), *np.percentile(s, [5, 95])))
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
