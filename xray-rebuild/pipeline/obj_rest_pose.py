"""Stage 6.6, after object_mask_fit.py: an object that did not move gets one pose. PROPOSED.

    python pipeline/obj_rest_pose.py --clip <clip> --poses obj_pose_fit.npz --points obj_points.npz --masks obj_masks_clean.npz \
        --out obj_pose_rest.npz [--hand_masks hand_masks_sam2.npz] [--gt <sequence folder>]

The mask fit follows the mask. When a sleeve or a hand passes over an object lying on the table, the mask shrinks
to the part still showing, and the fitted object shrinks into it and slides: a box that never moved wanders 5 cm.
Something in front of an object can only take mask away. It cannot put mask where the object is not. So the test
for "did not move" looks one way only:

  a pose explains a frame   when at most --out_share of that frame's mask lies outside the object drawn at that
                            pose (grown by --tol px). Drawn object with no mask over it is allowed: it is hidden.
  anchor                    the frame where the fitted object matches its mask best, among frames that show the
                            whole object with no hand on it and a mask near the track's largest.
  stretch                   from the anchor, forwards and backwards, while the anchor's world pose explains the
                            frames; it ends at the first --break_frames frames in a row that it does not explain.
  result                    every frame of a stretch of --min_frames or more takes the anchor's world pose. Then
                            the next best anchor among the frames left, up to --max_anchors per object.

Frames in no stretch keep the fitted pose: the object is moving there, or nothing explains it well.
Last, on every frame (--drop 1): a pose with more than --drop_share of its own mask outside the drawn object is
removed, so an object is not drawn where its mask says it is not; and a moving object with no mask keeps a pose
only inside a gap of --carry frames with masks on both sides (a pose carried out past the last mask is a guess).
Before its first pose an object has not been handled yet (--before_first 1): those frames take the first pose,
carried with another object when that object's mask holds most of its outline (a tube standing in a rack), else
fixed in the world, for as long as no mask speaks against it. These frames are marked `pinned` (N, T).
Writes the poses file's layout with T_cam_obj, T_world_obj and held replaced, plus rest_anchor (N, T): the anchor
frame a frame took its pose from, -1 where it kept its own. --gt prints centre error before and after; scoring only.
Limits: carrying one pose across a stretch is as good as the camera path over it; the anchor's own pose error is
copied to the whole stretch.
"""
import argparse, os, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def run(a):
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); K = c["cam_K"]; W, H = meta["image_size"]
    po = np.load(a.poses, allow_pickle=True); out = {f: po[f] for f in po.files}; Tw = po["T_world_obj"].astype(float).copy(); N, T = Tw.shape[:2]; T = min(T, len(Twc))
    pts = np.load(a.points, allow_pickle=True)["obj_points"]; sc = po["mesh_scale"] if "mesh_scale" in po.files else np.ones(N); M = np.load(a.masks)["masks"]
    HM = np.load(a.hand_masks)["masks"].any(0) if a.hand_masks and os.path.exists(a.hand_masks) else None
    anchor = np.full((N, T), -1); kd = np.ones((2 * a.tol + 1, 2 * a.tol + 1), np.uint8); k15 = np.ones((15, 15), np.uint8)

    def drawn(o, t, pose_w):
        """The object at world pose pose_w as frame t draws it: a filled outline, and the share of its points in the picture."""
        X = (sc[o] * pts[o][::4]) @ pose_w[:3, :3].T + pose_w[:3, 3]; X = X @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
        if (X[:, 2] < 0.05).any():
            return None, 0.0
        uv = np.round((X @ K.T)[:, :2] / X[:, 2:]).astype(int); g = (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)
        if g.sum() < 30:
            return None, float(g.mean())
        im = np.zeros((H, W), np.uint8); im[uv[g, 1], uv[g, 0]] = 1
        return cv2.morphologyEx(im, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)), float(g.mean())

    def explains(o, t, pose_w):
        m = M[o, t]; n = int(m.sum())
        if n < 200:
            return True                                              # no mask to speak against it
        im, share = drawn(o, t, pose_w)
        if im is None:
            return False                                             # there is a mask and the pose puts the object out of the picture
        return (m & (cv2.dilate(im, kd) == 0)).sum() <= a.out_share * n

    for o in range(min(N, len(M), len(pts))):
        ok = np.isfinite(Tw[o, :T]).all((1, 2)); area = M[o, :T].sum((1, 2)).astype(float)
        if ok.sum() < a.min_frames or (area >= 300).sum() < a.min_frames:
            continue
        big = np.percentile(area[area >= 300], 90); cand = {}
        for t in np.where(ok & (area >= 0.7 * big))[0]:                 # anchors: whole object, no hand on it, nearly the largest mask
            m = M[o, t]
            if m[:4].any() or m[-4:].any() or m[:, :4].any() or m[:, -4:].any() or (HM is not None and t < len(HM) and (m & (cv2.dilate(HM[t].astype(np.uint8), k15) > 0)).any()):
                continue
            im, share = drawn(o, t, Tw[o, t])
            if im is not None and share >= 0.98:
                cand[t] = (m & (im > 0)).sum() / max((m | (im > 0)).sum(), 1)
        used = np.zeros(T, bool); n_st = 0
        for _ in range(a.max_anchors):
            left = {t: v for t, v in cand.items() if not used[t]}
            if not left:
                break
            t0 = max(left, key=left.get); pose = Tw[o, t0].copy(); lo = hi = t0
            for step, end in ((1, T), (-1, -1)):
                miss = 0; t = t0 + step; last = t0
                while t != end and not used[t]:
                    if explains(o, t, pose):
                        miss = 0; last = t
                    else:
                        miss += 1
                        if miss >= a.break_frames:
                            break
                    t += step
                if step == 1:
                    hi = last
                else:
                    lo = last
            if hi - lo + 1 >= a.min_frames:
                Tw[o, lo:hi + 1] = pose; anchor[o, lo:hi + 1] = t0; used[lo:hi + 1] = True; n_st += 1
                print("object %d: one pose on frames %d to %d (%d frames), taken from frame %d where the drawn object and the mask overlap %.2f" % (o, lo, hi, hi - lo + 1, t0, cand[t0]))
            else:
                used[t0] = True
        print("object %d: %d of %d posed frames now at rest in %d stretches" % (o, int((anchor[o] >= 0).sum()), int(ok.sum()), n_st))
    for o in range(min(N, len(M), len(pts))):                        # every frame: a pose that its own mask speaks against is not kept
        bad = np.zeros(T, bool)
        for t in np.where(np.isfinite(Tw[o, :T]).all((1, 2)))[0]:
            m = M[o, t]; n = int(m.sum())
            if n >= 100:
                im, _ = drawn(o, t, Tw[o, t]); bad[t] = im is None or (m & (cv2.dilate(im, kd) == 0)).sum() > a.drop_share * n
        has = M[o, :T].sum((1, 2)) >= 200; idx = np.flatnonzero(has); guess = np.zeros(T, bool)
        if a.drop and len(idx):                                      # a moving object on a frame with no mask: kept only between two masked frames close by, not carried out past the last one
            tt = np.arange(T); prev = idx[np.clip(np.searchsorted(idx, tt, "right") - 1, 0, len(idx) - 1)]; nxt = idx[np.clip(np.searchsorted(idx, tt, "left"), 0, len(idx) - 1)]
            both = (prev <= tt) & (tt - prev <= a.carry) & (nxt >= tt) & (nxt - tt <= a.carry)
            guess = ~has & (anchor[o] < 0) & ~both & np.isfinite(Tw[o, :T]).all((1, 2)); Tw[o, :T][guess] = np.nan
            if guess.any():
                print("object %d: %d frames with no mask and no masked frame within %d frames on both sides, while not at rest; those poses are removed" % (o, guess.sum(), a.carry))
        if bad.any():
            e = np.flatnonzero(np.diff(np.r_[0, bad.astype(int), 0])); rng = ", ".join("%d-%d" % (e[i], e[i + 1] - 1) for i in range(0, len(e), 2))
            print("object %d: on %d frames more than %.0f%% of the mask lies outside the drawn object%s: %s" % (o, bad.sum(), 100 * a.drop_share, "; those poses are removed" if a.drop else "", rng[:400]))
            if a.drop:
                Tw[o, :T][bad] = np.nan; anchor[o][bad] = -1
    pinned = np.zeros((N, T), bool)                                 # before its first pose an object has not been touched: it sits where that pose has it, riding with whatever holds it
    for o in range(min(N, len(M), len(pts))) if a.before_first else []:
        ok = np.isfinite(Tw[o, :T]).all((1, 2))
        if not ok.any() or ok[0]:
            continue
        t1 = int(np.argmax(ok)); im, _ = drawn(o, t1, Tw[o, t1]); car = None; best = 0.5
        for j in range(min(N, len(M))):                              # the carrier: another object, posed on all those frames, whose mask holds most of this object's drawn outline
            if j != o and im is not None and im.sum() and np.isfinite(Tw[j, :t1 + 1]).all():
                sh = ((im > 0) & (cv2.dilate(M[j, t1].astype(np.uint8), k15) > 0)).sum() / im.sum()
                if sh >= best:
                    car, best = j, sh
        rel = np.linalg.inv(Tw[car, t1]) @ Tw[o, t1] if car is not None else None; n_ = 0
        for t in range(t1 - 1, -1, -1):
            pose = Tw[car, t] @ rel if car is not None else Tw[o, t1]
            if not explains(o, t, pose):
                break
            Tw[o, t] = pose; pinned[o, t] = True; n_ += 1
        if n_:
            print("object %d: no pose before frame %d; carried back %d frames %s" % (o, t1, n_, "with object %d, whose mask holds %.0f%% of its outline there" % (car, 100 * best) if car is not None else "at the same place in the world"))
    P = np.full(out["T_cam_obj"].shape, np.nan); P[:, :T] = np.einsum("tij,ntjk->ntik", Tcw[:T], Tw[:, :T])
    out["T_world_obj"] = Tw; out["T_cam_obj"] = P; out["pinned"] = pinned
    if "held" in out:
        h = out["held"].copy(); h[:, :T][anchor >= 0] = False; out["held"] = h
    np.savez_compressed(a.out, rest_anchor=anchor, **out)
    if a.gt:
        g = np.load(os.path.join(a.gt, "obj_gt.npz")); G = np.load(os.path.join(a.gt, "gt.npz"))["cam_T_cam_world"]
        print("truth (scoring only): each found object against the nearest true object's centre, median over frames, before -> after")
        for o in range(N):
            res = []
            for Pm in (po["T_cam_obj"], P):
                f = [t for t in range(0, T, 5) if np.isfinite(Pm[o, t]).all()]
                if not f:
                    res.append(np.nan); continue
                cen = np.array([Pm[o, t, :3, :3] @ (sc[o] * pts[o].mean(0)) + Pm[o, t, :3, 3] for t in f]); best = np.inf
                for j in range(len(g["obj_ids"])):
                    tc = np.array([(G[t] @ g["obj_T_world"][j, t] @ np.append(g["obj_points"][j].mean(0), 1))[:3] for t in f]); e = np.linalg.norm(cen - tc, axis=1)
                    if np.isfinite(e).any():
                        best = min(best, float(np.nanmedian(e)))
                res.append(1000 * best)
            print("  object %d: %.0f -> %.0f mm" % (o, res[0], res[1]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k_ in ("clip", "poses", "points", "masks", "out"):
        ap.add_argument("--" + k_, required=True)
    ap.add_argument("--hand_masks", default=""); ap.add_argument("--gt", default="")
    ap.add_argument("--out_share", type=float, default=0.15, help="share of a frame's mask that may lie outside the drawn object before the pose no longer explains the frame")
    ap.add_argument("--tol", type=int, default=10, help="px the drawn object is grown by before the test")
    ap.add_argument("--drop", type=int, default=1, help="1: after the stretches, remove the pose on any frame where more than --drop_share of the mask lies outside the object drawn there")
    ap.add_argument("--before_first", type=int, default=1, help="1: frames before an object's first pose take that pose, moving with the object that hides it if one does")
    ap.add_argument("--drop_share", type=float, default=0.5); ap.add_argument("--carry", type=int, default=15, help="frames a moving object's pose may be carried across a gap in its masks, with masks on both sides")
    ap.add_argument("--break_frames", type=int, default=6); ap.add_argument("--min_frames", type=int, default=20); ap.add_argument("--max_anchors", type=int, default=8)
    run(ap.parse_args())
