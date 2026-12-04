"""Object masks for any clip from SAM 2's video predictor, prompted with one box per object. PROPOSED.

    python object_masks_boxes.py --frames <folder of numbered .jpg frames> --objects objects.json --out obj_masks_sam2.npz

objects.json is the "objects" list of a run_clip.py inputs.json: each entry has "box" [x0, y0, x1, y1]
in pixels and "frame" (default 0), the frame the box was drawn on. This is the no-ground-truth twin of
object_masks.py, which prompts with the dataset's true mask; spec row 4.1 (finding the handled objects
automatically) is not built, so the boxes are given by the person running the clip.

The mask returned by the prompt call itself is not used (SAM 2 issue #780: with state offload it can be
stale); only the propagated masks are kept, as in object_masks.py.

Output: masks (N, T, H, W) bool in objects.json order, prompted (N,) bool, producer.
"""
import argparse
import json
import os

import numpy as np
import torch
from sam2.sam2_video_predictor import SAM2VideoPredictor

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True)
ap.add_argument("--objects", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--model", default="facebook/sam2.1-hiera-large")
a = ap.parse_args()

objs = json.load(open(a.objects))
objs = objs["objects"] if isinstance(objs, dict) else objs
names = sorted(f for f in os.listdir(a.frames) if f.lower().endswith((".jpg", ".jpeg")))
T = len(names)
import cv2  # noqa: E402
H, W = cv2.imread(os.path.join(a.frames, names[0])).shape[:2]
N = len(objs)
masks = np.zeros((N, T, H, W), bool)
prompted = np.zeros(N, bool)
pred = SAM2VideoPredictor.from_pretrained(a.model)
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    st = pred.init_state(video_path=a.frames, offload_video_to_cpu=True, offload_state_to_cpu=True)
    first = {}
    for i, o in enumerate(objs):
        if "box" not in o:
            continue
        f = int(o.get("frame", 0))
        pred.add_new_points_or_box(st, frame_idx=f, obj_id=i, box=np.asarray(o["box"], dtype=np.float32))
        prompted[i] = True
        first[i] = f
    if prompted.any():
        for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=min(first.values())):
            for k, i in enumerate(ids):
                if t < T and t >= first[i]:
                    masks[i, t] = (logits[k, 0] > 0).cpu().numpy()
    pred.reset_state(st)
np.savez_compressed(a.out, masks=masks, prompted=prompted, obj_ids=np.array([str(o.get("id", i)) for i, o in enumerate(objs)]),
                    producer="SAM 2.1 hiera-large, video predictor, one box prompt per object (given in inputs.json)")
print("wrote %s: %d of %d objects prompted, %d frames, mean mask px %s" % (
    a.out, prompted.sum(), N, T, masks.sum((2, 3)).mean(1).astype(int).tolist()), flush=True)
