"""Stage 1, gravity from the dominant plane. Version 0, PROPOSED. Numpy only.

    python gravity_plane.py --depth depth.npz --clip <clip folder> [--gt gt.npz] [--out gravity.npz]

Depth maps (metres, with their own intrinsics) are unprojected to 3D points. A plane
is fitted by RANSAC and "up" is its normal, pointing to the camera's side.

Two estimators:
  frame   one plane per frame, from that frame's depth alone. Needs no camera path.
  fused   points from every Nth frame, moved into the world by the clip's camera
          path, one plane for the clip. Up per frame is that normal rotated back.

What this does NOT know: whether the plane is a floor, a table or a wall. On a
tabletop clip it finds the table, which gives gravity but not floor height.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

SETTINGS = {"inlier_m": 0.01, "iters": 400, "points_per_frame": 4000, "fuse_every": 10,
            "max_depth_m": 3.0, "seed": 0}


def unproject(depth, K, n, rng, max_depth):
    """Random valid pixels of one depth map -> (n, 3) camera-frame points."""
    h, w = depth.shape
    v, u = rng.integers(0, h, n * 2), rng.integers(0, w, n * 2)
    z = depth[v, u].astype(np.float64)
    ok = np.isfinite(z) & (z > 0.05) & (z < max_depth)
    u, v, z = u[ok][:n], v[ok][:n], z[ok][:n]
    return np.stack([(u + 0.5 - K[0, 2]) * z / K[0, 0], (v + 0.5 - K[1, 2]) * z / K[1, 1], z], axis=1)


def fit_plane(pts, cfg, rng):
    """RANSAC plane. Returns unit normal n, offset d (n.x + d = 0), inlier share."""
    full = pts
    if len(pts) > 30000:                                       # score hypotheses on a sample
        pts = pts[rng.choice(len(pts), 30000, replace=False)]
    idx = rng.integers(0, len(pts), (cfg["iters"], 3))
    a, b, c = pts[idx[:, 0]], pts[idx[:, 1]], pts[idx[:, 2]]
    n = np.cross(b - a, c - a)
    norm = np.linalg.norm(n, axis=1)
    good = norm > 1e-9
    n = n[good] / norm[good, None]
    d = -(n * a[good]).sum(axis=1)
    dist = np.abs(pts @ n.T + d)                              # (P, iters)
    counts = (dist < cfg["inlier_m"]).sum(axis=0)
    k = int(np.argmax(counts))
    inl = full[np.abs(full @ n[k] + d[k]) < cfg["inlier_m"]]
    mu = inl.mean(axis=0)
    normal = np.linalg.svd(inl - mu, full_matrices=False)[2][-1]                   # least-squares refit on the inliers
    return normal, -normal @ mu, counts[k] / len(pts)


def towards(normal, d, point):
    """Flip the plane (normal and offset) so `point` is on its positive side."""
    return (normal, d) if normal @ point + d > 0 else (-normal, -d)


def estimate(depth, K, T_world_cam, cfg=SETTINGS, all_T_world_cam=None):
    """depth[i] goes with T_world_cam[i]. all_T_world_cam: every frame's pose, if depth covers only some."""
    rng = np.random.default_rng(cfg["seed"])
    T = len(depth)
    if all_T_world_cam is None:
        all_T_world_cam = T_world_cam
    up_frame = np.full((T, 3), np.nan)
    share = np.zeros(T)
    world_pts = []
    for t in range(T):
        pts = unproject(depth[t], K, cfg["points_per_frame"], rng, cfg["max_depth_m"])
        if len(pts) < 100:
            continue
        n, d, share[t] = fit_plane(pts, cfg, rng)
        up_frame[t] = towards(n, d, np.zeros(3))[0]           # the camera is at the origin
        if t % cfg["fuse_every"] == 0 and np.isfinite(T_world_cam[t]).all():
            world_pts.append(pts @ T_world_cam[t, :3, :3].T + T_world_cam[t, :3, 3])
    world_pts = np.concatenate(world_pts)
    n, d, fused_share = fit_plane(world_pts, cfg, rng)
    n, d = towards(n, d, np.nanmean(T_world_cam[:, :3, 3], axis=0))
    up_fused = np.einsum("tji,j->ti", all_T_world_cam[:, :3, :3], n)   # R_wc^T n, per frame, camera frame
    cam_height = all_T_world_cam[:, :3, 3] @ n + d
    return {"up_cam_frame": up_frame, "frame_inlier_share": share, "up_world_fused": n, "plane_d_world": d,
            "fused_inlier_share": fused_share, "up_cam_fused": up_fused, "cam_height_above_plane": cam_height}


