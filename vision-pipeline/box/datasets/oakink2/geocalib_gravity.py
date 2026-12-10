"""Gravity per frame from GeoCalib (single image), for one folder of frames.

    python geocalib_gravity.py --frames <folder> --focal 605.9 --out gravity_geocalib.npz [--every 1]

Output: up_cam (T, 3), GeoCalib's gravity vector in the camera frame (x right, y down,
z forward). It is the UP direction: zero roll and pitch give (0, -1, 0)
[src: geocalib/gravity.py, Gravity.from_rp, read 2 Dec 2026]. NaN on skipped frames.
uncertainty (T,) is GeoCalib's own gravity_uncertainty.
"""
import argparse, glob, os
import numpy as np, torch
from geocalib import GeoCalib

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True); ap.add_argument("--focal", type=float); ap.add_argument("--out", required=True)
ap.add_argument("--every", type=int, default=1)
a = ap.parse_args()
files = sorted(glob.glob(os.path.join(a.frames, "*.jpg")))
m = GeoCalib().cuda()
up = np.full((len(files), 3), np.nan); unc = np.full(len(files), np.nan)
pri = {"focal": torch.tensor(a.focal).cuda()} if a.focal else {}
for i in range(0, len(files), a.every):
    r = m.calibrate(m.load_image(files[i]).cuda(), priors=pri)
    up[i] = r["gravity"].vec3d[0].cpu().numpy(); unc[i] = float(r["gravity_uncertainty"].reshape(-1)[0])
np.savez(a.out, up_cam=up, uncertainty=unc, producer="GeoCalib 1dedb29, pinhole weights, focal prior %s" % a.focal)
print("wrote", a.out, int(np.isfinite(unc).sum()), "frames")
