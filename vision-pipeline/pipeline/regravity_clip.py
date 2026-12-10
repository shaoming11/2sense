"""Re-express a clip in a gravity-aligned world frame. Stage 1, PROPOSED.

    python regravity_clip.py --clip <in> --depth depth.npz --mano <MANO folder> --out <out>

The gravity fit (gravity_plane.py, fused estimate through the clip's own camera
path) gives an up direction and a plane. The whole clip (cameras and hands) is
moved rigidly so that:
  * up is +z and the plane is z = 0,
  * the first camera sits above the origin,
  * the first camera's viewing direction, flattened onto the plane, is +x
    (or its image-up direction if it looks straight down).
Nothing changes shape: every distance and every relative pose is kept.

The result is named "gravity_plane", not "gravity_floor": the plane is whatever
large flat surface the clip shows, and on a tabletop clip that is the table.
"""
import argparse
import copy
import os
import sys

import numpy as np
import torch
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import gravity_plane  # noqa: E402
import mano_torch  # noqa: E402


def frame_from_plane(up, d, T_world_cam0):
    """4x4 A with new = A @ old."""
    z = up / np.linalg.norm(up)
    fwd = T_world_cam0[:3, 2] - (T_world_cam0[:3, 2] @ z) * z
    if np.linalg.norm(fwd) < 0.2:                      # looking almost straight down or up
        fwd = -T_world_cam0[:3, 1] - (-T_world_cam0[:3, 1] @ z) * z
    x = fwd / np.linalg.norm(fwd)
    R = np.stack([x, np.cross(z, x), z])               # rows: new axes in old coordinates
    c0 = T_world_cam0[:3, 3]
    foot = c0 - (c0 @ z + d) * z                       # the first camera's point on the plane
    A = np.eye(4)
    A[:3, :3] = R
    A[:3, 3] = -R @ foot
    return A


def apply(a, A):
    out = {k: v.copy() for k, v in a.items()}
    R, t = A[:3, :3], A[:3, 3]
    out["cam_T_world_cam"] = A @ a["cam_T_world_cam"]
    out["hand_joints"] = a["hand_joints"] @ R.T + t
    for h in (0, 1):
        ok = np.isfinite(a["hand_transl"][h]).all(axis=1)
        if not ok.any():
            continue
        R0 = Rotation.from_rotvec(a["hand_global_orient"][h][ok]).as_matrix()
        out["hand_global_orient"][h][ok] = Rotation.from_matrix(R @ R0).as_rotvec()
        wrist = a["hand_joints"][h][ok, 0]             # MANO turns the hand about its wrist joint,
        pivot = wrist - a["hand_transl"][h][ok]        # so the translation needs the pivot taken out
        out["hand_transl"][h][ok] = wrist @ R.T + t - pivot
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--depth", required=True)
    ap.add_argument("--mano", required=True, help="used only to check the moved hands still match their joints")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    meta, a = clipdata.load(args.clip)
    dz = np.load(args.depth, allow_pickle=True)
    r = gravity_plane.estimate(dz["depth"], dz["K_half"], a["cam_T_world_cam"])
    A = frame_from_plane(r["up_world_fused"], r["plane_d_world"], a["cam_T_world_cam"][0])
    out = apply(a, A)
    worst = mano_torch.check_clip(mano_torch.load_pair(args.mano, **mano_torch.convention_for(meta)), out)
    if worst > 0.1:
        sys.exit("moved hands no longer match their joints (%.2f mm): refusing to write" % worst)
    meta = copy.deepcopy(meta)
    meta["world_frame"] = "gravity_plane"
    meta["gravity"] = {"method": "gravity_plane.py v0, fused through this clip's camera path",
                       "depth": str(dz["producer"]), "plane_inlier_share": float(r["fused_inlier_share"]),
                       "first_camera_height_m": float(out["cam_T_world_cam"][0, 2, 3]),
                       "plane_is_floor": "unknown"}
    clipdata.save(args.out, meta, out)
    errors, _ = clipdata.validate(args.out)
    for e in errors:
        print("ERROR:", e)
    print("%s: up fitted with %.0f%% inliers, first camera %.2f m above the plane, hands re-checked to %.4f mm" % (
        args.out, 100 * r["fused_inlier_share"], out["cam_T_world_cam"][0, 2, 3], worst))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
