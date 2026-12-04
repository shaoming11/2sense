"""Stage 3.3 input: 2D elbows from the image, RTMW (rtmlib). Assigned to the wearer's left and right arm by the wrist.

    ~/xray/envs/rtmw/bin/python box/components/rtmw/run_elbows.py <sequence folder> --clip clip_hawor [--stride 1]

A whole-body detector sees the wearer's own arms as (part of) a person; its left/right labels mean
nothing from a head camera. So for each detected arm (elbow, wrist pair, either label), the arm is
given to the clip's hand whose projected wrist is nearest the detected wrist, within 60 px.
Writes <sequence>/elbows2d.npz: elbow_xy (T, 2, 2) pixels (left, right; NaN if none), elbow_score (T, 2).
Reads the clip only for the hands' projected wrists and intrinsics; no ground truth.
"""
import argparse, glob, json, os
import cv2, numpy as np
from rtmlib import Wholebody

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--clip", default="clip_hawor"); ap.add_argument("--stride", type=int, default=1); a = ap.parse_args()
d = a.seq.rstrip("/"); files = sorted(glob.glob(d + "/video/extracted_images/*.jpg")); T = len(files)
c = np.load("%s/%s/clip.npz" % (d, a.clip)); K = c["cam_K"]; Tcw = np.linalg.inv(c["cam_T_world_cam"])
w = np.einsum("tij,htj->hti", Tcw[:, :3, :3], np.nan_to_num(c["hand_joints"][:, :, 0])) + Tcw[None, :, :3, 3]
uv = w @ K.T; uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-6, 1e-6, uv[..., 2:]); uv[~np.isfinite(c["hand_joints"][:, :, 0]).all(2)] = np.nan
wb = Wholebody(mode="performance", backend="onnxruntime", device="cuda")
xy = np.full((T, 2, 2), np.nan); sc = np.zeros((T, 2)); n_det = 0
for t in range(0, T, a.stride):
    kp, s = wb(cv2.imread(files[t]))
    for p in range(len(kp)):
        for el, wr in ((7, 9), (8, 10)):
            if s[p, el] < 0.3 or s[p, wr] < 0.3:
                continue
            n_det += 1
            dist = [np.linalg.norm(kp[p, wr] - uv[h, t]) if np.isfinite(uv[h, t]).all() else np.inf for h in (0, 1)]
            h = int(np.argmin(dist))
            if dist[h] < 60 and s[p, el] > sc[t, h]:
                xy[t, h] = kp[p, el]; sc[t, h] = s[p, el]
np.savez_compressed(d + "/elbows2d.npz", elbow_xy=xy, elbow_score=sc, producer="RTMW (rtmlib Wholebody, performance), arms assigned by the clip's projected wrists")
print("%s: %d frames, %d arm detections, elbows kept left %d right %d (score >= 0.5: %d, %d)" % (os.path.basename(d), len(range(0, T, a.stride)), n_det, (sc[:, 0] > 0).sum(), (sc[:, 1] > 0).sum(), (sc[:, 0] >= 0.5).sum(), (sc[:, 1] >= 0.5).sum()))
