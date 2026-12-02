"""Stage 3: write the inputs a body candidate needs, from a clip or from ground truth. PROPOSED.

    python body_inputs.py --seq <sequence folder> --cond oracle|oracle_sharedcal|hawor --out <folder>
                          [--clip clip_hawor_s6] [--calib cam_to_head.npy]

A body candidate of the "head path + wrists" kind (OmniEgoCap, EgoAllo) wants:
  traj.npz         T_world_cam (N, 4, 4), time_s (N,): metric world, z up, FLOOR at z = 0
  wrist.npz        wrist (N, 2, 4, 4) in that world, visible (N, 2)
  cam_to_head.npy  T_cam_head (x_cam = T @ x_head), head = SMPL head joint (x left, y up, z forward)
and this also writes
  frame.npz        M (4, 4): candidate world = M @ source world, so a result can be taken back

Conditions:
  oracle             everything from ground truth: camera path, wrist joints of the body fit, this
                     sequence's own camera-to-head transform, the floor from the body's feet.
                     An upper bound: what the candidate does with perfect inputs.
  oracle_sharedcal   the same, but the camera-to-head transform comes from --calib (measured on
                     another recording). Shows what a once-per-mount calibration costs.
  hawor              the candidate's own evidence: --clip's camera path and wrists (rotation = MANO
                     global_orient, position = wrist joint, visible = estimated from the image),
                     gravity from gravity_tracks.py, --calib for the head. The floor is NOT known
                     from a tabletop clip, so it is taken from ground truth here (the camera's true
                     height above the floor on the first frame); that part is still an oracle.
"""
import argparse
import os
import sys

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

Y_UP_TO_Z_UP = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])
FOOT_JOINT_ABOVE_FLOOR = 0.03      # [est] SMPL foot joint height when standing


def gt_floor_y(body):
    feet = body["body_joints_world"][:, [10, 11], 1]
    return float(np.nanpercentile(feet, 1)) - FOOT_JOINT_ABOVE_FLOOR


def cam_to_head_from_gt(gt, body):
    """Median T_cam_head over a sequence."""
    ok = np.isfinite(body["head_R_world"]).all(axis=(1, 2))
    T_world_head = np.tile(np.eye(4), (ok.sum(), 1, 1))
    T_world_head[:, :3, :3] = body["head_R_world"][ok]
    T_world_head[:, :3, 3] = body["body_joints_world"][ok, 15]
    T = gt["cam_T_cam_world"][ok] @ T_world_head
    out = np.eye(4)
    out[:3, :3] = Rotation.from_matrix(T[:, :3, :3]).mean().as_matrix()
    out[:3, 3] = np.median(T[:, :3, 3], axis=0)
    return out


def in_view(gt, w, h):
    R = gt["cam_T_cam_world"]
    cam = np.einsum("tij,htnj->htni", R[:, :3, :3], gt["hand_joints_world"]) + R[None, :, None, :3, 3]
    uv = np.einsum("tij,htnj->htni", gt["cam_K"], cam)
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = uv[..., :2] / uv[..., 2:]
    inside = (uv[..., 0] >= 0) & (uv[..., 0] < w) & (uv[..., 1] >= 0) & (uv[..., 1] < h) & (cam[..., 2] > 0)
    return (inside.sum(axis=2) >= 11).T                                   # (T, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq", required=True)
    ap.add_argument("--cond", required=True, choices=["oracle", "oracle_sharedcal", "hawor"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--clip", default="clip_hawor_s6")
    ap.add_argument("--calib")
    args = ap.parse_args()
    gt = np.load(os.path.join(args.seq, "gt.npz"))
    body = np.load(os.path.join(args.seq, "body_gt.npz"))
    T = len(gt["frame_ids"])
    floor_y = gt_floor_y(body)
    gt_Twc = np.linalg.inv(gt["cam_T_cam_world"])

    if args.cond.startswith("oracle"):
        M = Y_UP_TO_Z_UP.copy()
        M[2, 3] = -floor_y
        Twc = gt_Twc
        wrist = np.tile(np.eye(4), (T, 2, 1, 1))
        wrist[:, :, :3, :3] = body["wrist_R_world"]
        wrist[:, :, :3, 3] = body["body_joints_world"][:, [20, 21]]
        visible = in_view(gt, 848, 480) & np.isfinite(wrist).all(axis=(2, 3))
        calib = cam_to_head_from_gt(gt, body) if args.cond == "oracle" else np.load(args.calib)
    else:
        import gravity_plane
        import gravity_tracks
        import regravity_clip
        clip = os.path.join(args.seq, args.clip)
        meta, a = clipdata.load(clip)
        r, info = gravity_tracks.estimate(os.path.join(args.seq, "video.mp4"), clip)
        if r is None:
            sys.exit("gravity fit failed: %s" % info)
        M = regravity_clip.frame_from_plane(r["up_world_fused"], r["plane_d_world"], a["cam_T_world_cam"][0])
        Twc = a["cam_T_world_cam"]
        # Floor: the true height of the first camera above the true floor (an oracle; see the docstring).
        true_height = gt_Twc[0, 1, 3] - floor_y
        M[2, 3] += true_height - (M @ Twc[0])[2, 3]
        wrist = np.tile(np.eye(4), (T, 2, 1, 1))
        ok = np.isfinite(a["hand_joints"]).all(axis=(2, 3)).T                 # (T, 2)
        for h in (0, 1):
            wrist[ok[:, h], h, :3, :3] = Rotation.from_rotvec(a["hand_global_orient"][h][ok[:, h]]).as_matrix()
            wrist[ok[:, h], h, :3, 3] = a["hand_joints"][h][ok[:, h], 0]
        visible = (a["hand_source"] >= clipdata.OBSERVED_FROM).T & ok
        calib = np.load(args.calib)

    wrist_w = M[None, None] @ np.where(np.isfinite(wrist), wrist, np.eye(4))
    wrist_w[~visible] = np.eye(4)
    os.makedirs(args.out, exist_ok=True)
    np.savez(os.path.join(args.out, "traj.npz"), T_world_cam=M[None] @ Twc, time_s=np.arange(T) / 30.0)
    np.savez(os.path.join(args.out, "wrist.npz"), wrist=wrist_w, visible=visible)
    np.save(os.path.join(args.out, "cam_to_head.npy"), calib)
    np.savez(os.path.join(args.out, "frame.npz"), M=M, cond=args.cond, clip=args.clip)
    cam_h = (M[None] @ Twc)[:, 2, 3]
    print("%s %s: %d frames, wrists visible %.0f%% / %.0f%%, camera height %.2f m" % (
        os.path.basename(args.seq.rstrip("/")), args.cond, T, 100 * visible[:, 0].mean(), 100 * visible[:, 1].mean(),
        float(np.nanmedian(cam_h))))


if __name__ == "__main__":
    main()
