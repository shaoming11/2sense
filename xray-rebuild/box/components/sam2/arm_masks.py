"""The working arm (hand and forearm) as a SAM 2 track through the clip. PROPOSED. Input to free_space.py --arm.

    ~/xray/envs/sam2/bin/python box/components/sam2/arm_masks.py <run folder> [--clip clip_fs] [--n_prompts 8]

Agreed with the user 7 Dec (their idea: "track the forearm and the visible arm. u can extend the forearm to map the
hand"). When the hand goes into a bag or under a towel, the forearm usually stays in view. A whole-body keypoint
detector (RTMW, box/components/rtmw/run_arms.py) was tried first on the bag clip and failed: from a handheld phone
the elbow is out of the picture, and it drew skeletons on the bag and on a person on the monitor. So the arm is
segmented instead. Prompt frames: frames where the working hand (the one seen most) was detected in a box, its
SAM 2 hand mask is present and its projected wrist lies within --near_px of that mask, in a run of at least --min_run
such frames (a one-frame sighting at frame 289 of the bag clip was a hand on the monitor's video); --n_prompts of them, spread
through the clip. On each: positive points on the hand mask (2) and on the forearm, --offsets px behind the projected
wrist along the 2D direction from the middle knuckle to the wrist (points off the picture or on the hand left out);
negative points on the container mask (container_masks.npz or container_mask.npz) at least 100 px from the hand.
One object, carried both ways from the first prompt frame by the SAM 2 video predictor.
Writes <run>/arm_masks.npz: masks (T, H, W) bool (hand and forearm), prompt_frames, hand (index of the working hand).

--hand both (8 Dec, dataset clips): each hand's arm as its own SAM 2 object in one pass; prompt frames are those where
--shown (hand_steady.py's hand_steady.npz) says a second detector shows the hand, instead of the stage 5 labels.
Writes masks (2, T, H, W), prompt_frames as a list per hand, hand = -1. No container negatives are needed there.
"""
import argparse, json, os, sys
import cv2, numpy as np, torch
from sam2.sam2_video_predictor import SAM2VideoPredictor

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--clip", default="clip_fs"); ap.add_argument("--n_prompts", type=int, default=8)
ap.add_argument("--near_px", type=float, default=40); ap.add_argument("--min_run", type=int, default=5); ap.add_argument("--offsets", type=float, nargs="+", default=[50, 100, 150])
ap.add_argument("--model", default="facebook/sam2.1-hiera-large"); ap.add_argument("--preview", default="")
ap.add_argument("--hand", default="working", choices=["working", "both"]); ap.add_argument("--shown", default="", help="npz with shown (2, T): prompt only where the hand is shown")
ap.add_argument("--out", default="arm_masks.npz")
a = ap.parse_args(); d = a.run.rstrip("/")
c = np.load("%s/%s/clip.npz" % (d, a.clip)); src = c["hand_source"]
lf = "%s/%s/stage5_labels.npz" % (d, a.clip)
lab = np.load(lf)["label"] if os.path.exists(lf) else np.where(src >= 2, 0, 2)
if a.shown:
    lab = np.where(np.load(os.path.join(d, a.shown) if not os.path.isabs(a.shown) else a.shown)["shown"][:, :src.shape[1]], 0, 2)
J = c["hand_joints"]; K = c["cam_K"]; Tcw = np.linalg.inv(c["cam_T_world_cam"]); T = len(Tcw)
hands = [0, 1] if a.hand == "both" else [int(np.argmax(((lab == 0) & (src >= 3)).sum(1)))]
HM = np.load(d + "/hand_masks_sam2.npz")["masks"]; H, W = HM.shape[2:]
cf = d + "/container_masks.npz" if os.path.exists(d + "/container_masks.npz") else d + "/container_mask.npz"
CM = np.load(cf)["masks"] if os.path.exists(cf) else None
if CM is not None and CM.ndim == 4:
    CM = CM.any(0)


def proj(t, j):
    x = Tcw[t, :3, :3] @ J[h, t, j] + Tcw[t, :3, 3]; p = K @ x; return p[:2] / p[2]


