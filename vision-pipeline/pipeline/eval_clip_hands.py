"""Score clips (pipeline/clipdata.py) against ground truth: hands and camera.

    python eval_clip_hands.py --work <folder of sequences> --clip clip_hawor --out scores.json

Each sequence folder holds gt.npz (written by a dataset's make_gt.py) and the clip
folder named by --clip. Only numpy is needed.

Hand rows, in mm, each split by where the estimate came from (clip `hand_source`):
  PA        error after a per-frame similarity fit: finger pose and hand shape only
  PA-16     the same without the 5 fingertips. Datasets and candidates do not agree
            on which mesh vertex is a fingertip, so this row is free of that offset
  px        pixel distance between prediction and ground truth, each projected through its own intrinsics
  cam       error in the camera frame with no alignment: includes the hand's depth
  dz        signed wrist depth error in the camera frame (+ = predicted too far)
  W, WA     world-frame error over 100-frame segments (world_metrics.py), rigid fit.
            The fit uses only the frames of the row being scored
  W-sim, WA-sim   the same with a scale factor allowed (the published convention [est])
  fill      on frames the candidate did not see: world error after a rigid fit on the
            frames it did see, per 100-frame segment (empty on the from-image rows)
  acc       acceleration error, mm/frame^2: jitter. Frames are treated as evenly spaced

Coverage rows: of the frames where the ground-truth hand is in view (at least half
of its joints project inside the image), how many the candidate estimated from the
image, how many it only infilled, and how many it has nothing for. A candidate
cannot look good by skipping hard frames without it showing here.

Camera rows: trajectory error after a rigid fit and after a similarity fit, and the
scale of the predicted trajectory.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import metrics  # noqa: E402
import world_metrics  # noqa: E402

NON_TIPS = [i for i in range(21) if i not in (4, 8, 12, 16, 20)]
GROUPS = {
    "from image": lambda s: s >= clipdata.SOURCE_IMAGE_INTERP,
    "infilled": lambda s: s == clipdata.SOURCE_INFILLED,
    "any estimate": lambda s: s >= clipdata.SOURCE_INFILLED,
}


def to_cam(T_cam_world, pts):
    """(T, 4, 4) and (T, J, 3) world -> (T, J, 3) camera."""
    return np.einsum("tij,tnj->tni", T_cam_world[:, :3, :3], pts) + T_cam_world[:, None, :3, 3]


def per_frame_pa(gt_mm, pred_mm, joints=None):
    """Per-frame PA error (T,), NaN where either side is missing."""
    out = np.full(len(gt_mm), np.nan)
    ok = np.isfinite(gt_mm).all(axis=(1, 2)) & np.isfinite(pred_mm).all(axis=(1, 2))
    if ok.any():
        g, p = gt_mm[ok], pred_mm[ok]
        if joints is not None:
            g, p = g[:, joints], p[:, joints]
        out[ok] = metrics.per_joint_error(g, metrics.procrustes_align(g, p)).mean(axis=1)
    return out


def score_sequence(seq_dir, clip_name):
    gt = np.load(os.path.join(seq_dir, "gt.npz"))
    meta, a = clipdata.load(os.path.join(seq_dir, clip_name))
    T = len(gt["frame_ids"])
    if meta["n_frames"] != T:
        raise ValueError("clip has %d frames, ground truth has %d" % (meta["n_frames"], T))
    w, h = meta["image_size"]
    gt_T_cam_world = gt["cam_T_cam_world"]
    pred_T_cam_world = np.linalg.inv(a["cam_T_world_cam"])
    src = a["hand_source"]

    rows = {}       # per-frame arrays, (2, T)
    gt_cam = np.stack([to_cam(gt_T_cam_world, gt["hand_joints_world"][k]) for k in range(2)])
    pred_cam = np.stack([to_cam(pred_T_cam_world, a["hand_joints"][k]) for k in range(2)])
    rows["PA"] = np.stack([per_frame_pa(gt_cam[k] * 1000, pred_cam[k] * 1000) for k in range(2)])
    rows["PA-16"] = np.stack([per_frame_pa(gt_cam[k] * 1000, pred_cam[k] * 1000, NON_TIPS) for k in range(2)])
    rows["cam"] = np.linalg.norm(gt_cam - pred_cam, axis=3).mean(axis=2) * 1000

    # Ground-truth hand in view: at least half its joints project inside the image, in front of the camera.
    K = gt["cam_K"]
    uv = np.einsum("tij,htnj->htni", K, gt_cam)
    # The prediction is projected through ITS OWN intrinsics: a candidate that assumes the
    # principal point is the image centre still puts the hand on the right pixels, and its 3D
    # position then carries the offset (that part shows in "cam", not here).
    uv_pred = np.einsum("ij,htnj->htni", a["cam_K"], pred_cam)
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = uv[..., :2] / uv[..., 2:]
        uv_pred = uv_pred[..., :2] / uv_pred[..., 2:]
    # Pixel distance between the projected prediction and the projected ground truth.
    # Small px with large "cam" means the error is in depth.
    px = np.linalg.norm(uv - uv_pred, axis=3).mean(axis=2)
    px[(gt_cam[..., 2] <= 0.01).any(axis=2) | (pred_cam[..., 2] <= 0.01).any(axis=2)] = np.nan
    rows["px"] = px
    depth = pred_cam[..., 0, 2] - gt_cam[..., 0, 2]          # wrist depth error, signed, mm
    rows["dz"] = depth * 1000
    rows["fill"] = np.stack([world_metrics.fill_errors(gt["hand_joints_world"][k], a["hand_joints"][k],
                                                       src[k] >= clipdata.OBSERVED_FROM) for k in range(2)])
    inside = (uv[..., 0] >= 0) & (uv[..., 0] < w) & (uv[..., 1] >= 0) & (uv[..., 1] < h) & (gt_cam[..., 2] > 0)
    in_view = inside.sum(axis=2) >= 11
    # Ground-truth wrist speed, mm/frame, for the fast-motion rows.
    wrist = gt["hand_joints_world"][:, :, 0]
    speed = np.full(wrist.shape[:2], np.nan)
    speed[:, 1:] = np.linalg.norm(np.diff(wrist, axis=1), axis=2) * 1000
    return {
        "frames": T, "rows": rows, "source": src, "in_view": in_view, "speed": speed,
        "gt_world": gt["hand_joints_world"], "pred_world": a["hand_joints"],
        "camera": world_metrics.camera_rows(np.linalg.inv(gt_T_cam_world), a["cam_T_world_cam"]),
    }


WORLD = (("w_rigid", "W"), ("wa_rigid", "WA"), ("w_sim", "W-sim"), ("wa_sim", "WA-sim"), ("acc", "acc"))


def world_rows(s, mask):
    """W- and WA-MPJPE with the fit AND the score restricted to `mask` (2, T).

    The fit must not see frames outside the set being scored. Otherwise a segment whose
    first frames are infilled gets a bad fit, and that error lands on its from-image
    frames too.
    """
    per_hand = []
    for k in range(2):
        pred = s["pred_world"][k].copy()
        pred[~mask[k]] = np.nan
        per_hand.append(world_metrics.world_hand_rows(s["gt_world"][k], pred))
    return {name: np.stack([per_hand[k][key] for k in range(2)]) for key, name in WORLD}


FAST_SHARE = 0.10


def summarise(rows, world, src, in_view, speed=None):
    """rows: per-frame arrays (2, T). world: {group: {name: (2, T)}}, fitted per group."""
    out = {}
    if speed is not None:
        # The fastest 10% of from-image frames by ground-truth wrist speed. A fit that
        # flattens real motion gets worse here even if the averages look fine.
        m = GROUPS["from image"](src) & np.isfinite(speed)
        if m.sum() >= 20:
            cut = np.quantile(speed[m], 1 - FAST_SHARE)
            fast = m & (speed >= cut)
            out["fast"] = {"frames": int(fast.sum()), "min_speed_mm_per_frame": float(cut)}
            for name, v in list(rows.items()) + list(world["from image"].items()):
                vals = v[fast & np.isfinite(v)]
                out["fast"][name] = float(vals.mean()) if len(vals) else None
    for g, pick in GROUPS.items():
        m = pick(src)
        out[g] = {"frames": int(m.sum())}
        for name, v in list(rows.items()) + list(world[g].items()):
            vals = v[m & np.isfinite(v)]
            out[g][name] = float(vals.mean()) if len(vals) else None
    n = int(in_view.sum())
    out["coverage"] = {
        "gt_in_view": n,
        "from_image": float((in_view & (src >= clipdata.SOURCE_IMAGE_INTERP)).sum() / max(n, 1)),
        "infilled_only": float((in_view & (src == clipdata.SOURCE_INFILLED)).sum() / max(n, 1)),
        "nothing": float((in_view & (src == clipdata.SOURCE_MISSING)).sum() / max(n, 1)),
        "gt_out_of_view": int((~in_view).sum()),
        "out_of_view_with_estimate": float(((~in_view) & (src >= clipdata.SOURCE_INFILLED)).sum()
                                           / max(int((~in_view).sum()), 1)),
    }
    return out


def fmt(v):
    return "   --" if v is None else "%6.1f" % v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--clip", required=True, help="clip folder name inside each sequence folder")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*", help="score only these sequence folders")
    args = ap.parse_args()

    per_seq, skipped = {}, []
    for d in sorted(glob.glob(os.path.join(args.work, "*", "gt.npz"))):
        seq_dir = os.path.dirname(d)
        name = os.path.basename(seq_dir)
        if args.only and name not in args.only:
            continue
        if not os.path.exists(os.path.join(seq_dir, args.clip, "clip.npz")):
            skipped.append(name)
            continue
        per_seq[name] = score_sequence(seq_dir, args.clip)
    if not per_seq:
        sys.exit("no sequence has a %s clip" % args.clip)

    names = list(GROUPS)
    cols = ["PA", "PA-16", "px", "cam", "dz", "W", "WA", "W-sim", "WA-sim", "acc", "fill"]
    result = {"clip": args.clip, "skipped": skipped, "sequences": {}}
    print("%-24s %-13s %7s | %s" % ("sequence", "estimate", "frames", " ".join("%6s" % c for c in cols)))
    base_cols = [c for c in cols if c not in dict((n, k) for k, n in WORLD)]
    pooled_rows = {c: [] for c in base_cols}
    pooled_world = {g: {n: [] for _, n in WORLD} for g in names}
    pooled_src, pooled_view, pooled_speed = [], [], []
    for name, s in per_seq.items():
        world = {g: world_rows(s, GROUPS[g](s["source"])) for g in names}
        summ = summarise(s["rows"], world, s["source"], s["in_view"])
        result["sequences"][name] = {"frames": s["frames"], "hands": summ, "camera": s["camera"]}
        for g in names:
            print("%-24s %-13s %7d | %s" % (name if g == names[0] else "", g, summ[g]["frames"],
                                            " ".join(fmt(summ[g][c]) for c in cols)))
        for c in base_cols:
            pooled_rows[c].append(s["rows"][c])
        for g in names:
            for _, n in WORLD:
                pooled_world[g][n].append(world[g][n])
        pooled_src.append(s["source"])
        pooled_view.append(s["in_view"])
        pooled_speed.append(s["speed"])
    rows = {c: np.concatenate(v, axis=1) for c, v in pooled_rows.items()}
    src, view = np.concatenate(pooled_src, axis=1), np.concatenate(pooled_view, axis=1)
    world = {g: {n: np.concatenate(v, axis=1) for n, v in pooled_world[g].items()} for g in names}
    pooled = summarise(rows, world, src, view, np.concatenate(pooled_speed, axis=1))
    result["pooled"] = pooled
    for g in names:
        print("%-24s %-13s %7d | %s" % ("ALL" if g == names[0] else "", g, pooled[g]["frames"],
                                        " ".join(fmt(pooled[g][c]) for c in cols)))
    if "fast" in pooled:
        f = pooled["fast"]
        print("%-24s %-13s %7d | %s   (from image, wrist faster than %.1f mm/frame)" % (
            "", "fastest 10%", f["frames"], " ".join(fmt(f[c]) for c in cols), f["min_speed_mm_per_frame"]))
    c = pooled["coverage"]
    print("\ncoverage (hand-frames): ground truth in view %d: estimated from the image %.1f%%, infilled only %.1f%%, "
          "nothing %.1f%% | out of view %d: has an estimate anyway %.1f%%" % (
              c["gt_in_view"], 100 * c["from_image"], 100 * c["infilled_only"], 100 * c["nothing"],
              c["gt_out_of_view"], 100 * c["out_of_view_with_estimate"]))
    print("\n%-24s %7s %9s %10s %9s %8s %12s" % ("camera", "frames", "path m", "ATE rigid", "ATE sim", "scale", "rot deg/frame"))
    for name, s in per_seq.items():
        k = s["camera"]
        print("%-24s %7d %9.2f %10.1f %9.1f %8.3f %12.3f" % (
            name, s["frames"], k["path_length_m"], k["ate_rigid_mm"], k["ate_sim_mm"], k["scale_pred_to_gt"],
            k["rot_rel_deg_per_frame"]))
    if skipped:
        print("\nno clip for: " + ", ".join(skipped))
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1)


if __name__ == "__main__":
    main()
