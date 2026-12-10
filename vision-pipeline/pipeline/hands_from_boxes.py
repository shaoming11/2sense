"""Stage 2.1, second detector: place hands the hand estimator dropped, from Hands23's hand boxes. PROPOSED.

    python pipeline/hands_from_boxes.py --clip <stage 6 clip> --boxes hands23.npz --out <clip out> [--gt <sequence folder>]

HaWoR reports no hand on some frames where the hand is plainly in the image. Hands23 (run for stage 4.1 on
every --stride-th frame) boxes most of them. A box says where the hand is in the image and how big it draws;
with the hand's size known, that fixes its distance. Before anything else, an observed hand whose wrist is farther from the camera than --reach_m is dropped: an arm
cannot reach there from a head camera, so it is not the wearer's hand (HaWoR reporting a hand that is not in the
image). With --nokp_distance 1 (PROPOSED, off by default), an observed hand on a frame where the 2D keypoint detector
found nothing is then moved along its viewing ray to the distance of the nearest frames in time that do have keypoints:
on sweep 3 those frames were the worst observed ones. Only hand_joints moves. Then, per frame that has boxes:

  1. A hand the clip already has on this frame takes the box its projected joints overlap most (IoU >= 0.2).
     Those pairs also give, per clip, the usual ratio of the box's size to the joints' own bounding box, and
     the usual offset between their centres (in box sizes). No ground truth.
  2. A box left over goes to a hand the clip lacks on this frame: the one whose position between its seen
     frames (straight line in the camera frame) draws nearest the box, within --gate_px. Hands23's own left or
     right label is not used: it was wrong on a third of these frames on two pilot clips.
  3. The placed hand is that in-between hand, moved sideways so it draws where the box is. Its distance stays
     the in-between one: a box on a half-hidden hand is too small to measure distance (tried 5 Dec: 1.2 to 2.7
     times too far).
  4. Between two placed frames at most `stride` apart, the frames in between are interpolated.

Placed frames get hand_source = SOURCE_IMAGE_INTERP (seen in this frame's pixels, coarser than a detection) and
are listed in <out>/hands_from_boxes.npz (placed (2, T) bool). Their MANO parameter fields stay missing: only
hand_joints is written. Limits: finger pose is copied from another frame; a box on somebody else's hand, or a
second box on a hand the clip already has, becomes a false hand; nothing is placed with fewer than 20
calibration pairs.
--gt prints the placed frames' joint error (camera frame) for the table only.
"""
import argparse, copy, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def bbox(uv):
    return np.array([uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max()])


def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0) / max((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - max(w, 0) * max(h, 0), 1e-9)


def size(b): return float(np.sqrt(max(b[2] - b[0], 1e-6) * max(b[3] - b[1], 1e-6)))
def centre(b): return np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2])


