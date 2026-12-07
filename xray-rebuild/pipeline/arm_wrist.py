"""Where the forearm says the hidden wrist is. PROPOSED. Input to free_space.py --arm.

    python pipeline/arm_wrist.py <run folder> [--clip clip_fs] [--out arm_wrist.npz]

Agreed with the user 7 Dec (their idea: "track the forearm and the visible arm. u can extend the forearm to map the
hand, and based on that u can infer the motion model better"). Reads arm_masks.npz (box/components/sam2/arm_masks.py:
hand and forearm as one SAM 2 track). Per frame:
  forearm   the arm mask minus the hand masks (dilated --hand_pad px). Kept when at least --min_px pixels.
  2D axis   from where the arm comes into the picture (its pixels on the picture's edge) to its farthest part
            (--end_pct percentile of the distance). The main axis of the pixels was tried first: where the hand is in
            view the forearm left is a short piece cut by the edge, wider than long, and the axis lay across the arm.
  3D        the forearm pixels lifted with the depth map (depth_metric3d_rs.npz), outliers trimmed, pushed --radius_m
            away from the camera (the depth map sees the skin, the wrist's centre is inside the arm). The end: the 2D end at
            the median depth of the last few percent along the 2D axis; the direction: from the first 30% (pixel mean,
            median depth) to it, so the line drawn back on the picture lies on the 2D axis (the median of the 3D points
            pulled it off the arm). Where the far end is within --min_in_px of the edge, no line: a strip along the edge.
  what ends it   the pixels just past the 2D end: an occluder (container_masks.npz / container_mask.npz,
            obj_masks_meshed.npz), the picture's edge, or neither. Where neither, the hand is in the open and should
            have been seen; the arm mask then likely holds the hand too, so its end is the fingertips: not used.
The wrist lies on the line at or past the end: how far past is not seen (free_space.py picks the least that hides
the hand). Checked on frames where the hand is seen and the arm too: the end against the seen wrist (printed:
distance, along the line, across it), on frames where the seen wrist lies on the hand mask and the hand mask touches
the arm: a HaWoR sighting without that is often the forearm or the bag taken for a hand. With --calibrate, the median along-line offset found there is added to every end.
Writes --out: end_w (T, 3) world, dir_w (T, 3) unit, valid (T,), ends_at (T,) 0 none 1 occluder 2 edge, end_uv (T, 2),
n_px (T,), and the check's numbers.
"""
import argparse, json, os, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def runs(mask):
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(e[::2], e[1::2]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_fs"); ap.add_argument("--out", default="arm_wrist.npz")
    ap.add_argument("--min_px", type=int, default=4000); ap.add_argument("--hand_pad", type=int, default=9); ap.add_argument("--end_pct", type=float, default=97)
    ap.add_argument("--radius_m", type=float, default=0.03, help="skin to the forearm's centre line")
    ap.add_argument("--min_in_px", type=float, default=40, help="the forearm's far end at least this far inside the picture")
    ap.add_argument("--min_len_px", type=float, default=60, help="the visible forearm, from where it enters the picture to its end, at least")
    ap.add_argument("--calibrate", action="store_true")
    a = ap.parse_args(); R = a.run.rstrip("/")
    _, c = clipdata.load(os.path.join(R, a.clip)); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); K = c["cam_K"]; T = len(Twc)
    lab = np.load(os.path.join(R, a.clip, "stage5_labels.npz"))["label"]; J = c["hand_joints"]; src = c["hand_source"]
    A = np.load(os.path.join(R, "arm_masks.npz")); AM = A["masks"]; h = int(A["hand"]); H, W = AM.shape[1:]
    HM = np.load(os.path.join(R, "hand_masks_sam2.npz"))["masks"].any(0)
    d = np.load(os.path.join(R, "depth_metric3d_rs.npz")); D, Kh = d["depth"], d["K_half"]
    di = {int("".join(ch for ch in str(f) if ch.isdigit())): i for i, f in enumerate(d["frames"])}
    occ = np.zeros((T, H, W), bool)
    cf = "container_masks.npz" if os.path.exists(os.path.join(R, "container_masks.npz")) else "container_mask.npz"
    for f in (cf, "obj_masks_meshed.npz"):
        if os.path.exists(os.path.join(R, f)):
            m = np.load(os.path.join(R, f))["masks"]; m = m.any(0) if m.ndim == 4 else m; n = min(T, len(m)); occ[:n] |= m[:n].astype(bool)
    sx, sy = D.shape[2] / W, D.shape[1] / H

    def occd(t):
        return cv2.dilate(occ[t].astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    end_w = np.full((T, 3), np.nan); dir_w = np.full((T, 3), np.nan); valid = np.zeros(T, bool); ends_at = np.zeros(T, int)
    end_uv = np.full((T, 2), np.nan); npx = np.zeros(T, int); prev_ent = None
    for t in range(T):
        i = di.get(t)
        fm = AM[t] & ~(cv2.dilate(HM[t].astype(np.uint8), np.ones((a.hand_pad, a.hand_pad), np.uint8)) > 0)
        fm = cv2.erode(fm.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        npx[t] = fm.sum()
        if i is None or npx[t] < a.min_px:
            continue
        vv, uu = np.nonzero(fm); P = np.stack([uu, vv], 1).astype(float)
        edge = (uu <= 3) | (uu >= W - 4) | (vv <= 3) | (vv >= H - 4)      # where the arm comes into the picture
        if edge.sum() > 20:
            ent = P[edge].mean(0)
        elif prev_ent is not None:
            ent = prev_ent
        else:
            continue
        prev_ent = ent
        dist = np.linalg.norm(P - ent, axis=1); far = np.percentile(dist, a.end_pct)
        if far < a.min_len_px:
            continue
        tip = P[dist >= far].mean(0); ax = (tip - ent) / np.linalg.norm(tip - ent)   # from the entry to the farthest part: along the forearm
        if min(tip[0], W - tip[0], tip[1], H - tip[1]) < a.min_in_px:          # a strip along the edge (the hand in view, the arm out of it): no line
            continue
        s2 = (P - ent) @ ax; e2 = np.percentile(s2, a.end_pct); band = np.abs(s2 - e2) < 15
        euv = P[band].mean(0); end_uv[t] = euv
        ahead = euv + ax * np.arange(5, 81, 5)[:, None]                   # what is just past the end, off the arm
        ins = (ahead[:, 0] >= 0) & (ahead[:, 0] < W) & (ahead[:, 1] >= 0) & (ahead[:, 1] < H)
        if (~ins[:8]).any():
            ends_at[t] = 2
        else:
            pu, pv = ahead[ins, 0].astype(int), ahead[ins, 1].astype(int); off = ~AM[t][pv, pu]
            if off.sum() >= 3 and occd(t)[pv[off], pu[off]].mean() >= 0.5:
                ends_at[t] = 1
        # 3D
        sub = np.random.default_rng(t).choice(len(uu), min(4000, len(uu)), replace=False)
        hu, hv = np.clip((uu[sub] * sx).astype(int), 0, D.shape[2] - 1), np.clip((vv[sub] * sy).astype(int), 0, D.shape[1] - 1)
        z = D[i][hv, hu].astype(float); ok = np.isfinite(z) & (z > 0.05)
        if ok.sum() < 200:
            continue
        z = z[ok]; med = np.median(z); mad = np.median(np.abs(z - med)) + 1e-3; k = np.abs(z - med) < 4 * mad
        Xc = np.stack([(hu[ok][k] - Kh[0, 2]) / Kh[0, 0] * z[k], (hv[ok][k] - Kh[1, 2]) / Kh[1, 1] * z[k], z[k]], 1)
        Xc = Xc + a.radius_m * Xc / np.linalg.norm(Xc, axis=1, keepdims=True)
        sk = ((P[sub][ok][k] - ent) @ ax)                                  # along the 2D axis, for each lifted point
        near, farp = sk <= np.percentile(sk, 30), sk >= np.percentile(sk, a.end_pct - 7)
        if near.sum() < 20 or farp.sum() < 20:
            continue

        def back(uv, zz):                                                  # a pixel at a depth, pushed to the arm's centre line
            x = np.array([(uv[0] - K[0, 2]) / K[0, 0] * zz, (uv[1] - K[1, 2]) / K[1, 1] * zz, zz]); return x + a.radius_m * x / np.linalg.norm(x)
        zk = z[k]; e3 = back(euv, float(np.median(zk[farp]))); n3 = back(P[sub][ok][k][near].mean(0), float(np.median(zk[near])))
        d3 = e3 - n3                                                       # so the line drawn back on the picture is the 2D axis
        if np.linalg.norm(d3) < 0.02:
            continue
        d3 /= np.linalg.norm(d3)
        end_w[t] = Twc[t, :3, :3] @ e3 + Twc[t, :3, 3]; dir_w[t] = Twc[t, :3, :3] @ d3; valid[t] = True
    # the check: frames where the hand is seen steadily and the arm too
    det = (lab[h] == 0) & (src[h] >= clipdata.SOURCE_IMAGE_DET); run = np.zeros(T, int)
    for s0, e0 in runs(det):
        run[s0:e0] = e0 - s0
    chk = valid & (run >= 5) & (HM.reshape(T, -1).sum(1) > 500) & np.isfinite(J[h, :, 0]).all(1)
    for t in np.where(chk)[0]:                                            # the seen wrist on the hand mask, the hand mask on the arm
        x = Tcw[t, :3, :3] @ J[h, t, 0] + Tcw[t, :3, 3]; p = K @ x; p = p[:2] / p[2]; vv, uu = np.nonzero(HM[t][::4, ::4])
        touch = (cv2.dilate(HM[t].astype(np.uint8), np.ones((15, 15), np.uint8)) > 0) & AM[t] & ~HM[t]
        chk[t] = np.hypot(uu * 4 - p[0], vv * 4 - p[1]).min() <= 40 and touch.sum() > 200
    rep = dict(hand=h, frames_valid=int(valid.sum()), ends_at_occluder=int((valid & (ends_at == 1)).sum()), ends_at_edge=int((valid & (ends_at == 2)).sum()),
               ends_in_open=int((valid & (ends_at == 0)).sum()), check_frames=int(chk.sum()))
    if chk.any():
        r = J[h, chk, 0] - end_w[chk]; al = (r * dir_w[chk]).sum(1); ac = np.linalg.norm(r - al[:, None] * dir_w[chk], axis=1)
        wc = np.einsum("tij,tj->ti", Tcw[chk, :3, :3], J[h, chk, 0]) + Tcw[chk, :3, 3]; uv = wc @ K.T; uv = uv[:, :2] / uv[:, 2:]
        ec = np.einsum("tij,tj->ti", Tcw[chk, :3, :3], end_w[chk]) + Tcw[chk, :3, 3]; ue = ec @ K.T; ue = ue[:, :2] / ue[:, 2:]
        rep.update(check_dist_mm_median=round(1000 * float(np.median(np.linalg.norm(r, axis=1))), 1), check_along_mm_median=round(1000 * float(np.median(al)), 1),
                   check_across_mm_median=round(1000 * float(np.median(ac)), 1), check_px_median=round(float(np.median(np.linalg.norm(uv - ue, axis=1))), 1),
                   check_dist_mm_p90=round(1000 * float(np.percentile(np.linalg.norm(r, axis=1), 90)), 1))
        if a.calibrate:
            off = float(np.median(al)); end_w[valid] += off * dir_w[valid]; rep["calibration_along_m"] = round(off, 4)
    np.savez_compressed(os.path.join(R, a.out), end_w=end_w, dir_w=dir_w, valid=valid, ends_at=ends_at, end_uv=end_uv, n_px=npx, hand=h, report=json.dumps(rep))
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
