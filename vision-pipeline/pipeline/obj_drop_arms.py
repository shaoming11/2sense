"""Stage 4.1, after the fact: drop found "objects" that are the wearer's arm or were never handled. PROPOSED.

    python pipeline/obj_drop_arms.py --masks obj_masks_meshed.npz --hand_masks hand_masks_sam2.npz --poses <poses in> --out <poses out>

The object finder returns some tracks that are not objects: a sleeve or forearm (the hand masks cover the hand only),
or a piece of the table. Drawn with a mesh they land on the hand. Two rules, from the masks alone, on every 5th frame
the track has a mask of 300 pixels or more:
  arm        on --arm_share (0.4) or more of those frames the mask touches a hand mask (dilated 7 px) AND the image
             border: it comes into the picture attached to a hand.
  untouched  on fewer than --touch_share (0.05) of those frames the mask touches a hand mask at all: nobody handles it.
  duplicate  its masks overlap an earlier kept track's by 0.8 or more (median): the finder tracked one thing twice.
Also, a kept object has no pose on frames with no mask of 200 px or more within --need_mask (15) frames: a pose
carried there from other frames is drawn where nothing shows the object.
A dropped object's poses are set to NaN in --out (same layout as --poses) and listed in `dropped` (N,) with `why`.
Limits: thresholds were read off the 16 sweep 3 clips (5 Dec), where they drop 5 of 14 false tracks and no true one;
a true object held at the picture's edge for most of a clip would be dropped as an arm.
"""
import argparse
import cv2, numpy as np

ap = argparse.ArgumentParser()
for k_ in ("masks", "hand_masks", "poses", "out"):
    ap.add_argument("--" + k_, required=True)
ap.add_argument("--need_mask", type=int, default=15); ap.add_argument("--arm_share", type=float, default=0.4); ap.add_argument("--touch_share", type=float, default=0.05); a = ap.parse_args()
M = np.load(a.masks)["masks"]; H = np.load(a.hand_masks)["masks"].any(0); k = np.ones((15, 15), np.uint8)
po = np.load(a.poses, allow_pickle=True); out = {f: po[f] for f in po.files}; P = out["T_cam_obj"].astype(float).copy()
N = len(M); dropped = np.zeros(N, bool); why = np.array([""] * N, dtype="U16")
for o in range(N):
    fr = [t for t in range(0, min(M.shape[1], len(H)), 5) if M[o, t].sum() >= 300]
    if not fr:
        continue
    th = np.array([(M[o, t] & (cv2.dilate(H[t].astype(np.uint8), k) > 0)).any() for t in fr])
    tb = np.array([M[o, t][-3:].any() or M[o, t][:3].any() or M[o, t][:, :3].any() or M[o, t][:, -3:].any() for t in fr])
    if (th & tb).mean() >= a.arm_share:
        dropped[o], why[o] = True, "arm"
    elif th.mean() < a.touch_share:
        dropped[o], why[o] = True, "untouched"
    print("object %d: touches a hand on %.2f of frames, the border on %.2f, both on %.2f%s" % (o, th.mean(), tb.mean(), (th & tb).mean(), "  DROPPED (%s)" % why[o] if dropped[o] else ""))
for o in range(N):                                               # a second track of the same thing: masks overlap by 0.8 or more with an earlier, kept track
    if dropped[o]:
        continue
    for e in range(o):
        if dropped[e]:
            continue
        fr = [t for t in range(0, M.shape[1], 5) if M[o, t].sum() >= 300 and M[e, t].sum() >= 300]
        if len(fr) >= 5 and np.median([(M[o, t] & M[e, t]).sum() / (M[o, t] | M[e, t]).sum() for t in fr]) >= 0.8 and len(fr) >= 0.5 * sum(M[o, t].sum() >= 300 for t in range(0, M.shape[1], 5)):
            dropped[o], why[o] = True, "duplicate"; print("object %d: the same masks as object %d  DROPPED (duplicate)" % (o, e)); break
P[:min(N, len(P))][dropped[:len(P)]] = np.nan
hidden = 0
if a.need_mask > 0:                                              # no pose where the track has no mask within --need_mask frames: nothing in the picture says the object is there
    T_ = min(P.shape[1], M.shape[1])
    for o in range(min(N, len(P))):
        has = M[o, :T_].reshape(T_, -1).sum(1) >= 200; near = np.convolve(has, np.ones(2 * a.need_mask + 1), "same") > 0
        near |= out["pinned"][o, :T_] if "pinned" in out else False     # obj_rest_pose.py: frames before the first touch keep their pose without a mask
        hidden += int((~near & np.isfinite(P[o, :T_]).all((1, 2))).sum()); P[o, :T_][~near] = np.nan
    print("poses removed on %d object-frames with no mask within %d frames" % (hidden, a.need_mask))
out["T_cam_obj"] = P
if "T_world_obj" in out:
    Tw = out["T_world_obj"].astype(float).copy(); Tw[~np.isfinite(P).all((2, 3))] = np.nan; out["T_world_obj"] = Tw
np.savez_compressed(a.out, dropped=dropped, why=why, **out)
