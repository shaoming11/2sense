"""Stage 6, hands only, version 0 (PROPOSED): one smooth, consistent hand trajectory per clip.

    python stage6_hands.py --clip <clip in> --kp2d kp2d.npz --mano <MANO folder> --out <clip out>

Reads a clip (pipeline/clipdata.py) from any stage 2 candidate plus 2D keypoints
from an independent detector, and writes a clip in the same format. The camera is
taken as given and not changed.

What is solved for, per hand:
  wrist rotation and position per frame, finger pose per frame, ONE shape per clip.

What pulls on it (each residual is divided by its sigma, so a weight of 1 means
"this term counts as much as its sigma says"). The sigmas are the knobs; they were
chosen here, not taken from a source:

  2D        projected joints -> detected 2D keypoints. Robust (Huber), weighted by
            the detector's score. Only on frames with a detection.
  anchor    stay near the candidate: wrist position (loose) and the hand's
            wrist-relative joints (tighter). The 2D term says nothing about depth
            along the viewing ray, so this is what holds depth and hidden fingers.
  smooth    low acceleration of the joints in the world frame.
  shape     the one shape stays near the candidate's median shape.

Known limits:
  * One camera cannot tell a big hand far away from a small hand close up. The shape
    prior settles it, so the fitted hand's size in metres is the candidate's, not a
    measurement.
  * Frames are treated as evenly spaced in time.
  * No joint limits, no depth term, no contact: those stage 6 terms need inputs
    that do not exist yet.
  * Frames where the candidate has no estimate stay missing. Nothing is invented.
"""
import argparse
import copy
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import mano_torch  # noqa: E402

DEFAULTS = {
    "sigma_px": 3.0,            # 2D keypoint noise, pixels
    "huber_px": 18.0,           # beyond this a 2D residual counts linearly
    "sigma_wrist_mm": 80.0,     # anchor: wrist position, frames estimated from the image
    "sigma_wrist_infill_mm": 150.0,   # the same on frames the candidate only infilled
    "sigma_rel_mm": 16.0,       # anchor: wrist-relative joints
    "sigma_acc_mm": 2.0,        # smoothness: joint acceleration, mm/frame^2
    "sigma_beta": 1.0,          # shape prior (MANO shape units)
    "assign_gate": 0.6,         # a detection belongs to a hand if within this x its own size
}


def project(joints_world, T_cam_world, K):
    cam = torch.einsum("tij,tnj->tni", T_cam_world[:, :3, :3], joints_world) + T_cam_world[:, None, :3, 3]
    uv = torch.einsum("ij,tnj->tni", K, cam)
    return uv[..., :2] / uv[..., 2:].clamp(min=1e-3), cam[..., 2]


def assign_detections(kp2d, uv_pred, gate):
    """Give each detection to left or right by where the candidate's hands project.

    kp2d: det_kp (T, 2, 21, 2), det_score (T, 2). uv_pred (2, T, 21, 2) with NaN.
    Returns target (2, T, 21, 2) with NaN, weight (2, T).
    """
    det, score = kp2d["det_kp"], kp2d["det_score"]
    T = uv_pred.shape[1]
    target = np.full((2, T, 21, 2), np.nan)
    weight = np.zeros((2, T))
    for t in range(min(T, len(det))):
        cost = np.full((2, 2), np.inf)                       # [detection, hand]
        for i in range(2):
            if score[t, i] <= 0:
                continue
            size = np.ptp(det[t, i], axis=0).max()
            for h in range(2):
                if np.isfinite(uv_pred[h, t]).all():
                    d = np.linalg.norm(det[t, i] - uv_pred[h, t], axis=1).mean()
                    if d < gate * size:
                        cost[i, h] = d
        straight, crossed = cost[0, 0] + cost[1, 1], cost[0, 1] + cost[1, 0]
        if np.isfinite(straight) or np.isfinite(crossed):
            pairs = ((0, 0), (1, 1)) if straight <= crossed else ((0, 1), (1, 0))
        else:                                                # at most one usable pairing
            i, h = np.unravel_index(np.argmin(cost), cost.shape)
            pairs = ((i, h),)
        for i, h in pairs:
            if np.isfinite(cost[i, h]):
                target[h, t] = det[t, i]
                weight[h, t] = score[t, i]
    return target, weight


