"""Stage 5 on a clip with no ground truth: fill the frames where a hand is not observed. PROPOSED.

    python stage5_fill.py --clip <stage 6 clip> --poses <object pose npz> --points <object points npz>
                          --params params/stage5.json --out <clip out>

The same rule as the measured end-to-end chain (pipeline/end_to_end.py, `departures` and `chain`
with no swaps; spec rows 5.1 to 5.3), written so it reads nothing but its inputs:

  * For a hand on an unseen frame t, take the last observed frame t0.
  * Slide that hand along its viewing ray (scales 0.6 to 1.6) to the nearest visible object; the
    nearest distance after the slide is `dsnap`.
  * If dsnap <= hold_threshold_m and the object has a pose on frame t, the slid hand is carried with
    the object ("grasp lock", source code INFILLED, label 1).
  * With lock_only_in_view (params), the lock is kept only when the carried hand projects inside the
    image on frame t (any joint in front of the camera and inside the image, the clip's cam_K and
    image_size): a hand hidden in view, not one that has left it. Added 5 Dec after sweep 1: with
    true object poses, locked frames out of view were 760 to 1,010 mm off, because on the OakInk2
    pilot clips a hand that leaves the image is empty.
  * Otherwise the wrist goes to the resting constant (camera frame) with the last observed hand's
    shape, or the next observed one if there is none before (label 2).

The constants and the switch come from --params, which records where they were fitted. Nothing here reads gt.npz.

Inputs
  --clip     a clip (pipeline/clipdata.py): hand_joints in its world, hand_source, cam_T_world_cam
  --poses    npz with T_cam_obj (N, T', 4, 4), NaN where no pose (run_pose.py / megapose layout);
             T' may be shorter than the clip, the rest counts as no pose
  --points   npz with obj_points (N, P, 3): points on each object's surface, object frame, metres
             (obj_gt.npz's field, or written from the meshes by run_clip.py)
Output: the clip with hand_joints replaced on filled frames and hand_source = INFILLED there, plus
stage5_labels.npz: label (2, T) 0 observed, 1 lock, 2 constant; object (2, T) the object locked to,
-1 otherwise. The MANO parameter fields are left out of this clip (absent, per clipdata's rules): a
filled hand is the last observed hand slid and scaled along its viewing ray, which a MANO hand of
fixed shape cannot represent. The observed frames' MANO parameters are in the input clip.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from fill_baselines import neighbours  # noqa: E402

SCALES = np.exp(np.linspace(np.log(0.6), np.log(1.6), 50))


def to_cam(T, p):
    return np.einsum("tij,tnj->tni", T[:, :3, :3], p) + T[:, None, :3, 3]


def obj_cam(T_co, pts):
    return pts @ T_co[:3, :3].T + T_co[:3, 3]


def snap(hand, P):
    """Nearest distance from the hand, slid along its viewing ray, to the points P; and the scale used."""
    d = np.linalg.norm((hand[None] * SCALES[:, None, None])[:, :, None] - P[None, None, ::4], axis=3).min((1, 2))
    k = int(d.argmin())
    return float(d[k]), float(SCALES[k])


def hands_in_camera(a):
    """(2, T, 21, 3) hands in the camera frame, and the observed mask (2, T)."""
    T_cw = np.linalg.inv(a["cam_T_world_cam"])
    hw = np.stack([to_cam(T_cw, np.nan_to_num(a["hand_joints"][h])) for h in (0, 1)])
    seen = (a["hand_source"] >= clipdata.OBSERVED_FROM) & np.isfinite(a["hand_joints"]).all((2, 3))
    return hw, seen


def in_view(J, K, size):
    """Whether a hand (..., 21, 3), camera frame, has any joint in front of the camera and inside the image."""
    z = J[..., 2]
    uv = J @ np.asarray(K).T
    uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-9, 1e-9, uv[..., 2:])
    W, Hh = size
    return ((z > 0) & (uv[..., 0] >= 0) & (uv[..., 0] < W) & (uv[..., 1] >= 0) & (uv[..., 1] < Hh)).any(-1)


def pad_poses(T_cam_obj, T):
    To = np.full((T_cam_obj.shape[0], T, 4, 4), np.nan)
    n = min(T, T_cam_obj.shape[1])
    To[:, :n] = T_cam_obj[:, :n]
    return To


def departures(hw, seen, To, pts):
    """Per hand and unseen frame: (h, t, t0, object, dsnap, scale). Object -1 = none in view."""
    ok = np.isfinite(To).all((2, 3))
    out = []
    for h in (0, 1):
        last, _ = neighbours(seen[h])
        cache = {}
        for t in np.where(~seen[h])[0]:
            t0 = int(last[t])
            if t0 < 0:
                out.append((h, int(t), -1, -1, np.inf, 1.0))
                continue
            if t0 not in cache:
                sn = {o: snap(hw[h, t0], obj_cam(To[o, t0], pts[o])) for o in np.where(ok[:, t0])[0]}
                o = min(sn, key=lambda k: sn[k][0]) if sn else -1
                cache[t0] = (o, sn[o][0], sn[o][1]) if o >= 0 else (-1, np.inf, 1.0)
            out.append((h, int(t), t0) + cache[t0])
    return out


def fill(hw, seen, To, deps, thr, rest, view=None):
    """Hands in the camera frame (2, T, 21, 3), label (2, T), locked object (2, T), and the number of
    locks refused because the carried hand was out of view. view = (K, (width, height)) turns the
    in-view rule on; None leaves it off (the measured chain's rule)."""
    ok = np.isfinite(To).all((2, 3))
    H = hw.copy()
    lab = np.zeros(seen.shape, int)
    obj = np.full(seen.shape, -1)
    refused = 0
    for h, t, t0, o, ds, sc in deps:
        carried = None
        if o >= 0 and ds <= thr and ok[o, t]:
            M = To[o, t] @ np.linalg.inv(To[o, t0])
            carried = (hw[h, t0] * sc) @ M[:3, :3].T + M[:3, 3]
            if view is not None and not in_view(carried, *view):
                carried, refused = None, refused + 1
        if carried is not None:
            H[h, t] = carried
            lab[h, t] = 1
            obj[h, t] = o
        else:
            if t0 >= 0:
                shape = hw[h, t0] - hw[h, t0, 0]
            else:
                later = np.where(seen[h, t:])[0]
                shape = hw[h, t + later[0]] - hw[h, t + later[0], 0] if len(later) else np.zeros((21, 3))
            H[h, t] = np.asarray(rest[h]) + shape
            lab[h, t] = 2
    return H, lab, obj, refused


def run(clip_in, poses, points, params, clip_out):
    meta, a = clipdata.load(clip_in)
    hw, seen = hands_in_camera(a)
    T = hw.shape[1]
    To = pad_poses(np.load(poses)["T_cam_obj"], T)
    pts = np.load(points, allow_pickle=True)["obj_points"]
    zs = np.load(poses, allow_pickle=True)                     # a point is drawn as pose @ (mesh_scale * point): the mask fit's size
    if "mesh_scale" in zs.files:
        pts = np.stack([np.asarray(pts[i], float) * float(zs["mesh_scale"][i]) if i < len(zs["mesh_scale"]) else np.asarray(pts[i], float) for i in range(len(pts))])
    with open(params) as f:
        p = json.load(f)
    deps = departures(hw, seen, To, pts)
    view = None
    if p.get("lock_only_in_view", False):
        if "cam_K" not in a:
            sys.exit("lock_only_in_view needs cam_K in the clip")
        view = (a["cam_K"], tuple(meta["image_size"]))
    H, lab, obj, refused = fill(hw, seen, To, deps, p["hold_threshold_m"], p["rest_wrist_cam_m"], view)

    filled = lab > 0
    Hw = np.stack([to_cam(a["cam_T_world_cam"], H[h]) for h in (0, 1)])
    out = dict(a)
    out["hand_joints"] = np.where(filled[..., None, None], Hw, a["hand_joints"])
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k != "hand_joints":
            out.pop(k, None)
    src = a["hand_source"].copy()
    src[filled] = clipdata.SOURCE_INFILLED
    out["hand_source"] = src.astype(a["hand_source"].dtype)
    if "hand_observed" in out:
        out["hand_observed"] = out["hand_source"] >= clipdata.OBSERVED_FROM
    meta = dict(meta)
    meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in out}
    meta["fields"]["hand_joints"] = {"stage": 5, "producer": "stage5_fill.py",
                                     "status": "estimated; unseen frames filled by grasp lock or resting constant",
                                     "params": os.path.basename(params), "params_source": p.get("source", ""),
                                     "lock_only_in_view": view is not None}
    clipdata.save(clip_out, meta, out)
    np.savez_compressed(os.path.join(clip_out, "stage5_labels.npz"), label=lab, object=obj)
    n = seen.size
    print("stage 5: observed %.1f%%, lock %.1f%%, constant %.1f%% of hand-frames; in-view rule %s, %d locks refused out of view" % (
        100 * (lab == 0).sum() / n, 100 * (lab == 1).sum() / n, 100 * (lab == 2).sum() / n, "on" if view is not None else "off", refused))
    return H, lab, obj


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--poses", required=True)
    ap.add_argument("--points", required=True)
    ap.add_argument("--params", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    run(args.clip, args.poses, args.points, args.params, args.out)