def run(a):
    meta, c = clipdata.load(a.clip); K = c["cam_K"]; Kinv = np.linalg.inv(K); Tcw = np.linalg.inv(c["cam_T_world_cam"]); T = len(Tcw)
    Jc = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], np.nan_to_num(c["hand_joints"])) + Tcw[None, :, None, :3, 3]
    seen = (c["hand_source"] >= clipdata.OBSERVED_FROM) & np.isfinite(c["hand_joints"]).all((2, 3))
    far = seen & (np.linalg.norm(Jc[:, :, 0], axis=2) > a.reach_m)   # 0. farther than an arm reaches from a head camera: not the wearer's hand
    seen &= ~far
    moved = np.zeros((2, T), bool)
    if a.nokp_distance and "hand_kp2d" in c:                         # 0b. observed, but no 2D keypoints on this frame: distance from the frames that have them
        kp = c["hand_kp2d"]; haskp = np.isfinite(kp).all((2, 3)) & (np.abs(kp).sum((2, 3)) > 0)
        for h in (0, 1):
            k = np.where(seen[h] & haskp[h])[0]
            if not len(k):
                continue
            cen = Jc[h].mean(1); r = np.linalg.norm(cen, axis=1)
            for t in np.where(seen[h] & ~haskp[h])[0]:
                i = np.searchsorted(k, t); lo = k[max(i - 1, 0)]; hi = k[min(i, len(k) - 1)]
                rn = r[lo] if (hi == lo or t < lo or t > hi) else r[lo] + (r[hi] - r[lo]) * (t - lo) / (hi - lo)
                Jc[h, t] += cen[t] * (rn / r[t] - 1); moved[h, t] = True   # along its own ray; the hand's size and pose stay
    proj = lambda J: (J @ K.T)[:, :2] / np.maximum((J @ K.T)[:, 2:], 1e-6)   # noqa: E731
    d = np.load(a.boxes, allow_pickle=True); stride = int(d["stride"]); frames = {}
    for f, s, b, sc in zip(d["frame"], d["side"], d["hand_box"], d["hand_score"]):
        if f < T and sc >= a.min_score:
            frames.setdefault(int(f), []).append((int(s), np.asarray(b, float)))
    # 1. pairs of an observed hand and its box: calibration, and which boxes are taken
    ratio, off, left_over = [], [], {}
    for f, bs in frames.items():
        taken = set()
        for h in (0, 1):
            if seen[h, f]:
                jb = bbox(proj(Jc[h, f])); k = max(range(len(bs)), key=lambda i: iou(jb, bs[i][1]) if i not in taken else -1)
                if k not in taken and iou(jb, bs[k][1]) >= 0.2:
                    taken.add(k); ratio.append(size(bs[k][1]) / size(jb)); off.append((centre(bs[k][1]) - centre(jb)) / size(bs[k][1]))
        left_over[f] = [bs[i] for i in range(len(bs)) if i not in taken]
    placed = np.zeros((2, T), bool); out = {k: v.copy() for k, v in c.items()}; Jn = Jc.copy()
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k in out:
            out[k][far] = np.nan
    out["hand_source"][far] = clipdata.SOURCE_MISSING
    if moved.any():
        Twc0 = c["cam_T_world_cam"]; out["hand_joints"][moved] = (np.einsum("tij,htnj->htni", Twc0[:, :3, :3], Jc) + Twc0[None, :, None, :3, 3])[moved]
    if "hand_observed" in out:
        out["hand_observed"] = out["hand_source"] >= clipdata.OBSERVED_FROM
    if len(ratio) < 20:
        print("hands from boxes: only %d calibration pairs; nothing placed" % len(ratio))
    else:
        r = float(np.median(ratio)); o = np.median(np.array(off), 0)
        # 2 and 3. left-over boxes to lacking hands
        pred = np.full((2, T, 21, 3), np.nan)                      # where each lacking hand would be with no box: between its seen frames
        for h in (0, 1):
            ok = np.where(seen[h])[0]
            if len(ok):
                nx = np.searchsorted(ok, np.arange(T)); lo = ok[np.clip(nx - 1, 0, len(ok) - 1)]; hi = ok[np.clip(nx, 0, len(ok) - 1)]
                w = np.where((hi > lo) & (nx > 0) & (nx < len(ok)), (np.arange(T) - lo) / np.maximum(hi - lo, 1), (nx == 0).astype(float))[:, None, None]
                pred[h] = (1 - w) * Jc[h, lo] + w * Jc[h, hi]
        for f, bs in sorted(left_over.items()):
            lack = [h for h in (0, 1) if not seen[h, f] and np.isfinite(pred[h, f]).all()]
            if not lack or not bs:
                continue
            cost = np.array([[np.linalg.norm(centre(b) - o * size(b) - proj(pred[h, f].mean(0)[None])[0]) for _, b in bs] for h in lack])
            cost = np.where(cost < a.gate_px, cost, np.inf); got = {}
            if len(lack) == 2 and len(bs) >= 2:                   # both hands lacking: the pairing with the smaller total distance
                best = min(((i, k) for i in range(len(bs)) for k in range(len(bs)) if i != k), key=lambda ik: cost[0, ik[0]] + cost[1, ik[1]])
                got = {lack[0]: best[0], lack[1]: best[1]}
            else:
                for n_, h in enumerate(lack):
                    got[h] = int(cost[n_].argmin())
                if len(got) == 2 and got[lack[0]] == got[lack[1]]:  # one box, two lacking hands: the nearer hand takes it
                    del got[lack[int(cost[0, got[lack[0]]] <= cost[1, got[lack[1]]])]]
            for h, k in got.items():
                if not np.isfinite(cost[lack.index(h), k]):
                    continue
                b = bs[k][1]; J0 = pred[h, f]; c0 = J0.mean(0)
                # distance from the neighbours in time (a box on a half-hidden hand is too small to measure distance); direction from the box
                uvc = centre(b) - o * size(b); ray = Kinv @ np.array([uvc[0], uvc[1], 1.0])
                Jn[h, f] = J0 - c0 + c0[2] * ray; placed[h, f] = True
        # 4. in between
        for h in (0, 1):
            k = np.where(placed[h])[0]
            for t0, t1 in zip(k[:-1], k[1:]):
                if 1 < t1 - t0 <= stride:
                    for t in range(t0 + 1, t1):
                        if not seen[h, t]:
                            w = (t - t0) / (t1 - t0); Jn[h, t] = (1 - w) * Jn[h, t0] + w * Jn[h, t1]; placed[h, t] = True
        Twc = c["cam_T_world_cam"]; Jw = np.einsum("tij,htnj->htni", Twc[:, :3, :3], Jn) + Twc[None, :, None, :3, 3]
        out["hand_joints"] = np.where(placed[..., None, None], Jw, out["hand_joints"])
        src = out["hand_source"].copy(); src[placed] = clipdata.SOURCE_IMAGE_INTERP; out["hand_source"] = src
    bridged = np.zeros((2, T), bool)
    if a.bridge > 0:                                              # 5. a short gap between two frames that have the hand: straight line in the world, not the prior
        for h in (0, 1):
            k = np.where(np.isfinite(out["hand_joints"][h]).all((1, 2)) & (out["hand_source"][h] >= clipdata.OBSERVED_FROM))[0]
            for t0, t1 in zip(k[:-1], k[1:]):
                if 1 < t1 - t0 <= a.bridge + 1:
                    for t in range(t0 + 1, t1):
                        w = (t - t0) / (t1 - t0); out["hand_joints"][h, t] = (1 - w) * out["hand_joints"][h, t0] + w * out["hand_joints"][h, t1]; bridged[h, t] = True
        out["hand_source"][bridged] = clipdata.SOURCE_IMAGE_INTERP
    if "hand_observed" in out:
        out["hand_observed"] = out["hand_source"] >= clipdata.OBSERVED_FROM
    if len(ratio) >= 20:
        print("hands from boxes: placed %d hand-frames (%.1f%%) from %d calibration pairs; box / joints size %.2f" % (placed.sum(), 100 * placed.mean(), len(ratio), r))
    meta = copy.deepcopy(meta); meta["hands_from_boxes"] = {"boxes": os.path.basename(a.boxes), "placed_hand_frames": int(placed.sum()), "dropped_out_of_reach": int(far.sum()), "moved_no_keypoints": int(moved.sum()), "reach_m": a.reach_m, "calibration_pairs": len(ratio),
                                                           "note": "placed frames have hand_joints only; their MANO parameter fields are as the input clip left them"}
    clipdata.save(a.out, meta, out); np.savez_compressed(os.path.join(a.out, "hands_from_boxes.npz"), placed=placed, dropped=far, moved=moved, bridged=bridged)
    print("hands from boxes: %d hand-frames bridged across gaps of %d frames or fewer" % (bridged.sum(), a.bridge))
    print("hands from boxes: %d observed hand-frames without 2D keypoints moved to their neighbours' distance" % moved.sum())
    print("hands from boxes: dropped %d observed hand-frames farther than %.2f m from the camera" % (far.sum(), a.reach_m))
    if a.gt and placed.any():
        gt = np.load(a.gt + "/gt.npz"); G = gt["cam_T_cam_world"]; n = min(T, len(G)); Jt = np.einsum("tij,htnj->htni", G[:n, :3, :3], np.nan_to_num(gt["hand_joints_world"][:, :n])) + G[None, :n, None, :3, 3]
        ok = placed[:, :n] & np.isfinite(gt["hand_joints_world"][:, :n]).all((2, 3)); e = 1000 * np.linalg.norm(Jn[:, :n] - Jt, axis=3).mean(2)
        uv = Jt @ K.T; uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-9, 1e-9, uv[..., 2:])
        iv = ((uv[..., 0] >= 0) & (uv[..., 0] < 2 * K[0, 2]) & (uv[..., 1] >= 0) & (uv[..., 1] < 2 * K[1, 2]) & (Jt[..., 2] > 0)).any(2)
        zr = Jn[:, :n, :, 2].mean(2) / np.maximum(Jt[..., 2].mean(2), 1e-6); uvn = Jn[:, :n] @ K.T; uvn = uvn[..., :2] / np.maximum(uvn[..., 2:], 1e-6)
        px = np.linalg.norm(uvn.mean(2) - uv.mean(2), axis=2); pxo = np.linalg.norm(uvn.mean(2) - uv[::-1].mean(2), axis=2)
        print("  placed: image distance to the true hand median %.0f px (to the other true hand %.0f px); nearer the other hand on %.0f%%; depth placed / true median %.2f" % (
            np.median(px[ok]), np.nanmedian(pxo[ok]), 100 * (pxo[ok] < px[ok]).mean(), np.median(zr[ok])))
        print("  placed frames with a true hand: %d, mean joint error %.0f mm, median %.0f; true hand out of the image on %d; no true hand on %d" % (
            ok.sum(), e[ok].mean(), np.median(e[ok]), (ok & ~iv).sum(), (placed[:, :n] & ~ok).sum()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "boxes", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--min_score", type=float, default=0.7); ap.add_argument("--gate_px", type=float, default=300.0, help="a box farther than this from where the hand would be is not that hand"); ap.add_argument("--gt", default="")
    ap.add_argument("--reach_m", type=float, default=0.9, help="an observed wrist farther than this from the camera is dropped (true wrists on the pilot clips: at most 0.73 m)")
    ap.add_argument("--bridge", type=int, default=0, help="N > 0: a gap of N frames or fewer between two frames that have the hand is filled by a straight line in the world (hand_joints only), so the hand does not jump to the prior's guess and back. PROPOSED, off until tested")
    ap.add_argument("--nokp_distance", type=int, default=0, help="1 = an observed hand with no 2D keypoints on a frame is moved along its ray to the distance of the nearest frames in time that have keypoints (hand_joints only). PROPOSED, off until the clean test")
    run(ap.parse_args())
