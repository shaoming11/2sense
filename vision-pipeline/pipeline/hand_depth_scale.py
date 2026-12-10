"""Hand distance from a depth map, hand size from the mask: one size factor per clip. PROPOSED.

    python pipeline/hand_depth_scale.py --clip clip_final_mano_sized --hand_masks hand_masks_sam2.npz --depth depth_metric3d.npz
        --mano <MANO folder> --out clip_final_mano_depth [--gt <sequence folder>] [--per_hand 0] [--k 0]

Runs after hand_mask_size.py, which leaves each hand drawing the same size as its SAM 2 mask. That fixes size
over distance only: a hand 10% bigger and 10% farther draws the same. hand_mask_size.py takes the size from
the hand's given shape and lets the distance follow. This step takes the distance from a depth map and lets the
size follow:
  * measure, per measured hand-frame: over the pixels inside both the mask and the mesh's outline (each shrunk by
    --erode px), the median of (depth map) / (depth of the mesh's visible surface). That is how much farther the
    depth map puts the hand's skin than the mesh has it;
  * k = the median of those over the clip, both hands together (--per_hand 1: one per hand). One number, because
    a hand does not change size and a depth map's error at the hand changes from frame to frame;
  * apply: every hand on every frame is scaled by k about the camera centre: k times as far and k times as big.
    The drawing does not change (checked: the largest move of a projected vertex is printed).
Output: the clip with hand_scale (2,) = k, hand_joints scaled, and hand_transl moved so that
  vertices = hand_scale * MANO(orient, pose, betas, transl = 0) + hand_transl
(render_compare.clip_vertices applies this). <out>/hand_depth_scale.npz holds the per-frame ratios.
The result is as good as the depth map is at the hand, and no better. --depth takes any file in
depth_metric3d.npz's layout (depth (T, h, w) metres, 0 = no reading), so the source can be swapped.
--k sets the factor by hand (for a test). --gt only prints the error against gt.npz; nothing is fitted to it.
"""
import argparse, copy, os, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def surface_depth(v, faces, K, box):
    """Depth of the mesh's visible surface inside box (x0, y0, x1, y1), 0 where the mesh is not drawn: faces painted far to near."""
    x0, y0, x1, y1 = box; uv = v @ K.T; uv = uv[:, :2] / uv[:, 2:] - (x0, y0); z = v[faces, 2].mean(1); img = np.zeros((y1 - y0, x1 - x0), np.float32)
    for i in np.argsort(-z):
        cv2.fillConvexPoly(img, np.round(uv[faces[i]]).astype(np.int32), float(z[i]))
    return img


def ratios(Vc, faces, K, HM, D, use, erode):
    """(2, T) median of depth map over mesh surface depth on each usable hand-frame, and the pixel count."""
    T = Vc[0].shape[0]; r = np.full((2, T), np.nan); n = np.zeros((2, T), int); H, W = HM.shape[2:]; ker = np.ones((erode, erode), np.uint8)
    for h in (0, 1):
        for t in np.where(use[h])[0]:
            v = Vc[h][t]
            if t >= len(D) or not np.isfinite(v).all() or (v[:, 2] < 0.05).any() or not D[t].any():
                continue
            uv = v @ K.T; uv = uv[:, :2] / uv[:, 2:]
            x0, y0 = np.clip(np.floor(uv.min(0)).astype(int) - 2, 0, (W - 1, H - 1)); x1, y1 = np.clip(np.ceil(uv.max(0)).astype(int) + 3, (x0 + 1, y0 + 1), (W, H))
            zs = surface_depth(v, faces[h], K, (x0, y0, x1, y1))
            m = cv2.erode(HM[h, t, y0:y1, x0:x1].astype(np.uint8), ker).astype(bool) & cv2.erode((zs > 0).astype(np.uint8), ker).astype(bool)
            d = cv2.resize(D[t].astype(np.float32), (W, H), interpolation=cv2.INTER_NEAREST)[y0:y1, x0:x1]; m &= d > 0.05
            if m.sum() >= 150:
                r[h, t] = np.median(d[m] / zs[m]); n[h, t] = m.sum()
    return r, n


def report_gt(gt_dir, c, tag):
    g = np.load(os.path.join(gt_dir, "gt.npz")); G = g["cam_T_cam_world"]; Tcw = np.linalg.inv(c["cam_T_world_cam"])
    Jt = np.einsum("tij,htnj->htni", G[:, :3, :3], g["hand_joints_world"]) + G[None, :, None, :3, 3]
    Jm = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], c["hand_joints"]) + Tcw[None, :, None, :3, 3]
    for h in (0, 1):
        ok = np.isfinite(Jt[h]).all((1, 2)) & np.isfinite(Jm[h]).all((1, 2)) & (c["hand_source"][h] >= clipdata.OBSERVED_FROM if "hand_source" in c else True)
        if ok.sum():
            e = 1000 * np.linalg.norm(Jm[h][ok] - Jt[h][ok], axis=2).mean(1)
            print("  truth, %s, %s (%d observed frames): joint error mean %.0f mm, median %.0f; distance / true %.3f (median)" % (
                tag, clipdata.HAND_ORDER[h], ok.sum(), e.mean(), np.median(e), np.median(Jm[h][ok][:, :, 2].mean(1) / Jt[h][ok][:, :, 2].mean(1))))


