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
"""
import argparse, json, os, sys
import cv2, numpy as np, torch
from sam2.sam2_video_predictor import SAM2VideoPredictor

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--clip", default="clip_fs"); ap.add_argument("--n_prompts", type=int, default=8)
ap.add_argument("--near_px", type=float, default=40); ap.add_argument("--min_run", type=int, default=5); ap.add_argument("--offsets", type=float, nargs="+", default=[50, 100, 150])
ap.add_argument("--model", default="facebook/sam2.1-hiera-large"); ap.add_argument("--preview", default="")
a = ap.parse_args(); d = a.run.rstrip("/")
c = np.load("%s/%s/clip.npz" % (d, a.clip)); lab = np.load("%s/%s/stage5_labels.npz" % (d, a.clip))["label"]
J = c["hand_joints"]; K = c["cam_K"]; Tcw = np.linalg.inv(c["cam_T_world_cam"]); src = c["hand_source"]; T = len(Tcw)
h = int(np.argmax(((lab == 0) & (src >= 3)).sum(1)))
HM = np.load(d + "/hand_masks_sam2.npz")["masks"]; H, W = HM.shape[2:]
cf = d + "/container_masks.npz" if os.path.exists(d + "/container_masks.npz") else d + "/container_mask.npz"
CM = np.load(cf)["masks"] if os.path.exists(cf) else None
if CM is not None and CM.ndim == 4:
    CM = CM.any(0)


def proj(t, j):
    x = Tcw[t, :3, :3] @ J[h, t, j] + Tcw[t, :3, 3]; p = K @ x; return p[:2] / p[2]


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
    print("%s: no prompt frame" % os.path.basename(d)); raise SystemExit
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
pred = SAM2VideoPredictor.from_pretrained(a.model); M = np.zeros((T, H, W), bool)
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    st = pred.init_state(video_path=d + "/video/extracted_images", offload_video_to_cpu=True, offload_state_to_cpu=True)
    for t, (pts, lb) in prompts.items():
        pred.add_new_points_or_box(st, t, 0, points=pts, labels=lb)
    for rev in (False, True):
        for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=pick[0] if not rev else pick[-1], reverse=rev):
            if t < T:
                M[t] |= (logits[0, 0] > 0).cpu().numpy()
np.savez_compressed(d + "/arm_masks.npz", masks=M, prompt_frames=np.array(pick), hand=h, producer="SAM 2.1 hiera-large video predictor, arm prompted from the hand mask and points behind the wrist")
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
print("%s: hand %d, prompts at %s, arm on %d of %d frames, median area %d px" % (os.path.basename(d), h, pick, int((area > 1000).sum()), T, int(np.median(area))))
