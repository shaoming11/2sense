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
  outline   (only with --masks) the drawn hand mesh should fill the hand's mask and stay inside it.
            Mesh vertices that project outside the mask are pulled in; points on the mask's outline
            are pulled toward the nearest projected vertex. Both robust, so a finger hidden behind an
            object (missing from the mask) or a stray piece of mask stops pulling once it is far off.
            This is the term that sees the hand's size on screen; with it the wrist is left loose
            along the viewing ray (sigma_wrist_ray_mask_mm) so that size can set the distance.
  smooth    low acceleration of the joints in the world frame.
  shape     the one shape stays near the candidate's median shape.

Known limits:
  * Depth from the footprint (footprint_depth, 5 Dec 2026): with --betas given, the candidate is moved along its
    viewing ray until its projection is the size of the detected keypoints. See fit_hand.
  * Without a given shape the fitted hand draws about 8% smaller than the real one and sits about 15% too far (OakInk2, HaWoR).
    sigma_wrist_ray_mm, depth_factor and kp2d_scale were added on 3 Dec 2026 to fix that and did not:
    the detector's keypoints are not a reliable measure of hand size. Their defaults leave the fit as it was.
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
    "sigma_wrist_ray_mm": 80.0,       # anchor: wrist position ALONG the camera's viewing ray (see "depth" in the docstring)
    "sigma_mask_px": 3.0,             # outline term noise, pixels (used only when masks are given)
    "mask_robust_px": 12.0,           # beyond about this an outline residual stops counting more
    "sigma_wrist_ray_mask_mm": 400.0, # along-ray wrist anchor on frames that have a mask
    "depth_factor": 0.0,              # 1 = also solve one wrist-distance factor per hand per clip. Off: it did not help (project doc, stage 6)
    "kp2d_scale": 1.0,                # detected keypoints are spread about their own centre by this factor before fitting
    "footprint_depth": 0.0,           # 1 = before the fit, move the candidate along its viewing ray until its projection is the size of the 2D keypoints (needs a fixed shape; see "depth from the footprint")
    "footprint_window": 15,           # frames in the running median of that per-frame factor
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


OUTLINE_PTS, FIELD_DOWN = 64, 4


