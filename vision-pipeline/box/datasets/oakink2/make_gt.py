"""Turn OakInk2 sequences into what the eval needs: an egocentric video and ground truth.

Run in the HaWoR container (it has torch, chumpy and ffmpeg), with manotorch on the path:

    PYTHONPATH=/src/manotorch python /xray/box/datasets/oakink2/make_gt.py \
        --root /data/oakink2 --mano /licensed/mano_v1_2 --out /work/oakink2

Per sequence it writes <out>/<short name>/:
    video.mp4   the egocentric camera's frames at 30 fps (the only thing a candidate sees)
    gt.npz      ground truth, never shown to a candidate

Ground-truth joints follow the dataset toolkit's own code (oakink2_preview/launch/viz/seg_3d.py):
manotorch's ManoLayer with rot_mode="quat", center_idx=0, flat_hand_mean=True, joints + tsl.
`cam_extr` maps world to camera there (`transf_point_array_np(cam_extr, j)`), and is kept that way.

manotorch takes its five fingertips from mesh vertices 745, 317, 444/445, 556, 673.
HaWoR's MANO wrapper uses smplx's 744, 320, 443, 554, 671. So fingertips of a perfect
prediction would still sit a few mm from this ground truth. Not corrected here; reported.
"""
import argparse
import glob
import os
import pickle
import subprocess
import sys

import numpy as np
import torch
from manotorch.manolayer import ManoLayer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--mano", required=True, help="folder holding models/MANO_RIGHT.pkl and MANO_LEFT.pkl")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    layers = {side: ManoLayer(mano_assets_root=args.mano, rot_mode="quat", side=name, center_idx=0,
                              use_pca=False, flat_hand_mean=True)
              for side, name in (("lh", "left"), ("rh", "right"))}

    for seq_dir in sorted(glob.glob(os.path.join(args.root, "data", "scene_*"))):
        seq = os.path.basename(seq_dir)
        short = seq.split("++")[0] + "_" + seq.split("__")[2][:8]
        out = os.path.join(args.out, short)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(args.root, "anno_preview", seq + ".pkl"), "rb") as f:
            anno = pickle.load(f)
        ego_serial = [k for k, v in anno["cam_def"].items() if v == "egocentric"][0]
        frame_ids = list(anno["frame_id_list"])
        files = [os.path.join(seq_dir, ego_serial, "%06d.png" % fid) for fid in frame_ids]
        missing = [f for f in files if not os.path.exists(f)]
        if missing:
            sys.exit("%s: %d annotated frames have no image, e.g. %s" % (seq, len(missing), missing[0]))

        # Ground truth at the video's frames (mocap runs at 120 Hz, the video at 30).
        T = len(frame_ids)
        joints = np.full((2, T, 21, 3), np.nan)
        for h, side in enumerate(("lh", "rh")):
            have = [i for i, fid in enumerate(frame_ids) if fid in anno["raw_mano"]]
            if not have:
                continue
            pose = torch.cat([anno["raw_mano"][frame_ids[i]][side + "__pose_coeffs"] for i in have]).float()
            betas = torch.cat([anno["raw_mano"][frame_ids[i]][side + "__betas"] for i in have]).float()
            tsl = torch.cat([anno["raw_mano"][frame_ids[i]][side + "__tsl"] for i in have]).float()
            with torch.no_grad():
                j = layers[side](pose_coeffs=pose, betas=betas).joints + tsl.unsqueeze(1)
            joints[h, have] = j.numpy()
        K = np.stack([anno["cam_intr"]["egocentric"][fid] for fid in frame_ids])
        T_cam_world = np.stack([anno["cam_extr"]["egocentric"][fid] for fid in frame_ids])
        np.savez_compressed(
            os.path.join(out, "gt.npz"),
            sequence=seq, frame_ids=np.array(frame_ids), fps=30,
            cam_K=K,                         # (T, 3, 3)
            cam_T_cam_world=T_cam_world,     # (T, 4, 4), world to camera
            hand_joints_world=joints,        # (2, T, 21, 3) metres, [left, right], NaN where not annotated
        )

        video = os.path.join(out, "video.mp4")
        if not os.path.exists(video):
            listing = os.path.join(out, "frames.txt")
            with open(listing, "w") as f:
                for p in files:
                    f.write("file '%s'\nduration %.8f\n" % (p, 1 / 30))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing,
                            "-vsync", "cfr", "-r", "30", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
                            video + ".tmp.mp4"], check=True)
            os.replace(video + ".tmp.mp4", video)
            os.remove(listing)
        n_video = int(subprocess.run(
            ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
             "stream=nb_read_frames", "-of", "csv=p=0", video], capture_output=True, text=True).stdout.strip())
        annotated = np.isfinite(joints).all(axis=(2, 3)).sum(axis=1)
        print("%-22s %4d frames (video has %d) | fx %.1f | annotated: left %d, right %d | step %s" % (
            short, T, n_video, K[0, 0, 0], annotated[0], annotated[1],
            sorted(set(np.diff(frame_ids).tolist()))), flush=True)
        if n_video != T:
            sys.exit("%s: the video has %d frames but there are %d annotated frames" % (short, n_video, T))


if __name__ == "__main__":
    main()
