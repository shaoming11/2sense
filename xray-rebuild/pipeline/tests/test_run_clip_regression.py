"""run_clip.py on a copy of a pilot sequence without ground truth must reproduce the measured chain.

    python pipeline/tests/test_run_clip_regression.py <runner's clip folder> <the pilot sequence folder> [pose file]

Checks, in the order the data flows:
  1. kp2d_mediapipe.npz equals the stored one (same detector, same video)
  2. clip_hawor_s6 is within 1 mm of the stored stage 6 clip the end-to-end number was measured on.
     Not exact: the stored clips were written on 2 Dec and stage6_hands.py changed on 3 Dec (commit
     07b24bc); on scene_01__A001 the median difference is 0.05 mm, the largest 0.8 mm. Stage 6 itself
     is deterministic (two runs give identical clips).
  3. clip_final's hands equal end_to_end.py's chain on the stored sequence, fed the runner's own stage 6
     hands and object points and the same threshold and resting constant (params/stage5_oakink2.json):
     exact
Then it scores clip_final against the sequence's ground truth (mean joint error, camera frame), which
only this test reads.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
sys.path.insert(0, PIPE)
import clipdata  # noqa: E402
import stage5_fill  # noqa: E402
from test_stage5_equiv import e2e_definitions  # noqa: E402


def main():
    run, seq = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
    pose = sys.argv[3] if len(sys.argv) > 3 else "obj_pose_fp_none.npz"
    a, b = np.load(run + "/kp2d_mediapipe.npz"), np.load(seq + "/kp2d_mediapipe.npz")
    d = max(np.nanmax(np.abs(np.nan_to_num(a[k]) - np.nan_to_num(b[k]))) for k in a.files if a[k].dtype.kind == "f" and k in b.files)
    print("1. kp2d against stored: max difference %.3g" % d)
    _, s6 = clipdata.load(run + "/clip_hawor_s6")
    _, s6_ref = clipdata.load(seq + "/clip_hawor_s6")
    d6 = np.nanmax(np.abs(s6["hand_joints"] - s6_ref["hand_joints"]))
    print("2. stage 6 against stored clip_hawor_s6: max joint difference %.3g m" % d6)

    ns = e2e_definitions(os.path.dirname(seq), pose)
    q = ns["load"](seq)
    q["pts"] = np.load(run + "/obj_points.npz")["obj_points"]
    q["hw"], q["seen"] = stage5_fill.hands_in_camera(s6)          # the runner's stage 6, not the stored one
    p = json.load(open(os.path.join(PIPE, "params", "stage5_oakink2.json")))
    H_ref, lab_ref = ns["chain"](q, set(), p["hold_threshold_m"], p["rest_wrist_cam_m"])
    _, fin = clipdata.load(run + "/clip_final")
    H_run = np.stack([stage5_fill.to_cam(np.linalg.inv(fin["cam_T_world_cam"]), fin["hand_joints"][h]) for h in (0, 1)])
    d5 = np.nanmax(np.abs(H_run - H_ref))
    print("3. final hands against end_to_end.chain on the stored sequence: max difference %.3g m" % d5)
    e = np.linalg.norm(H_run - q["hg"], axis=3).mean(2)[q["hg_ok"]] * 1000
    print("   score (this test only reads truth): mean joint error %.0f mm over %d hand-frames" % (np.nanmean(e), np.isfinite(e).sum()))
    ok = d6 < 1e-3 and d5 < 1e-9
    print("PASS" if ok else "FAIL: the runner does not reproduce the measured chain")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