def run(a):
    import render_compare as rc
    meta, c, Vc, faces = rc.clip_vertices(a.clip, a.mano); K = c["cam_K"]; Twc = c["cam_T_world_cam"]; T = meta["n_frames"]
    HM = np.load(a.hand_masks)["masks"]; D = np.load(a.depth)["depth"]
    ms = os.path.join(a.clip, "hand_mask_size.npz")
    if os.path.exists(ms):                                # frames where the mesh was fitted to its mask and ended up overlapping it
        z = np.load(ms); use = z["measured"] & (z["iou_after"] >= a.min_iou)
    else:
        print("no hand_mask_size.npz in the clip: using every frame with a mask; the mesh may not match its mask"); use = HM[:, :T].sum((2, 3)) >= 500
    r, n = ratios(Vc, faces, K, HM, D, use, a.erode); ok = np.isfinite(r)
    if ok.sum() < a.min_frames:
        sys.exit("only %d hand-frames with a depth reading on the hand; need %d" % (ok.sum(), a.min_frames))
    for h in (0, 1):
        if ok[h].sum():
            x = r[h][ok[h]]; half = [np.median(q) for q in np.array_split(x, 2)] if len(x) > 20 else [np.nan] * 2
            print("%s: depth map / mesh on %d frames: median %.3f, 10th to 90th percentile %.2f to %.2f; first half of the clip %.3f, second half %.3f" % (
                clipdata.HAND_ORDER[h], len(x), np.median(x), *np.percentile(x, [10, 90]), *half))
    k = np.array([np.median(r[h][ok[h]]) if ok[h].sum() >= a.min_frames else np.median(r[ok]) for h in (0, 1)]) if a.per_hand else np.full(2, np.median(r[ok]))
    if a.k:
        k = np.full(2, a.k)
    print("size factor applied: left %.3f, right %.3f (%s)" % (k[0], k[1], "set by hand" if a.k else "one per hand" if a.per_hand else "both hands together"))
    out = {x: v.copy() for x, v in c.items()}; k0 = c["hand_scale"] if "hand_scale" in c else np.ones(2); cam = Twc[:, :3, 3]
    for h in (0, 1):
        out["hand_joints"][h] = cam[:, None] + k[h] * (c["hand_joints"][h] - cam[:, None]); out["hand_transl"][h] = k[h] * c["hand_transl"][h] + (1 - k[h]) * cam
    out["hand_scale"] = k0 * k
    meta = copy.deepcopy(meta)
    meta.setdefault("fields", {})["hand_scale"] = {"stage": 6, "producer": "hand_depth_scale.py with " + os.path.basename(a.depth),
                                                   "status": "estimated: hand size that makes the mask-sized mesh sit at the depth map's distance; vertices = hand_scale * MANO(transl 0) + hand_transl"}
    clipdata.save(a.out, meta, out)
    for f in ("stage5_labels.npz", "fit_mano_joints.npz", "hand_mask_size.npz"):
        if os.path.exists(os.path.join(a.clip, f)):
            np.savez_compressed(os.path.join(a.out, f), **np.load(os.path.join(a.clip, f)))
    np.savez_compressed(os.path.join(a.out, "hand_depth_scale.npz"), ratio=r, pixels=n, k=k, depth=os.path.basename(a.depth))
    _, c2, V2, _ = rc.clip_vertices(a.out, a.mano); mv = 0.0
    for h in (0, 1):
        g = np.isfinite(Vc[h]).all((1, 2)) & (np.nan_to_num(Vc[h][:, :, 2], nan=1).min(1) > 0.05)
        if g.any():
            p = lambda V: (V[g] @ K.T)[:, :, :2] / (V[g] @ K.T)[:, :, 2:]  # noqa: E731
            mv = max(mv, float(np.abs(p(V2[h]) - p(Vc[h])).max())); print("  %s: distance to the hand, median %.3f m before, %.3f m after" % (clipdata.HAND_ORDER[h], np.median(Vc[h][g][:, :, 2]), np.median(V2[h][g][:, :, 2])))
    print("drawing unchanged: the largest move of a projected vertex is %.4f px" % mv)
    if a.gt:
        report_gt(a.gt, c, "before"); report_gt(a.gt, c2, "after")
    for e in clipdata.validate(a.out)[0]:
        print("ERROR: " + e)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for x in ("clip", "hand_masks", "depth", "mano", "out"):
        ap.add_argument("--" + x, required=True)
    ap.add_argument("--gt", default=""); ap.add_argument("--per_hand", type=int, default=0); ap.add_argument("--k", type=float, default=0.0)
    ap.add_argument("--erode", type=int, default=7, help="px shaved off the mask and the outline before reading depth, to keep the background out")
    ap.add_argument("--min_iou", type=float, default=0.6); ap.add_argument("--min_frames", type=int, default=30)
    run(ap.parse_args())
