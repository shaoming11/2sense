"""2D arm keypoints on every frame, RTMW (rtmlib Wholebody). PROPOSED. Input to arm_wrist.py.

    ~/xray/envs/rtmw/bin/python box/components/rtmw/run_arms.py <run folder> [--stride 1]

Agreed with the user 7 Dec (their idea: "track the forearm and the visible arm. u can extend the forearm to map the
hand"). Every person RTMW finds is kept, not just the best: on a handheld clip the arms come in from the frame's edge
and the detector may split them into several partial people. Per frame, per detected person: shoulders, elbows,
wrists (COCO-WholeBody 5-10) and the 21 hand points of each hand (91-111 left, 112-132 right), with scores.
Labels left/right are the detector's and mean little here; arm_wrist.py assigns arms to the clip's hands.
Writes <run>/arms2d.npz: kp (T, P, 133, 2) pixels at the video's size, score (T, P, 133), n_person (T,).
"""
import argparse, glob, os
import cv2, numpy as np
from rtmlib import Wholebody

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--stride", type=int, default=1); ap.add_argument("--max_people", type=int, default=4)
a = ap.parse_args(); d = a.run.rstrip("/")
files = sorted(glob.glob(d + "/video/extracted_images/*.jpg")); T = len(files)
wb = Wholebody(mode="performance", backend="onnxruntime", device="cuda")
KP = np.full((T, a.max_people, 133, 2), np.nan, np.float32); S = np.zeros((T, a.max_people, 133), np.float32); n = np.zeros(T, int)
for t in range(0, T, a.stride):
    kp, s = wb(cv2.imread(files[t]))
    order = np.argsort(-s[:, 5:11].mean(1))[:a.max_people] if len(kp) else []
    for j, p in enumerate(order):
        KP[t, j] = kp[p]; S[t, j] = s[p]
    n[t] = len(order)
np.savez_compressed(d + "/arms2d.npz", kp=KP, score=S, n_person=n, producer="RTMW (rtmlib Wholebody, performance), every person kept")
el = (S[:, :, [7, 8]] > 0.4).any((1, 2))
print("%s: %d frames, people per frame median %d, frames with an elbow above 0.4: %d" % (os.path.basename(d), T, int(np.median(n)), int(el.sum())))
