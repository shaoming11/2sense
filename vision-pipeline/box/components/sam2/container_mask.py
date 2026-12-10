"""The container the hand reaches into (a bag, a box), as a SAM 2 mask through the clip. PROPOSED.

    ~/xray/envs/sam2/bin/python box/components/sam2/container_mask.py <sequence folder> [--min_area 0.03] [--min_support 8]

discover_objects.py keeps handled objects and drops a track whose mask is larger than --max_area of the image
(a surface). A bag the hand goes into is such a large touched thing. Here: Hands23's touched-object detections
(object_contact) at least --min_area of the image that are not already inside a kept object's track; the
highest-scoring one prompts SAM 2, carried both ways; kept if it explains at least --min_support detections.
Used by pipeline/hidden_grasp.py as the region a hidden grasp happens in. It is not posed or meshed: a bag
or a towel is not rigid.
Writes <sequence>/container_mask.npz: masks (T, H, W), prompt_frame, support, producer; nothing if none is found.
"""
import argparse, os
import numpy as np, torch
from sam2.sam2_video_predictor import SAM2VideoPredictor

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--min_area", type=float, default=0.03); ap.add_argument("--min_support", type=int, default=8)
ap.add_argument("--model", default="facebook/sam2.1-hiera-large"); a = ap.parse_args()
d = a.seq.rstrip("/"); z = np.load(d + "/hands23.npz"); h = {k: z[k] for k in z.files}; T = int(h["n_frames"])
kept = np.load(d + "/obj_masks_found.npz")["masks"] if os.path.exists(d + "/obj_masks_found.npz") else np.zeros((0, T, 1, 1), bool)
om = h["obj_mask"]; H, W = om.shape[1:]; area = om.reshape(len(om), -1).sum(1)
ok = np.isfinite(h["obj_score"]) & (h["contact"] == "object_contact") & (area >= a.min_area * H * W)
for i in np.where(ok)[0]:                                               # not a kept object
    t = int(h["frame"][i])
    if any((om[i] & k[t]).sum() >= 0.5 * area[i] for k in kept):
        ok[i] = False
idx = np.where(ok)[0]
if not len(idx):
    print("%s: no container candidate" % os.path.basename(d)); raise SystemExit
pred = SAM2VideoPredictor.from_pretrained(a.model)
k = idx[np.argmax(h["obj_score"][idx])]; f = int(h["frame"][k]); m = np.zeros((T, H, W), bool)
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    st = pred.init_state(video_path=d + "/video/extracted_images", offload_video_to_cpu=True, offload_state_to_cpu=True)
    pred.add_new_mask(st, f, 0, om[k])
    for rev in (False, True):
        for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=f, reverse=rev):
            if t < T:
                m[t] = (logits[0, 0] > 0).cpu().numpy()
sup = sum((om[i] & m[int(h["frame"][i])]).sum() >= 0.5 * area[i] for i in idx)
if sup < a.min_support:
    print("%s: container candidate explains %d detections (< %d); none written" % (os.path.basename(d), sup, a.min_support)); raise SystemExit
for t in range(T):                                                      # the kept objects are not the container
    for kk in kept:
        m[t] &= ~kk[t]
np.savez_compressed(d + "/container_mask.npz", masks=m, prompt_frame=f, support=sup, producer="largest touched Hands23 object not kept by discover_objects, SAM 2.1 hiera-large both ways")
print("%s: container from frame %d, support %d of %d candidates, on %d frames" % (os.path.basename(d), f, sup, len(idx), int(m.any((1, 2)).sum())))
