"""Object masks for DexYCB videos from SAM 2's video predictor, prompted once.

    python object_masks.py <video folders under scratch/dexycb_obj> [--data ~/xray/datasets]

Each object gets one prompt: its true mask on frame 0 (DexYCB's label image `seg`), the same
information the first pose registration is given. SAM 2 then carries the masks through the clip
by itself; no later label is read. An object with under 300 labelled pixels on frame 0 gets no
prompt and an empty mask throughout.

Writes <video folder>/obj_masks_sam2.npz: masks (N, T, H, W) bool in obj_gt.npz's object order,
prompted (N,) bool, producer. Skips folders that already have it.
"""
import argparse, os, shutil, tempfile
import numpy as np, torch
from sam2.sam2_video_predictor import SAM2VideoPredictor

ap = argparse.ArgumentParser()
ap.add_argument("seqs", nargs="+"); ap.add_argument("--data", default=os.path.expanduser("~/xray/datasets"))
ap.add_argument("--model", default="facebook/sam2.1-hiera-large")
a = ap.parse_args()
pred = SAM2VideoPredictor.from_pretrained(a.model)
for d in a.seqs:
    d = d.rstrip("/"); out = d + "/obj_masks_sam2.npz"
    if os.path.exists(out):
        continue
    try:
        og = np.load(d + "/obj_gt.npz"); T = np.load(d + "/gt.npz")["frame_ids"].shape[0]
        src = open(d + "/frames_dir.txt").read().strip().replace("/data/", a.data.rstrip("/") + "/", 1)
        tmp = tempfile.mkdtemp(prefix="sam2_")
        for t in range(T):                                   # SAM 2 wants <number>.jpg
            os.symlink("%s/color_%06d.jpg" % (src, t), "%s/%06d.jpg" % (tmp, t))
        with np.load(src + "/labels_000000.npz") as lab:
            seg = lab["seg"]
        H, W = seg.shape; N = len(og["seg_ids"])
        masks = np.zeros((N, T, H, W), bool); prompted = np.zeros(N, bool)
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            st = pred.init_state(video_path=tmp)
            for i, sid in enumerate(og["seg_ids"]):
                m = seg == sid
                if m.sum() >= 300:
                    pred.add_new_mask(st, 0, i, m); prompted[i] = True
            if prompted.any():
                for t, ids, logits in pred.propagate_in_video(st):
                    for k, i in enumerate(ids):
                        masks[i, t] = (logits[k, 0] > 0).cpu().numpy()
            pred.reset_state(st)
        shutil.rmtree(tmp)
        np.savez_compressed(out, masks=masks, prompted=prompted,
                            producer="SAM 2.1 hiera-large, video predictor, one mask prompt per object on frame 0 (true mask)")
        print("%s: %d of %d objects prompted, mean mask px %s" % (os.path.basename(d), prompted.sum(), N, masks.sum((2, 3)).mean(1).astype(int).tolist()), flush=True)
    except Exception as e:  # noqa: BLE001
        print("Error in %s: %r" % (os.path.basename(d), e), flush=True)
print("MASKS DONE")
