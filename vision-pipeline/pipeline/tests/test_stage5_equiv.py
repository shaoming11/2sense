"""stage5_fill.py must give the same hands as the measured end-to-end chain (end_to_end.py, no swaps).

    python pipeline/tests/test_stage5_equiv.py <work root with OakInk2 pilot sequences> [pose file]

For each sequence: load it through end_to_end.py's own `load` (which reads ground truth, as the
evaluation does), run end_to_end's `chain` with a threshold and a resting constant, then run
stage5_fill on the same clip, poses and object points with the same two numbers, and compare the
hands. Each sequence is run twice: with the measured chain's rule, and with lock_only_in_view (5 Dec),
whose reference is the chain's output with every lock whose carried hand is out of view replaced by
the chain's resting-constant fill (the in-view test written here, apart from stage5_fill's).
end_to_end.py runs its whole evaluation at import, so only its definitions are executed here
(everything above the line that builds its sequence list).
"""
import glob
import os
import sys
import json
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
sys.path.insert(0, PIPE)
sys.path.insert(0, os.path.join(PIPE, "analysis"))
import clipdata  # noqa: E402
import stage5_fill  # noqa: E402


def e2e_definitions(work, pose):
    src = open(os.path.join(PIPE, "end_to_end.py")).read()
    cut = src.index("\nS = [q for q in")
    argv, sys.argv = sys.argv, ["end_to_end.py", pose, work]
    cwd = os.getcwd()
    os.chdir(os.path.dirname(PIPE))         # end_to_end.py adds 'pipeline' to its path relative to vision-pipeline/
    ns = {"__name__": "e2e_defs"}
    try:
        exec(compile(src[:cut], "end_to_end.py", "exec"), ns)
    finally:
        sys.argv = argv
        os.chdir(cwd)
    return ns


def chain_in_view(ns, q, thr, rest, K=None, size=None):
    """end_to_end.chain, then (K given) each lock whose carried hand has no joint in front of the camera
    and inside the image is replaced by the resting-constant fill. The reference for lock_only_in_view."""
    H, lab = ns["chain"](q, set(), thr, rest)
    if K is None:
        return H, lab
    Hc, labc = ns["chain"](q, set(), -1.0, rest)            # threshold below any distance: every unseen frame takes the constant
    p = np.einsum("ij,htnj->htni", np.asarray(K), H)
    u, v, z = p[..., 0] / p[..., 2], p[..., 1] / p[..., 2], H[..., 2]
    vis = ((z > 0) & (u >= 0) & (u < size[0]) & (v >= 0) & (v < size[1])).any(2)
    refuse = (lab == 1) & ~vis
    return np.where(refuse[..., None, None], Hc, H), np.where(refuse, labc, lab)


def main():
    work = sys.argv[1]
    pose = sys.argv[2] if len(sys.argv) > 2 else "obj_pose_fp_none.npz"
    ns = e2e_definitions(work, pose)
    seqs = [d.rstrip("/") for d in sorted(glob.glob(work + "/*__*/")) if os.path.exists(d + ns["CLIP"]) and os.path.exists(d + pose)]
    seqs = [d for d in seqs if os.path.basename(d) != ns["REF"]][:4]
    assert seqs, "no sequences with %s and %s under %s" % (ns["CLIP"], pose, work)
    rng = np.random.default_rng(0)
    worst = 0.0
    refused = 0
    for d in seqs:
        q = ns["load"](d)
        rest = [rng.normal([0, 0.3, 0.4], 0.05) for _ in (0, 1)]
        meta, a = clipdata.load(os.path.join(d, ns["CLIP"]))
        for gate in (False, True):
            K, size = (a["cam_K"], meta["image_size"]) if gate else (None, None)
            thr = 0.3 if gate else 0.02                     # a loose threshold so that some locks carry the hand out of view
            H_ref, lab_ref = chain_in_view(ns, q, thr, rest, K, size)
            with tempfile.TemporaryDirectory() as tmp:
                pts = os.path.join(tmp, "pts.npz")
                np.savez(pts, obj_points=q["pts"])
                par = os.path.join(tmp, "p.json")
                json.dump({"hold_threshold_m": thr, "rest_wrist_cam_m": [list(r) for r in rest], "lock_only_in_view": gate,
                           "source": "test"}, open(par, "w"))
                H, lab, _ = stage5_fill.run(os.path.join(d, ns["CLIP"]), os.path.join(d, pose), pts, par, os.path.join(tmp, "out"))
            assert (lab == lab_ref).all(), "%s: labels differ on %d hand-frames" % (d, (lab != lab_ref).sum())
            diff = np.nanmax(np.abs(H - H_ref))
            worst = max(worst, diff)
            if gate:
                refused += int(((ns["chain"](q, set(), thr, rest)[1] == 1) & (lab_ref != 1)).sum())
            print("%s, in-view rule %s, threshold %.2f m: labels identical (lock %d, constant %d), max joint difference %.2e m" % (
                os.path.basename(d), "on " if gate else "off", thr, (lab == 1).sum(), (lab == 2).sum(), diff))
    assert worst < 1e-9, worst
    assert refused > 0, "no lock was out of view: the in-view rule was not exercised"
    print("in-view rule refused %d locks over the sequences" % refused)
    print("PASS: stage5_fill matches end_to_end.chain on %d sequences" % len(seqs))


if __name__ == "__main__":
    main()
