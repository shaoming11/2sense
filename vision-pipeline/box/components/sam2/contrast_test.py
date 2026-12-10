"""Does a contrast-boosted copy of the frames help SAM 2 follow a glass object? A test against truth; builds nothing. sam2 env.

    python contrast_test.py <sequence folder> <chain run folder> --track 4 --truth 1 --variants orig=video/extracted_images enh3=video_enh3 ...

The track's own mask on the seed frame or frames (--seed_frame; default its seed frame in obj_masks_clean.npz) is given to SAM 2 on each copy of the frames
and carried both ways. Each result is scored against the truth object's drawn outline (truth points projected with
the truth camera, hull filled, hand pixels left out): share of frames with any mask, and on those the overlap.
The truth outline ignores what stands in front of the object, so overlap is only for comparing copies with each other.
"""
import argparse, os
import cv2, numpy as np, torch

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("run"); ap.add_argument("--track", type=int, default=4); ap.add_argument("--truth", type=int, default=1)
ap.add_argument("--variants", nargs="+", required=True); ap.add_argument("--model", default="facebook/sam2.1-hiera-large"); ap.add_argument("--spans", nargs="+", default=["0-150", "151-779", "780-1030"])
ap.add_argument("--seed_frame", type=int, nargs="+", default=[-1], help="frames whose current mask is given to SAM 2; -1 = the track's seed frame"); ap.add_argument("--save", default=""); a = ap.parse_args(); d = a.seq.rstrip("/"); R = a.run.rstrip("/")
z = np.load(R + "/obj_masks_clean.npz", allow_pickle=True); M = z["masks"][a.track]; T, H, W = M.shape; seeds = [x if x >= 0 else int(z["seed_frame"][a.track]) for x in a.seed_frame]; f0 = min(seeds)
HM = np.load(R + "/hand_masks_sam2.npz")["masks"].any(0); g = np.load(d + "/obj_gt.npz", allow_pickle=True); gt = np.load(d + "/gt.npz"); C = gt["cam_T_cam_world"]; K = gt["cam_K"]
ref = np.zeros((T, H, W), bool)
for t in range(T):
    X = g["obj_points"][a.truth] @ g["obj_T_world"][a.truth][t, :3, :3].T + g["obj_T_world"][a.truth][t, :3, 3]; X = X @ C[t, :3, :3].T + C[t, :3, 3]
    if np.isfinite(X).all() and (X[:, 2] > 0.05).all():
        uv = X @ K[t].T; uv = uv[:, :2] / uv[:, 2:]; im = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(im, cv2.convexHull(np.round(uv).astype(np.int32)), 1); ref[t] = (im > 0) & ~HM[t]
print("track %d seeded on frames %s (first: %d px); truth object %s in view (50 px or more, hands left out) on %d frames" % (a.track, seeds, M[f0].sum(), g["obj_ids"][a.truth], (ref.sum((1, 2)) >= 50).sum()))
from sam2.sam2_video_predictor import SAM2VideoPredictor  # noqa: E402
pred = SAM2VideoPredictor.from_pretrained(a.model); out = {"current": M}
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    for v in a.variants:
        name, folder = v.split("="); st = pred.init_state(video_path=os.path.join(d, folder), offload_video_to_cpu=True, offload_state_to_cpu=True)
        for x in seeds:
            pred.add_new_mask(st, x, 0, M[x])
        m = np.zeros((T, H, W), bool)
        for rev in (False, True):
            for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=f0, reverse=rev):
                if t < T:
                    m[t] = (logits[0, 0] > 0).cpu().numpy()
        out[name] = m
print("%-10s %-10s | frames truth in view | with a mask 50 px+ | truth px covered (all frames in view) | overlap IoU, median on frames with a mask | mask px outside truth grown 15 px" % ("frames", "copy"))
for sp in a.spans:
    lo, hi = (int(x) for x in sp.split("-")); vis = np.array([t for t in range(lo, min(hi, T - 1) + 1) if ref[t].sum() >= 50])
    for name, m in out.items():
        has = [t for t in vis if m[t].sum() >= 50]; cov = sum((m[t] & ref[t]).sum() for t in vis) / max(sum(ref[t].sum() for t in vis), 1)
        iou = np.median([(m[t] & ref[t]).sum() / (m[t] | ref[t]).sum() for t in has]) if has else 0; k = np.ones((31, 31), np.uint8)
        outside = sum((m[t] & ~HM[t] & ~(cv2.dilate(ref[t].astype(np.uint8), k) > 0)).sum() for t in vis) / max(sum((m[t] & ~HM[t]).sum() for t in vis), 1)
        print("%-10s %-10s | %4d | %4d (%3.0f%%) | %3.0f%% | %.2f | %3.0f%%" % (sp, name, len(vis), len(has), 100 * len(has) / max(len(vis), 1), 100 * cov, iou, 100 * outside))
if a.save:
    np.savez_compressed(a.save, ref=ref, **{k_: v for k_, v in out.items()})
