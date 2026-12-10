"""Stage 0b.3: the masks HaWoR's SLAM ignores, widened to hands, forearms and handled objects.

    ~/xray/envs/sam2/bin/python box/components/hawor/slam_masks.py <sequence folder> [--obj obj_masks_sam2.npz] [--grow 15]

HaWoR's SLAM already skips its own hand masks (video/tracks_*/model_masks.npy). This writes a copy
of the HaWoR working folder, <sequence>/video_m/, whose model_masks.npy is the union of
  * HaWoR's hand masks,
  * the SAM 2 object masks in --obj (every object in the file: they are the handled ones),
  * a forearm guess: the band from each hand mask to the bottom edge of the image, as wide as the hand,
all grown by --grow pixels. video_m.mp4 links to video.mp4; run_masked.sh then reruns HaWoR on it,
which reuses the detections and redoes SLAM, scale and the world hands.
"""
import argparse, glob, os, shutil
import cv2, numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--obj", default="obj_masks_sam2.npz"); ap.add_argument("--grow", type=int, default=15)
a = ap.parse_args(); d = a.seq.rstrip("/")
src, dst = d + "/video", d + "/video_m"
tr = os.path.basename(glob.glob(src + "/tracks_*")[0])
os.makedirs(dst + "/" + tr, exist_ok=True)
for f in glob.glob("%s/%s/*" % (src, tr)):
    if not f.endswith("model_masks.npy"):
        shutil.copy(f, dst + "/" + tr)
if not os.path.exists(dst + "/cam_space"):
    shutil.copytree(src + "/cam_space", dst + "/cam_space")
if not os.path.exists(dst + "/extracted_images"):
    os.symlink("../video/extracted_images", dst + "/extracted_images")
if not os.path.exists(d + "/video_m.mp4"):
    os.symlink("video.mp4", d + "/video_m.mp4")
m = np.load("%s/%s/model_masks.npy" % (src, tr), allow_pickle=True).astype(bool); T, H, W = m.shape
hand = m.copy(); out = m.copy()
if os.path.exists(d + "/" + a.obj):
    o = np.load(d + "/" + a.obj)["masks"]; out[:o.shape[1]] |= o.any(0)[:T]
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * a.grow + 1, 2 * a.grow + 1))
for t in range(T):
    n, lab = cv2.connectedComponents(hand[t].astype(np.uint8))
    for c in range(1, n):
        ys, xs = np.where(lab == c)
        if len(ys) > 200:
            out[t, int(ys.mean()):, xs.min():xs.max() + 1] = True          # forearm band down to the image edge
    out[t] = cv2.dilate(out[t].astype(np.uint8), k) > 0
np.save("%s/%s/model_masks.npy" % (dst, tr), out)
print("%s: masked share %.3f (HaWoR's own %.3f)" % (os.path.basename(d), out.mean(), m.mean()))
