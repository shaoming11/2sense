"""Metric depth for every frame of a video, from the Metric3D copy inside the HaWoR image.

Run inside the HaWoR container, from /opt/HaWoR:

    python /xray/hawor/save_depth.py --frames <folder of jpg frames> --K fx fy cx cy --out depth.npz

Or many videos with one model load, each line of the list being "frames_folder fx fy cx cy out.npz":

    python /xray/hawor/save_depth.py --list jobs.txt

HaWoR itself runs Metric3D only on its SLAM keyframes and throws the maps away.
Stage 1 wants a depth map per frame (floor fit, stage 6 depth term), so this saves them.

Output: depth (T, H/2, W/2) float16, metres, at half resolution; K_half (3, 3) for
that resolution; frames (T,) file names.
"""
import argparse
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "thirdparty", "Metric3D"))
from metric import Metric3D  # noqa: E402


def one(model, frames, K, out_path):
    files = sorted(glob.glob(os.path.join(frames, "*.jpg")))
    if not files:
        sys.exit("no frames in " + frames)
    h, w = cv2.imread(files[0]).shape[:2]
    out = np.zeros((len(files), h // 2, w // 2), dtype=np.float16)
    for i, f in enumerate(files):
        d = model(f, np.array(K))
        d = cv2.resize(np.asarray(d, dtype=np.float32), (w, h))
        out[i] = cv2.resize(d, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        if i % 200 == 0:
            print("%s %d/%d median depth %.2f m" % (os.path.basename(frames), i, len(files), float(np.median(d))), flush=True)
    fx, fy, cx, cy = K
    K_half = np.array([[fx / 2, 0, cx / 2], [0, fy / 2, cy / 2], [0, 0, 1.0]])
    np.savez_compressed(out_path, depth=out, K_half=K_half, frames=np.array([os.path.basename(f) for f in files]),
                        producer="Metric3D v2 ViT-L (metric_depth_vit_large_800k), as shipped in HaWoR 66c7d41")
    print("wrote", out_path, out.shape, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames"); ap.add_argument("--K", nargs=4, type=float); ap.add_argument("--out")
    ap.add_argument("--list", default="")
    args = ap.parse_args()
    jobs = [(args.frames, args.K, args.out)] if not args.list else [
        (x[0], [float(v) for v in x[1:5]], x[5]) for x in (line.split() for line in open(args.list) if line.strip())]
    model = Metric3D("thirdparty/Metric3D/weights/metric_depth_vit_large_800k.pth")
    for frames, K, out_path in jobs:
        if not os.path.exists(out_path):
            one(model, frames, K, out_path)


if __name__ == "__main__":
    main()
