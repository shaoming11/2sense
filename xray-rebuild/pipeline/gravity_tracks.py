"""Stage 1, gravity from a plane fitted to triangulated feature tracks. PROPOSED. Runs on a Mac.

    python gravity_tracks.py --video video.mp4 --clip <clip folder> [--gt gt.npz] [--out gravity.npz]

Why this and not a depth model: a monocular depth map tilts flat surfaces by a few
degrees (measured: gravity_plane.py with Metric3D). Triangulation uses only the
camera path and where image points move, which is geometry.

Steps:
  1. Track corner features through the video with optical flow (KLT). Features on
     the clip's hands (inside the projected hand boxes, grown by 30%) are dropped,
     because hands move and would triangulate to nonsense.
  2. Triangulate every track that is long enough and seen from far enough apart,
     using the clip's camera path and intrinsics. Keep points whose reprojection
     error is small.
  3. RANSAC a plane through the points. Up is its normal on the cameras' side.

The answer is only as good as the clip's camera rotations: an error there turns
straight into a gravity error.
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import gravity_plane  # noqa: E402

SETTINGS = {"max_features": 1500, "refill_every": 5, "min_track": 20, "min_parallax_deg": 3.0,
            "max_reproj_px": 1.5, "hand_box_grow": 0.3, "inlier_m": 0.01, "iters": 400, "seed": 0,
            "fb_px": 1.0}


def hand_boxes(a, K, t, size, grow):
    """Boxes (x1, y1, x2, y2) around the clip's hands on frame t."""
    out = []
    Tcw = np.linalg.inv(a["cam_T_world_cam"][t])
    for h in (0, 1):
        j = a["hand_joints"][h, t]
        if not np.isfinite(j).all():
            continue
        c = j @ Tcw[:3, :3].T + Tcw[:3, 3]
        if (c[:, 2] < 0.05).any():
            continue
        uv = c @ K.T
        uv = uv[:, :2] / uv[:, 2:]
        lo, hi = uv.min(0), uv.max(0)
        pad = grow * (hi - lo).max()
        out.append((lo[0] - pad, lo[1] - pad, hi[0] + pad, hi[1] + pad))
    return out


def in_boxes(pts, boxes):
    m = np.zeros(len(pts), dtype=bool)
    for x1, y1, x2, y2 in boxes:
        m |= (pts[:, 0] >= x1) & (pts[:, 0] <= x2) & (pts[:, 1] >= y1) & (pts[:, 1] <= y2)
    return m


def track(video, a, K, cfg, size):
    """Returns a list of tracks, each a list of (frame, x, y)."""
    cap = cv2.VideoCapture(video)
    lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    done, live, pts, prev = [], [], np.zeros((0, 2), np.float32), None
    t = -1
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t += 1
        if t >= len(a["cam_T_world_cam"]):
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        boxes = hand_boxes(a, K, t, size, cfg["hand_box_grow"])
        if prev is not None and len(pts):
            nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev, gray, pts.reshape(-1, 1, 2), None, **lk)
            back, st2, _ = cv2.calcOpticalFlowPyrLK(gray, prev, nxt, None, **lk)
            nxt = nxt.reshape(-1, 2)
            good = (st.ravel() == 1) & (st2.ravel() == 1) & \
                   (np.linalg.norm(back.reshape(-1, 2) - pts, axis=1) < cfg["fb_px"]) & \
                   (nxt[:, 0] >= 0) & (nxt[:, 0] < size[0]) & (nxt[:, 1] >= 0) & (nxt[:, 1] < size[1]) & \
                   ~in_boxes(nxt, boxes)
            keep = []
            for i, trk in enumerate(live):
                if good[i]:
                    trk.append((t, float(nxt[i, 0]), float(nxt[i, 1])))
                    keep.append(trk)
                else:
                    done.append(trk)
            live, pts = keep, nxt[good].astype(np.float32)
        if t % cfg["refill_every"] == 0 and len(live) < cfg["max_features"]:
            mask = np.full(gray.shape, 255, np.uint8)
            for p in pts:
                cv2.circle(mask, (int(p[0]), int(p[1])), 8, 0, -1)
            for x1, y1, x2, y2 in boxes:
                cv2.rectangle(mask, (int(max(x1, 0)), int(max(y1, 0))), (int(min(x2, size[0] - 1)), int(min(y2, size[1] - 1))), 0, -1)
            new = cv2.goodFeaturesToTrack(gray, cfg["max_features"] - len(live), 0.01, 8, mask=mask)
            if new is not None:
                new = new.reshape(-1, 2)
                live += [[(t, float(p[0]), float(p[1]))] for p in new]
                pts = np.concatenate([pts, new]).astype(np.float32)
        prev = gray
    return done + live