def outline_inputs(mask, box, wrist_uv, mcp_uv):
    """One frame's mask -> (distance-to-mask field at 1/FIELD_DOWN size, OUTLINE_PTS outline points) or None.

    The field is 0 inside the mask and outside the detector's box (the mask was cut there, so
    nothing is known). Outline points are kept only on the finger side of the wrist and away
    from the box and image edges, where the outline is a cut and not the hand's edge.
    """
    import cv2
    H, W = mask.shape
    if mask.sum() < 400 or not np.isfinite(box).all() or not np.isfinite(wrist_uv).all():
        return None
    x0, y0, x1, y1 = box
    field = cv2.distanceTransform((~mask).astype(np.uint8), cv2.DIST_L2, 3)
    yy, xx = np.mgrid[0:H, 0:W]
    field[(xx < x0 + 2) | (xx > x1 - 2) | (yy < y0 + 2) | (yy > y1 - 2)] = 0
    field = cv2.resize(field, (W // FIELD_DOWN, H // FIELD_DOWN), interpolation=cv2.INTER_AREA)
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=len)[:, 0].astype(np.float64)
    axis = mcp_uv - wrist_uv
    L = np.linalg.norm(axis)
    if L < 5:
        return None
    keep = ((c - wrist_uv) @ (axis / L) > 0.15 * L) & (c[:, 0] > x0 + 3) & (c[:, 0] < x1 - 3) & (c[:, 1] > y0 + 3) & (c[:, 1] < y1 - 3) \
        & (c[:, 0] > 2) & (c[:, 0] < W - 3) & (c[:, 1] > 2) & (c[:, 1] < H - 3)
    c = c[keep]
    if len(c) < OUTLINE_PTS:
        return None
    return field, c[np.linspace(0, len(c) - 1, OUTLINE_PTS).astype(int)]


def fit_hand(model, a, h, target, weight, T_cam_world, K, cfg, iters, log, masks=None, boxes=None):
    """Optimise one hand. Returns dict of arrays for the frames in `idx`, and idx."""
    src = a["hand_source"][h]
    idx = np.where(src >= clipdata.SOURCE_INFILLED)[0]
    if len(idx) < 3:
        return None, idx
    tt = lambda x: torch.as_tensor(x, dtype=torch.float64)  # noqa: E731
    rot0, pose0, trans0 = (tt(a[k][h][idx]) for k in ("hand_global_orient", "hand_pose", "hand_transl"))
    from_image = src[idx] >= clipdata.OBSERVED_FROM
    beta0 = tt(np.median(a["hand_betas"][h][idx][from_image] if from_image.any() else a["hand_betas"][h][idx], axis=0))
    if cfg.get("given_betas") is not None:      # row 6.3: the wearer's measured hand shape, held fixed (see --betas)
        beta0 = tt(cfg["given_betas"][h])
    joints0 = tt(a["hand_joints"][h][idx])
    Tcw = tt(T_cam_world[idx])
    Kt = tt(K)
    tgt = tt(np.nan_to_num(target[h][idx]))
    w2d = tt(weight[h][idx] * np.isfinite(target[h][idx]).all(axis=(1, 2)))
    sig_wrist = tt(np.where(from_image, cfg["sigma_wrist_mm"], cfg["sigma_wrist_infill_mm"])) / 1000.0
    sig_ray = torch.maximum(sig_wrist, tt(cfg["sigma_wrist_ray_mm"] / 1000.0))
    # outline term inputs
    mk = None
    if masks is not None:
        with torch.no_grad():
            uv0 = project(joints0, Tcw, tt(K))[0].numpy()
        rows, fields, pts = [], [], []
        for n, t in enumerate(idx):
            if t >= masks.shape[1] or not from_image[n]:
                continue
            got = outline_inputs(masks[h, t], boxes[h, t], uv0[n, 0], uv0[n, 9])
            if got is not None:
                rows.append(n); fields.append(got[0]); pts.append(got[1])
        if len(rows) >= 3:
            mk = {"rows": torch.as_tensor(rows), "field": torch.as_tensor(np.stack(fields))[:, None].float(),
                  "pts": torch.as_tensor(np.stack(pts), dtype=torch.float32), "n": len(rows)}
            is_m = np.zeros(len(idx), bool); is_m[rows] = True
            sig_ray = torch.where(torch.as_tensor(is_m), torch.maximum(sig_ray, tt(cfg["sigma_wrist_ray_mask_mm"] / 1000.0)), sig_ray)
    if cfg["footprint_depth"] and cfg.get("given_betas") is not None and float(w2d.sum()) > 0:
        # Depth from the footprint. With the hand's size known, how big it draws says how far it is. Per frame with a
        # detection: factor = (spread of the candidate's projected joints, at the given shape) / (spread of the detected
        # keypoints); a running median over time drops single-frame keypoint noise; frames without a detection take
        # the factor of the nearest frames that have one. The candidate is then moved along its viewing ray by that
        # factor, and the anchors below hold it there.
        with torch.no_grad():
            _, jg = model(rot0, pose0, beta0.expand(len(idx), 10), trans0, joints_only=True)
            uvg = project(jg, Tcw, Kt)[0]
            spread = lambda u: (u - u.mean(1, keepdim=True)).norm(dim=2).mean(1)   # noqa: E731
            f = (spread(uvg) / spread(tgt).clamp(min=1e-6)).numpy(); got = (w2d > 0).numpy() & np.isfinite(f) & (f > 0.5) & (f < 2.0)
        if got.sum() >= 5:
            k = np.where(got)[0]; half = int(cfg["footprint_window"]) // 2
            fm = np.array([np.median(f[k[(k >= i - half) & (k <= i + half)]]) for i in k])
            fac = tt(np.interp(np.arange(len(idx)), k, fm))
            cam0 = torch.einsum("tij,tj->ti", Tcw[:, :3, :3], joints0[:, 0]) + Tcw[:, :3, 3]
            shift = torch.einsum("tji,tj->ti", Tcw[:, :3, :3], (fac - 1)[:, None] * cam0)     # world frame
            joints0 = joints0 + shift[:, None]; trans0 = trans0 + shift
            log("     depth from the footprint: factor median %.3f (%.3f to %.3f) from %d frames" % (float(np.median(fm)), fm.min(), fm.max(), got.sum()))
    wrist0_cam = torch.einsum("tij,tj->ti", Tcw[:, :3, :3], joints0[:, 0]) + Tcw[:, :3, 3]
    ray = torch.einsum("tji,tj->ti", Tcw[:, :3, :3], wrist0_cam / wrist0_cam.norm(dim=1, keepdim=True))   # unit, world frame
    if cfg["kp2d_scale"] != 1.0:
        centre = tgt.mean(1, keepdim=True)
        tgt = centre + cfg["kp2d_scale"] * (tgt - centre)
    # frames t-1, t, t+1 all present and consecutive
    mid = np.where((idx[2:] - idx[:-2]) == 2)[0] + 1
    mid_t = torch.as_tensor(mid)

    rot, pose, trans, beta = (x.clone().requires_grad_(True) for x in (rot0, pose0, trans0, beta0))
    N = len(idx)
    # One number per hand per clip: log of a factor on the candidate's wrist distance from the camera.
    # A candidate that puts the hand too far does so on every frame of a clip, detected or not, so the
    # correction is learned from the frames that have 2D keypoints and applied to all of them.
    dlog = torch.zeros((), dtype=torch.float64, requires_grad=True)
    use_depth_factor = bool(cfg["depth_factor"]) and float(w2d.sum()) > 0
    dist0 = wrist0_cam.norm(dim=1)

    def terms():
        v, j = model(rot, pose, beta.expand(N, 10), trans, joints_only=mk is None)
        uv, z = project(j, Tcw, Kt)
        if mk is not None:
            r_ = mk["rows"]
            vuv = project(v[r_], Tcw[r_], Kt)[0].float()                        # (M, 778, 2) px
            Hf, Wf = mk["field"].shape[-2:]
            g = torch.stack([(vuv[..., 0] / FIELD_DOWN + 0.5) / Wf * 2 - 1, (vuv[..., 1] / FIELD_DOWN + 0.5) / Hf * 2 - 1], -1)
            d_in = torch.nn.functional.grid_sample(mk["field"], g[:, None], align_corners=False, padding_mode="border")[:, 0, 0]
            d_cov = torch.cdist(mk["pts"], vuv).min(dim=2).values               # (M, OUTLINE_PTS) px
            c2 = cfg["mask_robust_px"] ** 2
            rho = lambda d: c2 * d ** 2 / (d ** 2 + c2)                         # noqa: E731
            mask_cost = ((rho(d_in).mean() + rho(d_cov).mean()) / cfg["sigma_mask_px"] ** 2 * (mk["n"] / N)).double()
        r = torch.linalg.norm(uv - tgt, dim=2)                                  # (N, 21) px
        hub = torch.where(r < cfg["huber_px"], r ** 2, 2 * cfg["huber_px"] * r - cfg["huber_px"] ** 2)
        n2d = w2d.sum().clamp(min=1) * 21
        out = {"2D": (w2d[:, None] * hub).sum() / cfg["sigma_px"] ** 2 / n2d * (w2d.sum() / N)}
        dw = j[:, 0] - (joints0[:, 0] + ((torch.exp(dlog) - 1) * dist0)[:, None] * ray)
        along = (dw * ray).sum(1)
        if mk is not None:
            out["outline"] = mask_cost
        out["anchor wrist"] = ((dw - along[:, None] * ray).pow(2).sum(1) / sig_wrist ** 2 + along ** 2 / sig_ray ** 2).mean()
        rel, rel0 = j - j[:, :1], joints0 - joints0[:, :1]
        out["anchor pose"] = (rel - rel0).pow(2).sum(2).mean() / (cfg["sigma_rel_mm"] / 1000) ** 2
        if len(mid):
            acc = j[mid_t + 1] - 2 * j[mid_t] + j[mid_t - 1]
            out["smooth"] = acc.pow(2).sum(2).mean() / (cfg["sigma_acc_mm"] / 1000) ** 2 * (len(mid) / N)
        out["shape"] = (beta - beta0).pow(2).sum() / (1e-3 if cfg.get("given_betas") is not None else cfg["sigma_beta"]) ** 2   # not per frame: counts like N frames
        return out, uv, j

    def stats(uv, j):
        r = torch.linalg.norm(uv - tgt, dim=2)[w2d > 0]
        acc = (j[mid_t + 1] - 2 * j[mid_t] + j[mid_t - 1]).norm(dim=2).mean() * 1000 if len(mid) else float("nan")
        return (float(r.mean()) if len(r) else float("nan")), float(acc)

    with torch.no_grad():
        t0, uv, j = terms()
        before = stats(uv, j)
    # Two passes: wrist and shape first, then fingers as well.
    extra = [dlog] if use_depth_factor else []
    for params in ([rot, trans, beta] + extra, [rot, trans, beta, pose] + extra):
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
    if mk is not None:
        log("     outline term on %d frames" % mk["n"])
    log("  %s: %d frames, %d with a 2D detection | 2D residual %.1f -> %.1f px | "
        "acceleration %.2f -> %.2f mm/frame^2 | shape moved %.2f" % (
            clipdata.HAND_ORDER[h], N, int((w2d > 0).sum()), before[0], after[0], before[1], after[1],
            float((beta - beta0).detach().norm())))
    log("     wrist distance factor %.3f" % float(torch.exp(dlog)))
    log("     cost  " + "  ".join("%s %.2f->%.2f" % (k, float(t0[k]), float(t1[k])) for k in t1))
    res = {"hand_global_orient": rot, "hand_pose": pose, "hand_transl": trans,
           "hand_betas": beta.expand(N, 10), "hand_joints": joints}
    return {k: v.detach().numpy() for k, v in res.items()}, idx


def run(clip_in, kp2d_path, mano_dir, clip_out, cfg, iters=200, holdout=0, log=print, masks_path="", boxes_path="", betas_path=""):
    meta, a = clipdata.load(clip_in)
    cfg = dict(cfg, given_betas=np.load(betas_path).tolist() if betas_path else None)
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

    masks = boxes = None
    if masks_path:
        masks, boxes = np.load(masks_path)["masks"], np.load(boxes_path)["det_boxes"]
        if masks.shape[2:] != (meta["image_size"][1], meta["image_size"][0]):
            sys.exit("masks are %s, the clip's image is %s" % (masks.shape[2:], meta["image_size"]))
    out = {k: v.copy() for k, v in a.items()}
    for h in (0, 1):
        res, idx = fit_hand(models[h], a, h, target, fit_weight, T_cam_world, K, cfg, iters, log, masks, boxes)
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
    ap.add_argument("--masks", default="", help="hand masks (2,T,H,W), e.g. from box/components/sam2/hand_masks.py; turns the outline term on")
    ap.add_argument("--boxes", default="", help="the detector boxes the masks were prompted with (det_boxes (2,T,4)); needed with --masks")
    ap.add_argument("--betas", default="", help="npy (2, 10): the wearer's MANO shape, left then right, measured once; held fixed so the "
                    "outline term sets the distance (row 6.3). Without it the shape stays near the candidate's")
    ap.add_argument("--holdout", type=int, default=0,
                    help="hide the 2D keypoints of every Nth frame from the fit and report the error there")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k, type=float, default=v)
    args = ap.parse_args()
    cfg = {k: getattr(args, k) for k in DEFAULTS}
    print("%s -> %s" % (args.clip, args.out))
    ok = run(args.clip, args.kp2d, args.mano, args.out, cfg, args.iters, args.holdout, masks_path=args.masks, boxes_path=args.boxes, betas_path=args.betas)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
