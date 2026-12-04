"""How well SAM 2's object masks (obj_masks_sam2.npz) match DexYCB's label image, per frame.

    python mask_quality.py <video folders under scratch/dexycb_obj> [--data ~/xray/datasets]

Frames where the label gives the object at least 300 visible pixels are scored. Prints, for the
grasped object before and after the lift (2 cm from where it started) and for objects on the table:
frames, median overlap (intersection over union), share of frames with overlap under 0.5, and
share where SAM 2's mask is empty (under 50 pixels).
"""
import argparse, os
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("seqs", nargs="+"); ap.add_argument("--data", default=os.path.expanduser("~/xray/datasets"))
a = ap.parse_args()
rows = {"grasped, before lift": [], "grasped, after lift": [], "on table": []}; empty = {k: [] for k in rows}
for d in a.seqs:
    d = d.rstrip("/")
    if not os.path.exists(d + "/obj_masks_sam2.npz"):
        continue
    og, gt = np.load(d + "/obj_gt.npz"), np.load(d + "/gt.npz"); mk = np.load(d + "/obj_masks_sam2.npz")["masks"]
    src = open(d + "/frames_dir.txt").read().strip().replace("/data/", a.data.rstrip("/") + "/", 1)
    T = mk.shape[1]
    for t in range(T):
        with np.load("%s/labels_%06d.npz" % (src, t)) as lab:
            seg = lab["seg"]
        for i, sid in enumerate(og["seg_ids"]):
            true = seg == sid
            if true.sum() < 300:
                continue
            pos = og["obj_T_world"][i, :, :3, 3]
            if str(og["obj_ids"][i]) == str(gt["grasped"]):
                key = "grasped, after lift" if np.linalg.norm(pos[t] - pos[0]) > 0.02 or (np.linalg.norm(pos[:t] - pos[0], axis=1) > 0.02).any() else "grasped, before lift"
            else:
                key = "on table"
            m = mk[i, t]
            rows[key].append((m & true).sum() / max((m | true).sum(), 1)); empty[key].append(m.sum() < 50)
for k, v in rows.items():
    v = np.array(v)
    print("%-22s frames %6d   median overlap %.3f   under 0.5: %4.1f%%   empty: %4.1f%%" % (k, len(v), np.median(v), 100 * (v < 0.5).mean(), 100 * np.mean(empty[k])))
