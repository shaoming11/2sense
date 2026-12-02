"""Metric depth for every frame of a video, from the Metric3D copy inside the HaWoR image.

Run inside the HaWoR container, from /opt/HaWoR:

    python /xray/hawor/save_depth.py --frames <folder of jpg frames> --K fx fy cx cy --out depth.npz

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--K", nargs=4, type=float, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    files = sorted(glob.glob(os.path.join(args.frames, "*.jpg")))
    if not files:
        sys.exit("no frames in " + args.frames)
    model = Metric3D("thirdparty/Metric3D/weights/metric_depth_vit_large_800k.pth")
    h, w = cv2.imread(files[0]).shape[:2]
    out = np.zeros((len(files), h // 2, w // 2), dtype=np.float16)
    for i, f in enumerate(files):
        d = model(f, np.array(args.K))
        d = cv2.resize(np.asarray(d, dtype=np.float32), (w, h))
        out[i] = cv2.resize(d, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        if i % 200 == 0:
            print("%s %d/%d median depth %.2f m" % (os.path.basename(args.frames), i, len(files), float(np.median(d))), flush=True)
    fx, fy, cx, cy = args.K
    K_half = np.array([[fx / 2, 0, cx / 2], [0, fy / 2, cy / 2], [0, 0, 1.0]])
    np.savez_compressed(args.out, depth=out, K_half=K_half, frames=np.array([os.path.basename(f) for f in files]),
                        producer="Metric3D v2 ViT-L (metric_depth_vit_large_800k), as shipped in HaWoR 66c7d41")
    print("wrote", args.out, out.shape)


if __name__ == "__main__":
    main()