def fit_hand(model, a, h, target, weight, T_cam_world, K, cfg, iters, log):
    """Optimise one hand. Returns dict of arrays for the frames in `idx`, and idx."""
    src = a["hand_source"][h]
    idx = np.where(src >= clipdata.SOURCE_INFILLED)[0]
    if len(idx) < 3:
        return None, idx
    tt = lambda x: torch.as_tensor(x, dtype=torch.float64)  # noqa: E731
    rot0, pose0, trans0 = (tt(a[k][h][idx]) for k in ("hand_global_orient", "hand_pose", "hand_transl"))
    from_image = src[idx] >= clipdata.OBSERVED_FROM
    beta0 = tt(np.median(a["hand_betas"][h][idx][from_image] if from_image.any() else a["hand_betas"][h][idx], axis=0))
    joints0 = tt(a["hand_joints"][h][idx])
    Tcw = tt(T_cam_world[idx])
    Kt = tt(K)
    tgt = tt(np.nan_to_num(target[h][idx]))
    w2d = tt(weight[h][idx] * np.isfinite(target[h][idx]).all(axis=(1, 2)))
    sig_wrist = tt(np.where(from_image, cfg["sigma_wrist_mm"], cfg["sigma_wrist_infill_mm"])) / 1000.0
    # frames t-1, t, t+1 all present and consecutive
    mid = np.where((idx[2:] - idx[:-2]) == 2)[0] + 1
    mid_t = torch.as_tensor(mid)

    rot, pose, trans, beta = (x.clone().requires_grad_(True) for x in (rot0, pose0, trans0, beta0))
    N = len(idx)

    def terms():
        _, j = model(rot, pose, beta.expand(N, 10), trans, joints_only=True)
        uv, z = project(j, Tcw, Kt)
        r = torch.linalg.norm(uv - tgt, dim=2)                                  # (N, 21) px
        hub = torch.where(r < cfg["huber_px"], r ** 2, 2 * cfg["huber_px"] * r - cfg["huber_px"] ** 2)
        n2d = w2d.sum().clamp(min=1) * 21
        out = {"2D": (w2d[:, None] * hub).sum() / cfg["sigma_px"] ** 2 / n2d * (w2d.sum() / N)}
        out["anchor wrist"] = (((j[:, 0] - joints0[:, 0]).pow(2).sum(1)) / sig_wrist ** 2).mean()
        rel, rel0 = j - j[:, :1], joints0 - joints0[:, :1]
        out["anchor pose"] = (rel - rel0).pow(2).sum(2).mean() / (cfg["sigma_rel_mm"] / 1000) ** 2
        if len(mid):
            acc = j[mid_t + 1] - 2 * j[mid_t] + j[mid_t - 1]
            out["smooth"] = acc.pow(2).sum(2).mean() / (cfg["sigma_acc_mm"] / 1000) ** 2 * (len(mid) / N)
        out["shape"] = (beta - beta0).pow(2).sum() / cfg["sigma_beta"] ** 2   # not per frame: counts like N frames
        return out, uv, j

    def stats(uv, j):
        r = torch.linalg.norm(uv - tgt, dim=2)[w2d > 0]
        acc = (j[mid_t + 1] - 2 * j[mid_t] + j[mid_t - 1]).norm(dim=2).mean() * 1000 if len(mid) else float("nan")
        return (float(r.mean()) if len(r) else float("nan")), float(acc)

    with torch.no_grad():
        t0, uv, j = terms()
        before = stats(uv, j)
    # Two passes: wrist and shape first, then fingers as well.
    for params in ([rot, trans, beta], [rot, trans, beta, pose]):
        opt = torch.optim.LBFGS(params, max_iter=iters, history_size=50, line_search_fn="strong_wolfe",
                                tolerance_grad=1e-9, tolerance_change=1e-12)

        def closure():
            opt.zero_grad()
            total = sum(terms()[0].values())
            total.backward()
            return total
        opt.step(closure)
    with torch.no_grad():
        t1, uv, j = terms()
        after = stats(uv, j)
        _, joints = model(rot, pose, beta.expand(N, 10), trans, joints_only=True)
    log("  %s: %d frames, %d with a 2D detection | 2D residual %.1f -> %.1f px | "
        "acceleration %.2f -> %.2f mm/frame^2 | shape moved %.2f" % (
            clipdata.HAND_ORDER[h], N, int((w2d > 0).sum()), before[0], after[0], before[1], after[1],
            float((beta - beta0).detach().norm())))
    log("     cost  " + "  ".join("%s %.2f->%.2f" % (k, float(t0[k]), float(t1[k])) for k in t1))
    res = {"hand_global_orient": rot, "hand_pose": pose, "hand_transl": trans,
           "hand_betas": beta.expand(N, 10), "hand_joints": joints}
    return {k: v.detach().numpy() for k, v in res.items()}, idx


