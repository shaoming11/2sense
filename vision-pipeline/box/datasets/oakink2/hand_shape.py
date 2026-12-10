"""The wearer's MANO hand shape for each prepared OakInk2 sequence, as the stand-in for a hand measured once (row 6.3).

    ~/xray/envs/sam2/bin/python box/datasets/oakink2/hand_shape.py --root ~/xray/datasets/oakink2 --work ~/xray/scratch/oakink2

Writes <work>/<sequence>/hand_betas_given.npy (2, 10): left, right; the median of the annotation's betas.
This is the one piece of ground truth the chain is given besides the camera's intrinsics: a real rig
would get it from measuring the user's hand once, not from the clip.
"""
import argparse, glob, os, pickle
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True); ap.add_argument("--work", required=True); a = ap.parse_args()
for f in sorted(glob.glob(os.path.expanduser(a.root) + "/anno_preview/*.pkl")):
    seq = os.path.basename(f)[:-4]; short = seq.split("++")[0] + "_" + seq.split("__")[2][:8]; d = os.path.join(os.path.expanduser(a.work), short)
    if not os.path.isdir(d):
        continue
    anno = pickle.load(open(f, "rb")); b = np.zeros((2, 10))
    for h, side in enumerate(("lh", "rh")):
        b[h] = np.median(np.concatenate([np.asarray(v[side + "__betas"]).reshape(-1, 10) for v in anno["raw_mano"].values()]), 0)
    np.save(d + "/hand_betas_given.npy", b); print(short, np.round(b[:, :3], 2).tolist(), flush=True)
