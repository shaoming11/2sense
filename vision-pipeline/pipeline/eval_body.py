"""Score a body candidate's joints against body ground truth. Numpy only.

    python eval_body.py --work <folder of sequences> --body <folder of results> --cond hawor [--only ...]

<work>/<seq>/ holds gt.npz and body_gt.npz; <body>/<seq>/<cond>/ holds frame.npz (from
body_inputs.py) and joints.npz (from the candidate). For conditions that used a clip's
camera path, <work>/<seq>/<clip>/ is read for that path.

Everything is compared in the CAMERA frame: the candidate's joints are taken back to the
source world, then into the camera the candidate was given; the ground truth goes into
the true camera. No alignment is fitted, so an error is an error in where the arm is
relative to the headset, which is what the overlay and the fill need.

Rows are mean errors in mm for: head, shoulders, elbows, wrists; elbows and wrists are
also split by whether that side's wrist was given to the candidate on that frame.

Baseline ("fixed pose"): each joint at its median camera-frame position over ONE
reference sequence, used for every frame of every other sequence. A body model that
does not beat a fixed arm has learned nothing from the inputs.

Baseline ("resting pose"), for frames where a wrist was not given: that side's median
camera-frame position over the not-given frames of every OTHER recording. The fixed
pose comes from frames where the hands are mostly at the table, so it is the wrong
constant for an arm that has left view; this one is the right constant.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

GROUPS = {"head": [15], "shoulders": [16, 17], "elbows": [18, 19], "wrists": [20, 21]}
REFERENCE = "scene_03__A004_da60be61"


def to_cam(T_cam_world, pts):
    return np.einsum("tij,tnj->tni", T_cam_world[:, :3, :3], pts) + T_cam_world[:, None, :3, 3]


def gt_cam(seq_dir):
    gt = np.load(os.path.join(seq_dir, "gt.npz"))
    body = np.load(os.path.join(seq_dir, "body_gt.npz"))
    return to_cam(gt["cam_T_cam_world"], body["body_joints_world"].astype(np.float64))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--body", required=True)
    ap.add_argument("--cond", required=True)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--reference", default=REFERENCE, help="sequence the fixed pose is taken from")
    ap.add_argument("--fill_clips", nargs="*", default=[],
                    help="clip folder names whose wrist joint is scored on the frames where the wrist was not given")
    args = ap.parse_args()

    fixed = np.nanmedian(gt_cam(os.path.join(args.work, args.reference)), axis=0)        # (22, 3)
    tot = {}
    per_seq = {}
    stash = {}
    for d in sorted(glob.glob(os.path.join(args.body, "*", args.cond, "joints.npz"))):
        name = os.path.basename(os.path.dirname(os.path.dirname(d)))
        if args.only and name not in args.only:
            continue
        seq_dir = os.path.join(args.work, name)
        fr = np.load(os.path.join(os.path.dirname(d), "frame.npz"))
        res = np.load(d, allow_pickle=True)
        wr = np.load(os.path.join(os.path.dirname(d), "wrist.npz"))
        gt = np.load(os.path.join(seq_dir, "gt.npz"))
        if str(fr["cond"]).startswith("oracle"):
            T_cam_src = gt["cam_T_cam_world"]
        else:
            T_cam_src = np.linalg.inv(clipdata.load(os.path.join(seq_dir, str(fr["clip"])))[1]["cam_T_world_cam"])
        Minv = np.linalg.inv(fr["M"])
        pred = to_cam(T_cam_src, res["joints"].astype(np.float64) @ Minv[:3, :3].T + Minv[:3, 3])
        g = gt_cam(seq_dir)
        valid = res["frame_valid"] & np.isfinite(g).all(axis=(1, 2))
        err = np.linalg.norm(pred - g, axis=2) * 1000                                 # (T, 22)
        base = np.linalg.norm(fixed[None] - g, axis=2) * 1000
        vis = wr["visible"]                                                            # (T, 2)
        row = {}
        for gname, idx in GROUPS.items():
            row[gname] = err[valid][:, idx]
            row[gname + " | fixed pose"] = base[valid][:, idx]
        for gname in ("elbows", "wrists"):
            idx = GROUPS[gname]
            e = err[:, idx]
            row[gname + ", wrist given"] = e[valid[:, None] & vis]
            row[gname + ", wrist not given"] = e[valid[:, None] & ~vis]
            row[gname + ", wrist not given | fixed pose"] = base[:, idx][valid[:, None] & ~vis]
        for fc in args.fill_clips:
            if not os.path.exists(os.path.join(seq_dir, fc, "clip.npz")):
                continue
            _, fa = clipdata.load(os.path.join(seq_dir, fc))
            fT = np.linalg.inv(fa["cam_T_world_cam"])
            fw = to_cam(fT, np.stack([fa["hand_joints"][0][:, 0], fa["hand_joints"][1][:, 0]], axis=1))
            fe = np.linalg.norm(fw - g[:, [20, 21]], axis=2) * 1000
            m = valid[:, None] & ~vis & np.isfinite(fe)
            row["wrists, wrist not given | " + fc] = fe[m]
            row["wrists, wrist not given | candidate, same frames as " + fc] = err[:, [20, 21]][m]
        stash[name] = (g, vis, valid, err)
        per_seq[name] = {k: float(np.mean(v)) if np.size(v) else None for k, v in row.items()}
        for k, v in row.items():
            tot.setdefault(k, []).append(np.ravel(v))
    if not tot:
        sys.exit("no results for condition %s" % args.cond)
    # "Resting pose": where an unseen arm usually is. Per side, the median ground-truth position in
    # the camera frame over frames where that wrist was not given, taken from every OTHER recording.
    for name, (g, vis, valid, err) in stash.items():
        for gname, idx in (("elbows", [18, 19]), ("wrists", [20, 21])):
            for side in (0, 1):
                pool = [og[ovalid & ~ovis[:, side], idx[side]] for other, (og, ovis, ovalid, _) in stash.items() if other != name]
                pool = np.concatenate(pool) if pool else np.zeros((0, 3))
                m = valid & ~vis[:, side]
                if len(pool) == 0 or not m.any():
                    continue
                rest = np.median(pool, axis=0)
                tot.setdefault(gname + ", wrist not given | resting pose", []).append(
                    np.linalg.norm(g[m, idx[side]] - rest, axis=1) * 1000)
    print("%s, %d sequences" % (args.cond, len(per_seq)))
    summary = {}
    for k, v in tot.items():
        v = np.concatenate(v)
        summary[k] = {"mean_mm": float(v.mean()) if len(v) else None, "median_mm": float(np.median(v)) if len(v) else None,
                      "n": int(len(v))}
        if len(v):
            print("  %-36s mean %6.0f mm   median %6.0f   (n=%d)" % (k, v.mean(), np.median(v), len(v)))
    if args.out:
        with open(args.out, "w") as f:
            json.dump({"cond": args.cond, "pooled": summary, "sequences": per_seq}, f, indent=1)


if __name__ == "__main__":
    main()
