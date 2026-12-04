"""stage5_fill.py must give the same hands as the measured end-to-end chain (end_to_end.py, no swaps).

    python pipeline/tests/test_stage5_equiv.py <work root with OakInk2 pilot sequences> [pose file]

For each sequence: load it through end_to_end.py's own `load` (which reads ground truth, as the
evaluation does), run end_to_end's `chain` with a threshold and a resting constant, then run
stage5_fill on the same clip, poses and object points with the same two numbers, and compare the
hands. end_to_end.py runs its whole evaluation at import, so only its definitions are executed here
(everything above the line that builds its sequence list).
"""
import glob
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
sys.path.insert(0, PIPE)
sys.path.insert(0, os.path.join(PIPE, "analysis"))
import stage5_fill  # noqa: E402


def e2e_definitions(work, pose):
    src = open(os.path.join(PIPE, "end_to_end.py")).read()
    cut = src.index("\nS = [q for q in")
    argv, sys.argv = sys.argv, ["end_to_end.py", pose, work]
    cwd = os.getcwd()
    os.chdir(os.path.dirname(PIPE))         # end_to_end.py adds 'pipeline' to its path relative to xray-rebuild/
    ns = {"__name__": "e2e_defs"}
    try:
        exec(compile(src[:cut], "end_to_end.py", "exec"), ns)
    finally:
        sys.argv = argv
        os.chdir(cwd)
    return ns


def main():
    work = sys.argv[1]
    pose = sys.argv[2] if len(sys.argv) > 2 else "obj_pose_fp_none.npz"
    ns = e2e_definitions(work, pose)
    seqs = [d.rstrip("/") for d in sorted(glob.glob(work + "/*__*/")) if os.path.exists(d + ns["CLIP"]) and os.path.exists(d + pose)]
    seqs = [d for d in seqs if os.path.basename(d) != ns["REF"]][:4]
    assert seqs, "no sequences with %s and %s under %s" % (ns["CLIP"], pose, work)
    rng = np.random.default_rng(0)
    worst = 0.0
    for d in seqs:
        q = ns["load"](d)
        thr = 0.02
        rest = [rng.normal([0, 0.3, 0.4], 0.05) for _ in (0, 1)]
        H_ref, lab_ref = ns["chain"](q, set(), thr, rest)
        with tempfile.TemporaryDirectory() as tmp:
            import json
            pts = os.path.join(tmp, "pts.npz")
            np.savez(pts, obj_points=q["pts"])
            par = os.path.join(tmp, "p.json")
            json.dump({"hold_threshold_m": thr, "rest_wrist_cam_m": [list(r) for r in rest], "source": "test"}, open(par, "w"))
            H, lab, _ = stage5_fill.run(os.path.join(d, ns["CLIP"]), os.path.join(d, pose), pts, par, os.path.join(tmp, "out"))
        assert (lab == lab_ref).all(), "%s: labels differ on %d hand-frames" % (d, (lab != lab_ref).sum())
        diff = np.nanmax(np.abs(H - H_ref))
        worst = max(worst, diff)
        print("%s: labels identical (lock %d, constant %d), max joint difference %.2e m" % (
            os.path.basename(d), (lab == 1).sum(), (lab == 2).sum(), diff))
    assert worst < 1e-9, worst
    print("PASS: stage5_fill matches end_to_end.chain on %d sequences" % len(seqs))


if __name__ == "__main__":
    main()
