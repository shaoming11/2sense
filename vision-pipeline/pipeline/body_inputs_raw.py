"""Stage 3 inputs from a clip alone (no ground truth): the "hawor" condition of body_inputs.py. PROPOSED.

    python body_inputs_raw.py --video video.mp4 --clip <stage 6 clip> --calib cam_to_head.npy \
                              --camera_height_m 1.55 --out <folder>

Writes traj.npz, wrist.npz, cam_to_head.npy and frame.npz in body_inputs.py's layout, for OmniEgoCap's
run_body.sh. The camera path and wrists come from the clip; up comes from gravity_tracks.py (spec row
1.5, which misses its bar on ARCTIC). The floor is NOT measured from a tabletop clip (row 1.6 not
built): the camera's height above the floor on the first frame is given by the person running it.
"""
import argparse
import os
import sys

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import gravity_tracks  # noqa: E402
import regravity_clip  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--calib", required=True, help="T_cam_head 4x4 (.npy), measured once per mount")
    ap.add_argument("--camera_height_m", type=float, required=True, help="camera above the floor on the first frame")
    ap.add_argument("--orient_clip", default="", help="clip to take the wrist rotations from when --clip has none (the final clip drops the MANO fields)")
    ap.add_argument("--floor_from", default="", help="gravity_tracks.npz: when its fit saw a floor (row 1.6), the camera height is measured from it")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    meta, a = clipdata.load(args.clip)
    if "hand_global_orient" not in a and args.orient_clip:
        a = dict(a, hand_global_orient=clipdata.load(args.orient_clip)[1]["hand_global_orient"])
    T = meta["n_frames"]
    r, info = gravity_tracks.estimate(args.video, args.clip)
    if r is None:
        sys.exit("gravity fit failed: %s" % info)
    Twc = a["cam_T_world_cam"]
    M = regravity_clip.frame_from_plane(r["up_world_fused"], r["plane_d_world"], Twc[0])
    height, src = args.camera_height_m, "given"
    if args.floor_from and os.path.exists(args.floor_from):
        g = np.load(args.floor_from)
        if "floor_below_plane_m" in g.files and np.isfinite(g["floor_below_plane_m"]):
            height, src = float(g["cam_height_above_plane"][0] - g["floor_below_plane_m"]), "measured from the floor points (row 1.6)"
    print("camera height on the first frame: %.2f m, %s" % (height, src))
    M[2, 3] += height - (M @ Twc[0])[2, 3]

    wrist = np.tile(np.eye(4), (T, 2, 1, 1))
    ok = np.isfinite(a["hand_joints"]).all(axis=(2, 3)).T
    for h in (0, 1):
        g = a["hand_global_orient"][h][ok[:, h]]
        good = np.isfinite(g).all(1)
        idx = np.where(ok[:, h])[0][good]
        wrist[idx, h, :3, :3] = Rotation.from_rotvec(g[good]).as_matrix()
        wrist[ok[:, h], h, :3, 3] = a["hand_joints"][h][ok[:, h], 0]
    visible = (a["hand_source"] >= clipdata.OBSERVED_FROM).T & ok
    wrist_w = M[None, None] @ np.where(np.isfinite(wrist), wrist, np.eye(4))
    wrist_w[~visible] = np.eye(4)

    os.makedirs(args.out, exist_ok=True)
    np.savez(os.path.join(args.out, "traj.npz"), T_world_cam=M[None] @ Twc, time_s=np.arange(T) / float(meta.get("fps", 30)))
    np.savez(os.path.join(args.out, "wrist.npz"), wrist=wrist_w, visible=visible)
    np.save(os.path.join(args.out, "cam_to_head.npy"), np.load(args.calib))
    np.savez(os.path.join(args.out, "frame.npz"), M=M, cond="raw", clip=os.path.basename(os.path.normpath(args.clip)),
             gravity=str(info))
    print("%d frames, wrists visible %.0f%% / %.0f%%, camera height given %.2f m" % (
        T, 100 * visible[:, 0].mean(), 100 * visible[:, 1].mean(), args.camera_height_m))


if __name__ == "__main__":
    main()