def prompts_for(h_):
    global h
    h = h_

    det = (lab[h] == 0) & (src[h] >= 3); e = np.flatnonzero(np.diff(np.r_[0, det.astype(int), 0])); run = np.zeros(T, int)
    for s0, e0 in zip(e[::2], e[1::2]):
        run[s0:e0] = e0 - s0
    cand = []
    for t in range(T):
        if run[t] < a.min_run or lab[h, t] != 0 or src[h, t] < 3 or not np.isfinite(J[h, t]).all() or HM[h, t].sum() < 500:
            continue
        wv = proj(t, 0); vv, uu = np.nonzero(HM[h, t][::4, ::4])
        if np.hypot(uu * 4 - wv[0], vv * 4 - wv[1]).min() <= a.near_px:
            cand.append(t)
    if not cand:
        print("%s: hand %d, no prompt frame" % (os.path.basename(d), h)); return [], {}
    pick = [cand[len(cand) // 2]]                                           # spread through the clip: farthest in time from those picked
    while len(pick) < min(a.n_prompts, len(cand)):
        pick.append(max(cand, key=lambda t: min(abs(t - p) for p in pick)))
    pick.sort()
    prompts = {}
    for t in pick:
        m = HM[h, t]; wv, mv = proj(t, 0), proj(t, 9); dv = wv - mv; dv /= np.linalg.norm(dv) + 1e-9
        vv, uu = np.nonzero(m); cen = np.array([uu.mean(), vv.mean()]); i = np.argsort(np.hypot(uu - cen[0], vv - cen[1]))
        pos = [(uu[i[0]], vv[i[0]]), (uu[i[len(i) // 3]], vv[i[len(i) // 3]])]
        for o in a.offsets:
            p = wv + o * dv
            if 0 <= p[0] < W and 0 <= p[1] < H and not m[int(p[1]), int(p[0])]:
                pos.append(tuple(p))
        neg = []
        if CM is not None and t < len(CM) and CM[t].any():
            far = CM[t] & ~(cv2.dilate(m.astype(np.uint8), np.ones((201, 201), np.uint8)) > 0)
            cv_, cu_ = np.nonzero(far[::8, ::8])
            if len(cu_):
                r = np.random.default_rng(t).choice(len(cu_), min(2, len(cu_)), replace=False); neg = [(cu_[k] * 8, cv_[k] * 8) for k in r]
        prompts[t] = (np.array(pos + neg, np.float32), np.array([1] * len(pos) + [0] * len(neg), np.int32))

    return pick, prompts


per = {h_: prompts_for(h_) for h_ in hands}
hands = [h_ for h_ in hands if per[h_][0]]
if not hands:
    raise SystemExit
pred = SAM2VideoPredictor.from_pretrained(a.model); MM = np.zeros((2, T, H, W), bool)
allp = sorted(t for h_ in hands for t in per[h_][0])
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    st = pred.init_state(video_path=d + "/video/extracted_images", offload_video_to_cpu=True, offload_state_to_cpu=True)
    for h_ in hands:
        for t, (pts, lb) in per[h_][1].items():
            pred.add_new_points_or_box(st, t, h_, points=pts, labels=lb)
    for rev in (False, True):
        for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=allp[0] if not rev else allp[-1], reverse=rev):
            if t < T:
                for k, oid in enumerate(ids):
                    MM[oid, t] |= (logits[k, 0] > 0).cpu().numpy()
h = hands[0]; pick, prompts = per[h]
if a.hand == "both":
    M = MM.any(0)
    np.savez_compressed(os.path.join(d, a.out), masks=MM, prompt_frames=np.array([per[k][0] if k in per else [] for k in (0, 1)], dtype=object), hand=-1,
                        producer="SAM 2.1 hiera-large video predictor, one object per arm, prompted from the hand mask and points behind the wrist on frames where the hand is shown")
else:
    M = MM[h]
    np.savez_compressed(os.path.join(d, a.out), masks=M, prompt_frames=np.array(pick), hand=h, producer="SAM 2.1 hiera-large video predictor, arm prompted from the hand mask and points behind the wrist")
if a.preview:
    tiles = []
    for t in pick[:6]:
        im = cv2.imread(sorted(os.listdir(d + "/video/extracted_images")) and os.path.join(d, "video/extracted_images", sorted(os.listdir(d + "/video/extracted_images"))[t]))
        im[M[t]] = im[M[t]] // 2 + np.array([0, 128, 0], np.uint8)
        for (x, y), l in zip(*prompts[t]):
            cv2.circle(im, (int(x), int(y)), 8, (0, 255, 0) if l else (0, 0, 255), -1)
        tiles.append(cv2.resize(im, (640, 360)))
    while len(tiles) % 3:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(a.preview, np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]))
area = M.reshape(T, -1).sum(1)
for h_ in hands:
    ar = MM[h_].reshape(T, -1).sum(1)
    print("%s: hand %d, prompts at %s, arm on %d of %d frames, median area %d px" % (os.path.basename(d), h_, per[h_][0], int((ar > 1000).sum()), T, int(np.median(ar))))