def run(clip_in, kp2d_path, mano_dir, clip_out, cfg, iters=200, holdout=0, log=print):
    meta, a = clipdata.load(clip_in)
    models = mano_torch.load_pair(mano_dir, **mano_torch.convention_for(meta))
    worst = mano_torch.check_clip(models, a)
    if worst > 0.1:
        sys.exit("this MANO does not reproduce the clip's joints (off by %.2f mm); refusing to fit" % worst)
    T = meta["n_frames"]
    K = a["cam_K"]
    if K.ndim != 2:
        sys.exit("per-frame intrinsics are not handled yet")
    T_cam_world = np.linalg.inv(a["cam_T_world_cam"])

    kp2d = np.load(kp2d_path, allow_pickle=True)
    if tuple(kp2d["image_size"]) != tuple(meta["image_size"]):
        sys.exit("2D keypoints are for a %s image, the clip is %s" % (kp2d["image_size"], meta["image_size"]))
    with torch.no_grad():
        uv_pred = np.stack([project(torch.as_tensor(np.nan_to_num(a["hand_joints"][h])),
                                    torch.as_tensor(T_cam_world), torch.as_tensor(K))[0].numpy() for h in (0, 1)])
    uv_pred[~np.isfinite(a["hand_joints"]).all(axis=(2, 3))] = np.nan
    target, weight = assign_detections(kp2d, uv_pred, cfg["assign_gate"])
    held = np.zeros(T, dtype=bool)
    if holdout:
        held[::holdout] = True
    fit_weight = weight * ~held

    out = {k: v.copy() for k, v in a.items()}
    for h in (0, 1):
        res, idx = fit_hand(models[h], a, h, target, fit_weight, T_cam_world, K, cfg, iters, log)
        if res is None:
            continue
        for k, v in res.items():
            out[k][h][idx] = v

    if holdout:   # 2D error on frames whose detections the fit never saw
        with torch.no_grad():
            for name, arr in (("before", a), ("after", out)):
                e = []
                for h in (0, 1):
                    uv = project(torch.as_tensor(np.nan_to_num(arr["hand_joints"][h])), torch.as_tensor(T_cam_world),
                                 torch.as_tensor(K))[0].numpy()
                    m = held & (weight[h] > 0) & np.isfinite(arr["hand_joints"][h]).all(axis=(1, 2))
                    e.append(np.linalg.norm(uv[m] - target[h][m], axis=2).ravel())
                e = np.concatenate(e)
                log("  held-out frames (every %d, %d keypoints): 2D residual %s %.1f px" % (
                    holdout, len(e), name, e.mean() if len(e) else float("nan")))

    meta = copy.deepcopy(meta)
    tag = "stage6_hands v0 (2D from %s)" % str(kp2d["producer"]) if "producer" in kp2d.files else "stage6_hands v0"
    for k in ("hand_global_orient", "hand_pose", "hand_transl", "hand_betas", "hand_joints"):
        meta["fields"][k] = {"stage": 6, "producer": tag + " on " + meta["fields"][k]["producer"], "status": "estimated"}
    meta["stage6_hands"] = {"version": 0, "settings": cfg, "holdout_every": holdout,
                            "frames_with_2d": {clipdata.HAND_ORDER[h]: int((fit_weight[h] > 0).sum()) for h in (0, 1)},
                            "note": "one shape per hand per clip; hand size in metres is the candidate's, not measured"}
    # The 2D evidence goes into the clip too (every assigned detection, held-out ones included).
    out["hand_kp2d"], out["hand_kp2d_conf"] = target, weight
    src = str(kp2d["producer"]) if "producer" in kp2d.files else "unknown detector"
    meta["fields"]["hand_kp2d"] = {"stage": 2, "producer": src + "; given to left or right by stage6_hands.py",
                                   "status": "estimated"}
    meta["fields"]["hand_kp2d_conf"] = {"stage": 2, "producer": src, "status": "estimated"}
    clipdata.save(clip_out, meta, out)
    errors, _ = clipdata.validate(clip_out)
    for e in errors:
        log("ERROR: " + e)
    return not errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--kp2d", required=True)
    ap.add_argument("--mano", required=True, help="folder holding MANO_LEFT.pkl and MANO_RIGHT.pkl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--iters", type=int, default=200)
    ap.add_argument("--holdout", type=int, default=0,
                    help="hide the 2D keypoints of every Nth frame from the fit and report the error there")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k, type=float, default=v)
    args = ap.parse_args()
    cfg = {k: getattr(args, k) for k in DEFAULTS}
    print("%s -> %s" % (args.clip, args.out))
    ok = run(args.clip, args.kp2d, args.mano, args.out, cfg, args.iters, args.holdout)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
