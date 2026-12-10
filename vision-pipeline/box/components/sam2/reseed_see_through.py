"""Stage 6.5, after clean_tracks.py: follow a see-through object again, from its first sighting. PROPOSED. sam2 env.

    python reseed_see_through.py <sequence folder> <chain run folder> --poses <any poses file of the run> [--frames video/extracted_images] [--masks obj_masks_clean.npz] [--out obj_masks_glass.npz]

A clear glass object (a test tube) is found when a hand holds it, and SAM 2 seeded on a held frame does not carry
it into the rack it starts and ends in: the track has no mask there, so the object is not drawn. The seed is
therefore the track's own mask on the first frame it has one (the object where it rests, the look that is hardest
to follow), not its most ordinary frame. Tested on one clip against truth (contrast_test.py; scene 3 tube, share of
frames with a mask at the clip's start in the rack / carried / the clip's end in the rack):
                                             original frames      contrast-boosted (enhance_contrast.py, clip 3)
    seed on a held frame                      7% / 99% / 59% *       3% / 93% / 14%
    seed on its first sighting               40% / 100% / 99%      100% / 97% / 88%
    both seeds                               37% / 100% / 68%       99% / 100% / 14%
    (* at the end 94% of those mask pixels are away from the tube; the cleaned track as it was: 7% / 81% / 14%)
--frames is the original frames by default. The boosted copy holds the tube on more frames at the start, but the
whole chain run on each (6 Dec) is better on the original: the same rack slot found at both ends, a pose on 1,029
against 933 of 1,031 frames, centre error 93 against 135 mm. The seed rule was chosen on this clip with truth in view.
Which tracks: --tracks, or those the depth map sees through: on frames with a hand at the object, the depth inside
its mask is the same as in a ring round it (ratio --min_ratio or more at the median; a solid held object reads
clearly nearer than what is behind it). Only an object that is carried about is tested (--poses: its centre travels
--min_path m or more in the world): a rack standing on the table reads the same as the table round it and is not
see-through (first run: the rack 0.94 and the box 0.96 were flagged beside the tube 0.95; the clamp reads 0.70).
The new masks replace the track's; pixels they share with another track go to this one. Writes
obj_masks_clean.npz's layout plus reseeded (N,) and see_through (N,).
"""
import argparse, os
import cv2, numpy as np, torch

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("run"); ap.add_argument("--frames", default="video/extracted_images"); ap.add_argument("--masks", default="obj_masks_clean.npz")
ap.add_argument("--hand_masks", default="hand_masks_sam2.npz"); ap.add_argument("--depth", default="depth_metric3d_rs.npz"); ap.add_argument("--out", default="obj_masks_glass.npz")
ap.add_argument("--tracks", default="", help="track indices, comma separated; default: the tracks the depth map sees through"); ap.add_argument("--min_ratio", type=float, default=0.9)
ap.add_argument("--poses", default="", help="a poses file of the run, to tell which objects are carried about"); ap.add_argument("--min_path", type=float, default=0.3)
ap.add_argument("--seed_px", type=int, default=150); ap.add_argument("--model", default="facebook/sam2.1-hiera-large"); a = ap.parse_args(); d = a.seq.rstrip("/"); R = a.run.rstrip("/")
z = np.load(os.path.join(R, a.masks), allow_pickle=True); out = {f: z[f] for f in z.files}; M = z["masks"].copy(); N, T, H, W = M.shape
HM = np.load(os.path.join(R, a.hand_masks))["masks"].any(0); D = np.load(os.path.join(R, a.depth))["depth"]; el = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))  # noqa: E731


def see_through(o):
    """Median of (depth inside the mask) / (depth in a ring round it) over frames with a hand at the object, and how many frames."""
    r = []
    for t in range(0, min(T, len(D)), 3):
        m = M[o, t].astype(np.uint8)
        if m.sum() < 800 or not D[t].any() or not (cv2.dilate(HM[t].astype(np.uint8), el(31)) > 0)[M[o, t]].any():
            continue
        oth = HM[t].copy()
        for i in range(N):
            if i != o:
                oth |= M[i, t]
        dm = cv2.resize(D[t].astype(np.float32), (W, H), interpolation=cv2.INTER_NEAREST); ring = (cv2.dilate(m, el(41)) > 0) & ~(cv2.dilate(m, el(11)) > 0) & ~(cv2.dilate(oth.astype(np.uint8), el(9)) > 0)
        x, y = dm[(cv2.erode(m, el(5)) > 0) & (dm > 0.05)], dm[ring & (dm > 0.05)]
        if len(x) > 50 and len(y) > 200:
            r.append(np.median(x) / np.median(y))
    return (float(np.median(r)), len(r)) if len(r) >= 10 else (np.nan, len(r))


st_flag = np.zeros(N, bool); ratio = np.full(N, np.nan); path = np.full(N, np.inf)
if a.poses:
    Tw = np.load(os.path.join(R, a.poses), allow_pickle=True)["T_world_obj"]
    for o in range(min(N, len(Tw))):
        c = Tw[o][np.isfinite(Tw[o]).all((1, 2))][:, :3, 3]; path[o] = np.linalg.norm(np.diff(c, axis=0), axis=1).sum() if len(c) > 1 else 0.0
for o in range(N):
    if M[o].any() and path[o] < a.min_path:
        print("track %d: its centre travels %.2f m in the world; not carried about, not tested" % (o, path[o]))
    elif M[o].any():
        ratio[o], n = see_through(o); st_flag[o] = ratio[o] >= a.min_ratio
        print("track %d: depth inside its mask / in a ring round it, hand at it, %d frames: %s%s" % (o, n, "%.2f" % ratio[o] if np.isfinite(ratio[o]) else "too few frames", "  SEE-THROUGH" if st_flag[o] else ""))
todo = [int(x) for x in a.tracks.split(",")] if a.tracks else list(np.where(st_flag)[0]); done = np.zeros(N, bool)
if todo:
    from sam2.sam2_video_predictor import SAM2VideoPredictor
    pred = SAM2VideoPredictor.from_pretrained(a.model)
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        st = pred.init_state(video_path=os.path.join(d, a.frames), offload_video_to_cpu=True, offload_state_to_cpu=True)
        for o in todo:
            ar = M[o].sum((1, 2)); fs = np.where(ar >= a.seed_px)[0]
            if not len(fs):
                continue
            f0 = int(fs[0]); pred.reset_state(st); pred.add_new_mask(st, f0, 0, M[o, f0]); m = np.zeros((T, H, W), bool)
            for rev in (False, True):
                for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=f0, reverse=rev):
                    if t < T:
                        m[t] = (logits[0, 0] > 0).cpu().numpy()
            both = (ar >= 50) & (m.sum((1, 2)) >= 50); iou = np.median([(m[t] & M[o, t]).sum() / (m[t] | M[o, t]).sum() for t in np.where(both)[0]]) if both.any() else 0
            print("track %d: followed again from frame %d on %s: frames with a mask %d to %d; overlap with the old track where both have one, median %.2f" % (o, f0, a.frames, (ar >= 50).sum(), (m.sum((1, 2)) >= 50).sum(), iou))
            M[o] = m; done[o] = True
            for i in range(N):
                if i != o:
                    M[i] &= ~m
out["masks"] = M; np.savez_compressed(os.path.join(R, a.out), reseeded=done, see_through=st_flag, depth_ratio=ratio, **out); print("wrote", os.path.join(R, a.out))