def angle_deg(a, b):
    c = (a * b).sum(axis=-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1))
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--depth", help="per-frame depth maps (save_depth.py)")
    ap.add_argument("--slam", help="HaWoR's SLAM file instead: its keyframe depth, from multi-view geometry, "
                                   "scaled to metres by HaWoR's one scale factor. Fused estimate only")
    ap.add_argument("--clip", help="clip folder: its camera path is used for the fused estimate")
    ap.add_argument("--gt", help="gt.npz: use the ground-truth camera path instead (for testing the up-axis assumption) "
                                 "and/or score against --gt_up")
    ap.add_argument("--gt_poses", action="store_true", help="fuse through the ground-truth camera path")
    ap.add_argument("--gt_up", nargs=3, type=float, default=[0, 1, 0])
    ap.add_argument("--out")
    args = ap.parse_args()
    gt = np.load(args.gt) if args.gt else None
    if args.gt_poses:
        Twc = np.linalg.inv(gt["cam_T_cam_world"])
    else:
        Twc = clipdata.load(args.clip)[1]["cam_T_world_cam"]
    if args.slam:
        sl = np.load(args.slam, allow_pickle=True)
        meta, a = clipdata.load(args.clip)
        depth = float(sl["scale"]) / np.maximum(sl["disps"], 1e-6)
        ratio = depth.shape[2] / meta["image_size"][0]
        K = a["cam_K"] * ratio
        K[2, 2] = 1
        cfg = dict(SETTINGS, fuse_every=1, points_per_frame=20000)
        r = estimate(depth, K, Twc[sl["tstamp"]], cfg, all_T_world_cam=Twc)
        r["up_cam_frame"] = np.full((len(Twc), 3), np.nan)
    else:
        dz = np.load(args.depth, allow_pickle=True)
        depth, K = dz["depth"], dz["K_half"]
        if len(Twc) != len(depth):
            sys.exit("%d depth maps, %d camera poses" % (len(depth), len(Twc)))
        r = estimate(depth, K, Twc)
    report = {"frames": int(len(depth)), "fused_inlier_share": float(r["fused_inlier_share"]),
              "frame_inlier_share_median": float(np.median(r["frame_inlier_share"])),
              "cam_height_median_m": float(np.nanmedian(r["cam_height_above_plane"]))}
    if gt is not None:
        up_gt_cam = np.einsum("tij,j->ti", gt["cam_T_cam_world"][:, :3, :3], np.array(args.gt_up, dtype=float))
        for name in ("frame", "fused"):
            a = angle_deg(r["up_cam_" + name], up_gt_cam)
            a = a[np.isfinite(a)]
            if len(a) == 0:
                continue
            report["%s_angle_deg" % name] = {"median": float(np.median(a)), "p90": float(np.percentile(a, 90)),
                                             "over_10deg_share": float((a > 10).mean())}
        if args.gt_poses:
            report["fused_normal_in_gt_world"] = [float(x) for x in r["up_world_fused"]]
    print(json.dumps(report))
    if args.out:
        np.savez_compressed(args.out, **r)


if __name__ == "__main__":
    main()
