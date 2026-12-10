"""run_clip.py's stage 5 on a pilot sequence must reproduce the measured chain exactly.

    python pipeline/tests/test_run_clip_regression.py <runner's clip folder> <the pilot sequence folder>

The runner's folder is a copy of a pilot sequence without its ground truth that run_clip.py has run
on (at least up to the stage5 step). The stage 5 inputs (its stage 6 clip and its pose file) are read
from the stage5 command recorded in the runner's manifest.json, so the test follows the runner's file
names: since 5 Dec stage 6 writes clip_hawor_m_s6g (clip_hawor_s6g with --no-masked-slam),
hands_from_boxes.py turns that into clip_s6b, and stage 5 reads clip_s6b and obj_pose_megapose_rgb.npz
and writes clip_s5. When the manifest has no stage5 command (a folder where stage5_fill.py was run by
hand), the clip is the first of S6_NAMES present.

Checks, in the order the data flows:
  1. kp2d_mediapipe.npz equals the stored one (same detector, same video). Gating.
  2. The runner's stage 6 clip against the stored clip_hawor_s6 the end-to-end number was measured
     on. Reported, not gating: since 4 Dec stage 6 adds the outline term, a fixed hand shape and
     footprint depth (rows 6.2, 6.3), may read the masked SLAM run (0b.3) and is followed by
     hands_from_boxes, so it is not meant to match.
  3. clip_s5's hands equal end_to_end.py's chain fed the runner's own stage 6 hands, poses and object
     points, with the same threshold, resting constant and in-view rule (params/stage5_oakink2.json).
     Exact; gating.
Then it scores clip_s5 and, when present, clip_final (after the motion prior and the object solve)
against the sequence's ground truth (mean joint error, camera frame). Only this test reads truth.
"""
import json
import os
import shlex
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
sys.path.insert(0, PIPE)
import clipdata  # noqa: E402
import stage5_fill  # noqa: E402
from test_stage5_equiv import chain_in_view, e2e_definitions  # noqa: E402

S6_NAMES = ("clip_s6b", "clip_hawor_m_s6g", "clip_hawor_s6g", "clip_hawor_s6")


def stage5_inputs(run):
    """(stage 6 clip, pose file) that stage 5 read, from the manifest when it recorded the command."""
    m = os.path.join(run, "manifest.json")
    if os.path.exists(m):
        for cmd in json.load(open(m)).get("steps", {}).get("stage5", {}).get("commands", []):
            a = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
            if "--clip" in a and "--poses" in a:
                return a[a.index("--clip") + 1], a[a.index("--poses") + 1]
    clip = next((c for c in S6_NAMES if os.path.exists(os.path.join(run, c, "clip.npz"))), None)
    return clip, "obj_pose_megapose_rgb.npz"


def hands_cam(clip_dir):
    _, c = clipdata.load(clip_dir)
    return np.stack([stage5_fill.to_cam(np.linalg.inv(c["cam_T_world_cam"]), c["hand_joints"][h]) for h in (0, 1)])


def main():
    run, seq = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
    ok = True

    a, b = np.load(run + "/kp2d_mediapipe.npz"), np.load(seq + "/kp2d_mediapipe.npz")
    d1 = max(np.nanmax(np.abs(np.nan_to_num(a[k]) - np.nan_to_num(b[k]))) for k in a.files if a[k].dtype.kind == "f" and k in b.files)
    print("1. kp2d against stored: max difference %.3g" % d1)
    ok &= d1 == 0

    s6_name, pose_name = stage5_inputs(run)
    assert s6_name and os.path.exists(os.path.join(run, s6_name, "clip.npz")), "no stage 6 clip in %s" % run
    m6, s6 = clipdata.load(os.path.join(run, s6_name))
    if os.path.exists(seq + "/clip_hawor_s6/clip.npz"):
        _, s6_ref = clipdata.load(seq + "/clip_hawor_s6")
        e = np.abs(s6["hand_joints"] - s6_ref["hand_joints"])
        print("2. stage 6 (%s) against stored clip_hawor_s6: median %.3g m, max %.3g m (reported only)" % (
            s6_name, np.nanmedian(e), np.nanmax(e)))

    ns = e2e_definitions(os.path.dirname(seq), "obj_pose_fp_none.npz")
    q = ns["load"](seq)
    assert q is not None, "end_to_end.load found no stored pose file in %s" % seq
    q["pts"] = np.load(run + "/obj_points.npz")["obj_points"]               # the runner's objects, not the stored ones
    q["hw"], q["seen"] = stage5_fill.hands_in_camera(s6)                    # the runner's stage 6
    q["T_est"] = stage5_fill.pad_poses(np.load(os.path.join(run, pose_name))["T_cam_obj"], q["T"])
    p = json.load(open(os.path.join(PIPE, "params", "stage5_oakink2.json")))
    view = (s6["cam_K"], m6["image_size"]) if p.get("lock_only_in_view") else (None, None)
    H_ref, _ = chain_in_view(ns, q, p["hold_threshold_m"], p["rest_wrist_cam_m"], *view)
    H_s5 = hands_cam(run + "/clip_s5")
    d3 = np.nanmax(np.abs(H_s5 - H_ref))
    print("3. clip_s5 (from %s, %s; in-view rule %s) against end_to_end.chain: max difference %.3g m" % (
        s6_name, pose_name, "on" if view[0] is not None else "off", d3))
    ok &= bool(d3 < 1e-9)

    for name in ("clip_s5", "clip_final"):
        if os.path.exists(os.path.join(run, name, "clip.npz")):
            H = H_s5 if name == "clip_s5" else hands_cam(os.path.join(run, name))
            e = np.linalg.norm(H - q["hg"], axis=3).mean(2)[q["hg_ok"]] * 1000
            print("   score %s (truth read here only): mean joint error %.0f mm over %d hand-frames" % (name, np.nanmean(e), np.isfinite(e).sum()))
    print("PASS" if ok else "FAIL: the runner does not reproduce the measured chain")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
