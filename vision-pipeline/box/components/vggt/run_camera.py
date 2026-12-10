"""Camera path from VGGT for one sequence folder (frames in video/extracted_images).

    ~/xray/envs/vggt/bin/python box/components/vggt/run_camera.py <sequence folder> [--frames 120]

VGGT takes all its frames in one forward pass, so the clip is subsampled evenly to --frames frames
and the poses in between are interpolated (rotation by slerp, position linearly). It takes no
focal length and its scene has no metric scale: only the error after a fit with scale means anything.
Writes <sequence folder>/cam_vggt.npz: cam_T_world_cam (T, 4, 4), frames (the frames it saw),
focal (its own estimate, pixels at the original image size), seconds.
"""
import argparse, glob, os, time
import numpy as np, torch
from scipy.spatial.transform import Rotation, Slerp
from vggt.models.vggt import VGGT
from vggt.utils.load_fn import load_and_preprocess_images
from vggt.utils.pose_enc import pose_encoding_to_extri_intri

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--frames", type=int, default=120)
a = ap.parse_args()
files = sorted(glob.glob(a.seq.rstrip("/") + "/video/extracted_images/*.jpg")); T = len(files)
idx = np.unique(np.linspace(0, T - 1, min(a.frames, T)).round().astype(int))
model = VGGT.from_pretrained("facebook/VGGT-1B").cuda().eval()
t0 = time.time()
images = load_and_preprocess_images([files[i] for i in idx]).cuda()
with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
    pred = model(images)
extri, intri = pose_encoding_to_extri_intri(pred["pose_enc"], images.shape[-2:])     # camera from world, OpenCV
E = np.tile(np.eye(4), (len(idx), 1, 1)); E[:, :3] = extri[0].float().cpu().numpy()
C = np.linalg.inv(E)                                                                # camera to world
sec = time.time() - t0
out = np.tile(np.eye(4), (T, 1, 1)); t = np.arange(T)
out[:, :3, :3] = Slerp(idx, Rotation.from_matrix(C[:, :3, :3]))(t).as_matrix()
for k in range(3):
    out[:, k, 3] = np.interp(t, idx, C[:, k, 3])
import cv2  # noqa: E402
W0 = cv2.imread(files[0]).shape[1]
focal = float(intri[0, :, 0, 0].float().mean().cpu()) * W0 / images.shape[-1]
np.savez(a.seq.rstrip("/") + "/cam_vggt.npz", cam_T_world_cam=out, frames=idx, focal=focal, seconds=sec)
print("%s: %d of %d frames, %.1f s, focal %.0f px, peak GPU %.1f GB" % (os.path.basename(a.seq.rstrip("/")), len(idx), T, sec, focal, torch.cuda.max_memory_allocated() / 1e9))