def triangulate(tracks, Twc, K, cfg):
    """Linear triangulation of each track from all its views. Returns points (N, 3) in the clip's world."""
    Tcw = np.linalg.inv(Twc)
    P = K @ Tcw[:, :3, :]                                        # (T, 3, 4)
    Kinv = np.linalg.inv(K)
    out, first, last = [], [], []
    for trk in tracks:
        if len(trk) < cfg["min_track"]:
            continue
        f = np.array([o[0] for o in trk])
        xy = np.array([o[1:] for o in trk])
        if not np.isfinite(Twc[f]).all():
            continue
        rays = (np.concatenate([xy, np.ones((len(xy), 1))], 1) @ Kinv.T)
        rays = np.einsum("tij,tj->ti", Twc[f, :3, :3], rays)
        rays /= np.linalg.norm(rays, axis=1, keepdims=True)
        if np.degrees(np.arccos(np.clip(rays @ rays[0], -1, 1))).max() < cfg["min_parallax_deg"]:
            continue
        A = np.concatenate([xy[:, :1] * P[f, 2] - P[f, 0], xy[:, 1:] * P[f, 2] - P[f, 1]])
        X = np.linalg.svd(A, full_matrices=False)[2][-1]
        if abs(X[3]) < 1e-9:
            continue
        X = X[:3] / X[3]
        proj = np.einsum("tij,j->ti", P[f], np.append(X, 1))
        if (proj[:, 2] <= 0.05).any():
            continue
        err = np.linalg.norm(proj[:, :2] / proj[:, 2:] - xy, axis=1)
        if np.median(err) < cfg["max_reproj_px"]:
            out.append(X); first.append(f[0]); last.append(f[-1])
    return np.array(out).reshape(-1, 3), np.array(first, dtype=int), np.array(last, dtype=int)


def estimate(video, clip, cfg=SETTINGS):
    meta, a = clipdata.load(clip)
    K, Twc = a["cam_K"], a["cam_T_world_cam"]
    tracks = track(video, a, K, cfg, meta["image_size"])
    pts, first, last = triangulate(tracks, Twc, K, cfg)
    info = {"tracks": len(tracks), "points": int(len(pts))}
    if len(pts) < 50:
        return None, info
    rng = np.random.default_rng(cfg["seed"])
    n, d, share = gravity_plane.fit_plane(pts, cfg, rng)
    n, d = gravity_plane.towards(n, d, np.nanmean(Twc[:, :3, 3], axis=0))
    info["plane_inlier_share"] = float(share)
    # Step 1.7, flag a bad fit: the same fit on the points first seen in each half of the clip; the
    # largest angle between any two of the three normals. Over 5 degrees is flagged.
    ups = [n]
    for sel in (first < len(Twc) // 2, first >= len(Twc) // 2):
        if sel.sum() >= 50:
            nh, dh, _ = gravity_plane.fit_plane(pts[sel], cfg, np.random.default_rng(cfg["seed"]))
            ups.append(gravity_plane.towards(nh, dh, np.nanmean(Twc[:, :3, 3], axis=0))[0])
    spread = max([float(np.degrees(np.arccos(np.clip(abs(u @ v), -1, 1)))) for i, u in enumerate(ups) for v in ups[i + 1:]] or [np.nan])
    info["halves_spread_deg"] = spread; info["flag_bad_fit"] = bool(not np.isfinite(spread) or spread > 5.0)
    # Step 1.6, floor height: the fitted plane is usually the table. Points at least 0.3 m below it,
    # binned by height along the fitted up (2 cm bins): the fullest bin is the floor if it has 30 points.
    h = pts @ n + d; low = h[h < -0.3]; floor_h = np.nan
    if len(low) >= 30:
        c, e = np.histogram(low, bins=np.arange(low.min(), -0.3 + 0.02, 0.02))
        if len(c) and c.max() >= 30:
            k = int(c.argmax()); floor_h = float(np.median(low[(low >= e[k] - 0.02) & (low < e[k + 1] + 0.02)]))
    info["floor_below_plane_m"] = floor_h; info["points_below_plane"] = int(len(low))
    return {"up_world_fused": n, "plane_d_world": d, "points": pts, "point_first_frame": first, "point_last_frame": last,
            "halves_spread_deg": spread, "flag_bad_fit": info["flag_bad_fit"], "floor_below_plane_m": floor_h,
            "up_cam_fused": np.einsum("tji,j->ti", Twc[:, :3, :3], n),
            "cam_height_above_plane": Twc[:, :3, 3] @ n + d}, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--gt")
    ap.add_argument("--gt_up", nargs=3, type=float, default=[0, 1, 0])
    ap.add_argument("--out")
    for k, v in SETTINGS.items():
        ap.add_argument("--" + k, type=type(v), default=v)
    args = ap.parse_args()
    cfg = {k: getattr(args, k) for k in SETTINGS}
    r, info = estimate(args.video, args.clip, cfg)
    if r is None:
        print(json.dumps(dict(info, error="too few points")))
        sys.exit(1)
    info["cam_height_median_m"] = float(np.nanmedian(r["cam_height_above_plane"]))
    if args.gt:
        gt = np.load(args.gt)
        up_gt = np.einsum("tij,j->ti", gt["cam_T_cam_world"][:, :3, :3], np.array(args.gt_up, dtype=float))
        ang = gravity_plane.angle_deg(r["up_cam_fused"], up_gt)
        ang = ang[np.isfinite(ang)]
        info["angle_deg_median"] = float(np.median(ang))
        info["angle_deg_p90"] = float(np.percentile(ang, 90))
    print(json.dumps(info))
    if args.out:
        np.savez_compressed(args.out, **r)


if __name__ == "__main__":
    main()
