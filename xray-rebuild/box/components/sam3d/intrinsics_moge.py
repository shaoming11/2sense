"""Stage 1.2: focal length from the video alone, MoGe (installed with SAM 3D Objects, which uses it for depth).

    ~/xray/envs/sam3d/bin/python box/components/sam3d/intrinsics_moge.py <sequence folder> [--n 20] [--gt]

MoGe estimates a point map and the camera's intrinsics per image. Run on --n frames spread over the
clip; the focal length is the median, the principal point is taken as the image centre.
Writes <sequence>/intrinsics_est.json: {"K": [fx, fy, cx, cy], "focal_per_frame": [...], "producer"}.
--gt prints the error against gt.npz's cam_K (the bar is 2%).
"""
import argparse, glob, json, os
import cv2, numpy as np, torch
from moge.model.v1 import MoGeModel

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--n", type=int, default=20); ap.add_argument("--gt", action="store_true"); a = ap.parse_args()
d = a.seq.rstrip("/"); files = sorted(glob.glob(d + "/video/extracted_images/*.jpg"))
model = MoGeModel.from_pretrained("Ruicheng/moge-vitl").cuda().eval(); fs = []
for i in np.linspace(0, len(files) - 1, a.n).round().astype(int):
    img = cv2.cvtColor(cv2.imread(files[i]), cv2.COLOR_BGR2RGB); H, W = img.shape[:2]
    with torch.no_grad():
        out = model.infer(torch.from_numpy(img).permute(2, 0, 1).float().cuda() / 255)
    Kn = out["intrinsics"].cpu().numpy(); fs.append([Kn[0, 0] * W, Kn[1, 1] * H])
fs = np.array(fs); fx, fy = np.median(fs, 0)
json.dump(dict(K=[float(fx), float(fy), W / 2, H / 2], focal_per_frame=fs[:, 0].tolist(), producer="MoGe vitl, median of %d frames" % a.n), open(d + "/intrinsics_est.json", "w"))
msg = "%s: focal %.0f x %.0f px (per-frame fx %.0f to %.0f)" % (os.path.basename(d), fx, fy, fs[:, 0].min(), fs[:, 0].max())
if a.gt:
    K = np.load(d + "/gt.npz")["cam_K"][0]; msg += "; true %.0f, error %+.1f%%" % (K[0, 0], 100 * (fx / K[0, 0] - 1))
print(msg)
