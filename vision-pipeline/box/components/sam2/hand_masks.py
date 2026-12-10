"""Hand masks for a sequence: SAM 2 on each frame, prompted with a hand detector's box.

    python hand_masks.py --frames <folder of jpg frames> --boxes <npz with det_boxes (2,T,4) x0 y0 x1 y1, NaN = none> --out hand_masks.npz

Each frame and hand is segmented on its own (the image predictor, not the video one), so a
mask never depends on a neighbouring frame. The box says which hand; SAM 2 decides the outline.
Nothing here knows about MANO or the candidate's 3D hand.

Output: masks (2, T, H, W) bool, score (2, T) SAM 2's own quality estimate (0 where no box),
producer. Order of the first axis is the boxes' order (left, right in a clip).
"""
import argparse, glob, os
import cv2, numpy as np, torch
from sam2.sam2_image_predictor import SAM2ImagePredictor

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True); ap.add_argument("--boxes", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--model", default="facebook/sam2.1-hiera-large")
a = ap.parse_args()
files = sorted(glob.glob(os.path.join(a.frames, "*.jpg")))
boxes = np.load(a.boxes)["det_boxes"]
T = min(len(files), boxes.shape[1])
pred = SAM2ImagePredictor.from_pretrained(a.model)
h, w = cv2.imread(files[0]).shape[:2]
masks = np.zeros((2, T, h, w), bool); score = np.zeros((2, T), np.float32)
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    for t in range(T):
        have = [i for i in (0, 1) if np.isfinite(boxes[i, t]).all()]
        if not have:
            continue
        pred.set_image(cv2.cvtColor(cv2.imread(files[t]), cv2.COLOR_BGR2RGB))
        for i in have:
            m, s, _ = pred.predict(box=boxes[i, t], multimask_output=False)
            masks[i, t] = m[0] > 0; score[i, t] = float(s[0])
        if t % 300 == 0:
            print("%s %d/%d" % (os.path.basename(os.path.dirname(a.frames.rstrip("/"))), t, T), flush=True)
np.savez_compressed(a.out, masks=masks, score=score, producer="SAM 2.1 hiera-large, image predictor, one box prompt per hand per frame")
print("wrote", a.out, masks.shape, "frames with a mask", (score > 0).sum(1).tolist(), flush=True)
