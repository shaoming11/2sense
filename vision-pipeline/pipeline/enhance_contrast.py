"""A contrast-boosted copy of the frames, for a stage to be pointed at. PROPOSED, and used by nothing by default.

    python pipeline/enhance_contrast.py --frames <folder of jpg frames> --out <folder> [--clip 3.0] [--tile 8] [--sharpen 0.0]

Clear glass barely differs from what is behind it, so the mask and depth models lose it. This writes a copy of the
frames with local contrast raised (CLAHE on lightness in Lab: each --tile x --tile block of the picture gets its own
histogram stretch, limited by --clip so flat areas do not turn to noise; colour is left alone), and optionally
sharpened (--sharpen, unsharp mask amount). Same file names, same size, so any stage can be pointed at the copy.
The copy is for the models only: render_chain.py draws on the original video.
Tested on one clip (scene 3, 6 Dec), per stage and then end to end. SAM 2 seeded on the tube in its rack keeps it
on more frames at the clip's start (100% against 40%); Metric3D depth is worse on it (rack 1.75 against 1.32 of
true over the first 150 frames) and still reads through the glass; and the object chain run on SAM 2 masks from the
copy ends worse than on masks from the original (tube centre error 135 against 93 mm). So no stage uses it.
"""
import argparse, os
import cv2

ap = argparse.ArgumentParser(); ap.add_argument("--frames", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--clip", type=float, default=3.0); ap.add_argument("--tile", type=int, default=8); ap.add_argument("--sharpen", type=float, default=0.0); a = ap.parse_args()
os.makedirs(a.out, exist_ok=True); cl = cv2.createCLAHE(clipLimit=a.clip, tileGridSize=(a.tile, a.tile)); n = 0
for f in sorted(os.listdir(a.frames)):
    if f.lower().endswith((".jpg", ".jpeg", ".png")):
        lab = cv2.cvtColor(cv2.imread(os.path.join(a.frames, f)), cv2.COLOR_BGR2LAB); lab[:, :, 0] = cl.apply(lab[:, :, 0]); im = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        if a.sharpen:
            im = cv2.addWeighted(im, 1 + a.sharpen, cv2.GaussianBlur(im, (0, 0), 2.0), -a.sharpen, 0)
        cv2.imwrite(os.path.join(a.out, f), im, [cv2.IMWRITE_JPEG_QUALITY, 95]); n += 1
print("wrote %d frames to %s (CLAHE clip %.1f, tile %d, sharpen %.1f)" % (n, a.out, a.clip, a.tile, a.sharpen))
