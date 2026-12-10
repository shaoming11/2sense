"""Body ground truth for OakInk2 sequences: the 22 SMPL-X body joints per video frame, world frame.

Run in the HaWoR container with the dataset toolkit on the path:

    PYTHONPATH=/src/OakInk2/src python /xray/box/datasets/oakink2/make_body_gt.py \
        --root /data/oakink2 --smplx /licensed_local/models/smplx --work /work/oakink2

For every <work>/<short name>/gt.npz it writes body_gt.npz beside it, on the same frames:
    body_joints_world (T, 22, 3)   metres, NaN where the frame has no body annotation
    head_R_world (T, 3, 3)         the head joint's rotation in the world
    wrist_R_world (T, 2, 3, 3)     the left and right wrist joints' rotations in the world
    joint_names

The joints come from the toolkit's own SMPLXLayer, built as its viewer builds it
(oakink2_preview/viz/gui.py: rot_mode "quat", 300 shape components, gender neutral),
fed the annotation's raw_smplx entries unchanged.
"""
import argparse, glob, os, pickle
import numpy as np, torch
from oakink2_preview.layer import smplx

NAMES = ["pelvis", "left_hip", "right_hip", "spine1", "left_knee", "right_knee", "spine2", "left_ankle", "right_ankle",
         "spine3", "left_foot", "right_foot", "neck", "left_collar", "right_collar", "head", "left_shoulder",
         "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist"]

ap = argparse.ArgumentParser()
ap.add_argument("--root", required=True); ap.add_argument("--smplx", required=True); ap.add_argument("--work", required=True)
a = ap.parse_args()
layer = smplx.SMPLXLayer(a.smplx, dtype=torch.float32, rot_mode="quat", num_betas=300, gender="neutral").cuda()
for gt_path in sorted(glob.glob(os.path.join(a.work, "*", "gt.npz"))):
    d = os.path.dirname(gt_path)
    if os.path.exists(d + "/body_gt.npz"):
        continue
    gt = np.load(gt_path)
    seq = str(gt["sequence"])
    hits = glob.glob(os.path.join(a.root, "anno_preview", seq + ".pkl")) or \
           [p for p in glob.glob(os.path.join(a.root, "anno_preview", "*.pkl")) if os.path.basename(d).split("_")[-1] in p]
    with open(hits[0], "rb") as f:
        anno = pickle.load(f)
    out = np.full((len(gt["frame_ids"]), 22, 3), np.nan, dtype=np.float32)
    head_R = np.full((len(gt["frame_ids"]), 3, 3), np.nan, dtype=np.float32)
    wrist_R = np.full((len(gt["frame_ids"]), 2, 3, 3), np.nan, dtype=np.float32)
    gap = 0.0
    have = [i for i, fid in enumerate(gt["frame_ids"]) if int(fid) in anno["raw_smplx"]]
    for s in range(0, len(have), 256):
        idx = have[s:s + 256]
        batch = {k: torch.cat([anno["raw_smplx"][int(gt["frame_ids"][i])][k] for i in idx]).float().cuda()
                 for k in anno["raw_smplx"][int(gt["frame_ids"][idx[0]])]}
        with torch.no_grad():
            res = layer(**batch)
            out[idx] = res.joints[:, :22].cpu().numpy()
            # global joint transforms: the head joint's rotation (SMPL axes: x left, y up, z forward)
            head_R[idx] = res.transform_abs[:, 15, :3, :3].cpu().numpy()
            wrist_R[idx] = res.transform_abs[:, [20, 21], :3, :3].cpu().numpy()
            gap = max(gap, float((res.transform_abs[:, 15, :3, 3] - res.joints[:, 15]).abs().max()))
    if gap > 1e-3:
        raise SystemExit("transform_abs is not the joints' global transform (head off by %.3f m)" % gap)
    np.savez_compressed(d + "/body_gt.npz", body_joints_world=out, head_R_world=head_R, wrist_R_world=wrist_R,
                        joint_names=np.array(NAMES))
    # sanity: the body's wrists against the hand ground truth's wrists
    w = np.linalg.norm(out[:, [20, 21]] - gt["hand_joints_world"][:, :, 0].transpose(1, 0, 2), axis=2) * 1000
    print("%s: %d/%d frames | body wrist vs hand wrist: median %.0f mm | lowest foot y %.2f, head y %.2f" % (
        os.path.basename(d), len(have), len(out), np.nanmedian(w), np.nanmin(out[:, [10, 11], 1]), np.nanmedian(out[:, 15, 1])), flush=True)
