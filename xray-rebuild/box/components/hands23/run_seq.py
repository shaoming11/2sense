"""Stage 4.1, first half: the Hands23 detector on every --stride-th frame of a sequence.

    cd ~/xray/src/hands23_detector && ~/xray/envs/hands23/bin/python ~/xray/box/components/hands23/run_seq.py <sequence folders> [--stride 3]

Reads <sequence>/video/extracted_images/*.jpg. Writes <sequence>/hands23.npz, one row per detected hand:
frame, side (0 left, 1 right), contact (Hands23's state name), hand_box, hand_score, and, when the
hand has a first object, obj_box, obj_score, obj_touch and obj_mask (rows without one hold an empty mask).
Default thresholds of the repo's demo (0.7, 0.5, 0.3, 0.3, 0.7). No ground truth is read.
"""
import argparse, glob, os, sys, time
import cv2, numpy as np
sys.path.insert(0, os.getcwd())
from detectron2.engine import DefaultPredictor
from demo import deal_output, set_cfg

ap = argparse.ArgumentParser(); ap.add_argument("seqs", nargs="+"); ap.add_argument("--stride", type=int, default=3)
a = ap.parse_args()
cfg_args = argparse.Namespace(hand_thresh=0.7, first_obj_thresh=0.5, second_obj_thresh=0.3, hand_rela=0.3, obj_rela=0.7,
                              model_weights="./model_weights/model_hands23.pth", config_file="./faster_rcnn_X_101_32x8d_FPN_3x_Hands23.yaml")
pred = DefaultPredictor(set_cfg(cfg_args))
for d in a.seqs:
    d = d.rstrip("/"); files = sorted(glob.glob(d + "/video/extracted_images/*.jpg")); t0 = time.time(); R = []
    for t in range(0, len(files), a.stride):
        im = cv2.imread(files[t])
        for h in deal_output(im=im, predictor=pred):
            R.append(dict(frame=t, side=int(h.hand_side == "right_hand"), contact=h.contactState, hand_box=h.hand_bbox, hand_score=h.pred_score,
                          obj_box=h.obj_bbox if h.has_first else np.full(4, np.nan), obj_score=h.obj_pred_score if h.has_first else np.nan,
                          obj_touch=h.obj_touch if h.has_first else "", obj_mask=h.obj_masks if h.has_first else np.zeros(im.shape[:2], bool)))
    keys = ["frame", "side", "contact", "hand_box", "hand_score", "obj_box", "obj_score", "obj_touch", "obj_mask"]
    np.savez_compressed(d + "/hands23.npz", stride=a.stride, n_frames=len(files), seconds=time.time() - t0,
                        **{k: np.array([r[k] for r in R]) for k in keys})
    c = [r["contact"] for r in R]
    print("%s: %d frames, %d hands, %d with an object, contact states %s, %.0f s" % (
        os.path.basename(d), len(range(0, len(files), a.stride)), len(R), sum(np.isfinite(r["obj_score"]) for r in R), {k: c.count(k) for k in set(c)}, time.time() - t0), flush=True)
