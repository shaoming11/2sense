"""Score hand-joint predictions on DexYCB, with our metric code AND the authors' toolkit.

Run in the eval environment on the box (box/datasets/dexycb/setup_eval_env.sh):

    python score.py --index .../s0_test_index.npz --pred .../pred.npz --root ~/xray/datasets/dexycb \
        --toolkit ~/xray/src/dex-ycb-toolkit --out .../scores

What it does:
  1. Occlusion ratio per frame, using the function in HaWoR's fork of the toolkit
     (`calculate_occlusion_ratio`), unchanged. Only the loop around it is ours:
     theirs is single-process, this one uses a process pool.
  2. Our metrics (pipeline/metrics.py) for all frames and the two occlusion bins.
  3. If the index is the full split: writes the toolkit's annotation file and
     result file in its own formats, runs its evaluator, and requires its
     PA-MPJPE and AUC to match ours on the same predictions.
  4. Compares with the published row and the tolerance fixed in the project doc.
"""
import argparse
import json
import os
import pickle
import re
import sys
from multiprocessing import Pool

import numpy as np

# One thread per process: the pool below already uses every core, and letting each
# worker's BLAS start 30 threads of its own slows everything down.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "pipeline"))
import metrics  # noqa: E402

# HaWoR, arXiv 2501.02973 v1, Table 1, its own row. (PA-MPJPE mm, AUC x100)
PUBLISHED = {"all": (4.76, 90.5), "occ_50_75": (5.03, 89.9), "occ_75_100": (5.07, 89.9)}
TOL_MM, TOL_AUC = 0.25, 0.5
# The toolkit's own conditions: occ > low and occ <= high.
BINS = {"all": (-1.0, 2.0), "occ_50_75": (0.50, 0.75), "occ_75_100": (0.75, 1.00)}

YCB_CLASSES = {1: '002_master_chef_can', 2: '003_cracker_box', 3: '004_sugar_box', 4: '005_tomato_soup_can',
               5: '006_mustard_bottle', 6: '007_tuna_fish_can', 7: '008_pudding_box', 8: '009_gelatin_box',
               9: '010_potted_meat_can', 10: '011_banana', 11: '019_pitcher_base', 12: '021_bleach_cleanser',
               13: '024_bowl', 14: '025_mug', 15: '035_power_drill', 16: '036_wood_block', 17: '037_scissors',
               18: '040_large_marker', 19: '051_large_clamp', 20: '052_extra_large_clamp', 21: '061_foam_brick'}

_G = {}


def _init(root, toolkit):
    # If this raises, multiprocessing restarts the worker forever and the run hangs
    # silently. main() calls it once in the parent first, so a failure is visible.
    import trimesh
    sys.path.insert(0, toolkit)
    from dex_ycb_toolkit.hpe_eval import calculate_occlusion_ratio
    _G["occ"] = calculate_occlusion_ratio
    _G["root"] = root
    _G["mesh"] = {k: np.array(trimesh.load(os.path.join(root, "models", v, "textured_simple.obj")).vertices)
                  for k, v in YCB_CLASSES.items()}


def _occ_one(job):
    color_file, grasp_id, grasp_ind, K, joint_3d = job
    label = np.load(os.path.join(_G["root"], color_file.replace("color_", "labels_").replace(".jpg", ".npz")))
    pose = label["pose_y"][grasp_ind]
    verts = (pose[:, :3] @ _G["mesh"][int(grasp_id)].T + pose[:, 3:]).T      # as in _generate_anno_file
    return _G["occ"](joint_3d.astype(np.float64), verts, K)[0]


def occlusion_ratios(idx, rows, root, toolkit, workers, cache):
    if os.path.exists(cache):
        occ = np.load(cache)
        if len(occ) == len(rows):
            return occ
    fx, fy, ppx, ppy = idx["fx"], idx["fy"], idx["ppx"], idx["ppy"]
    color, gid, gind, j3d = idx["color_file"], idx["ycb_grasp_id"], idx["ycb_grasp_ind"], idx["joint_3d"]
    jobs = []
    for i in rows:
        K = np.array([[fx[i], 0, ppx[i]], [0, fy[i], ppy[i]], [0, 0, 1]], dtype=np.float64)
        jobs.append((str(color[i]), int(gid[i]), int(gind[i]), K, j3d[i]))
    _init(root, toolkit)          # fail here, loudly, not inside the pool
    with Pool(workers, initializer=_init, initargs=(root, toolkit)) as pool:
        occ = np.array(pool.map(_occ_one, jobs, chunksize=64))
    np.save(cache, occ)
    return occ


def run_toolkit(toolkit, root, name, rows, gt_mm, pred_mm, occ, out):
    """Their evaluator on the same predictions. Returns {bin: (pa_mpjpe, pa_auc, rr_mpjpe)}."""
    os.environ["DEX_YCB_DIR"] = root
    sys.path.insert(0, toolkit)
    from dex_ycb_toolkit.hpe_eval import HPEEvaluator
    anno_file = os.path.join(toolkit, "results", "anno_hpe_%s.pkl" % name)
    with open(anno_file, "wb") as f:      # their format; their occlusion function made the ratios
        pickle.dump({"joint_3d": {int(i): gt_mm[k] for k, i in enumerate(rows)},
                     "occ_ratio": {int(i): float(occ[k]) for k, i in enumerate(rows)}}, f)
    res_file = os.path.join(out, "hawor_%s.txt" % name)
    with open(res_file, "w") as f:
        for k, i in enumerate(rows):
            f.write("%d %s \n" % (i, " ".join("%.6f" % v for v in pred_mm[k].ravel())))
    ev = HPEEvaluator(name)
    assert len(ev._dataset) > max(rows), "toolkit dataset is smaller than the index"
    for k in (0, len(rows) // 2, len(rows) - 1):          # the ids must mean the same frame in both
        assert ev._dataset[int(rows[k])]["color_file"].endswith(str(_IDX["color_file"][rows[k]])), "id mismatch"
    ev.evaluate(res_file, out_dir=out)
    log = open(os.path.join(out, "hpe_eval_%s_hawor_%s.log" % (name, name))).read()
    pa = re.findall(r"\|\s*procrustes\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|", log)[-3:]
    rr = re.findall(r"\|\s*root-relative\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|", log)[-3:]
    return {b: (float(pa[j][0]), float(pa[j][1]), float(rr[j][0])) for j, b in enumerate(BINS)}


_IDX = None


def main():
    global _IDX
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--toolkit", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--occ_cache", default="", help="reuse occlusion ratios computed by an earlier run")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    # Read every array once: indexing the npz object decompresses the whole array per access.
    with np.load(args.index, allow_pickle=False) as z:
        idx = _IDX = {k: z[k] for k in z.files}
    with np.load(args.pred) as z:
        pred = {k: z[k] for k in z.files}
    partial = bool(idx["partial"]) or not bool(pred["in_scope"].all())
    labelled = idx["valid"] & pred["in_scope"]
    has_pred = np.isfinite(pred["joints_mm"]).all(axis=(1, 2))
    # Every frame that was given a box must have a prediction. Frames with a label
    # but no box (hand outside this camera's image) have none, by the protocol.
    if (labelled & pred["predictable"] & ~has_pred).any():
        sys.exit("a frame with a box has no prediction: coverage is not 100%")
    rows = np.where(labelled & has_pred)[0]
    no_box = int((labelled & ~has_pred).sum())
    gt_mm = idx["joint_3d"][rows].astype(np.float64) * 1000.0
    pred_mm = pred["joints_mm"][rows].astype(np.float64)
    side = idx["mano_side"][rows]
    print("%d labelled frames; %d scored (every frame that has a prediction); %d have no prediction "
          "and are not scored. Scored: left %d, right %d%s" % (
              int(labelled.sum()), len(rows), no_box, int((side == 0).sum()), int((side == 1).sum()),
              "; PARTIAL split" if partial else ""))

    # Computed (and cached) for every labelled frame, as the toolkit's own annotation
    # pass does, then cut down to the frames that are scored.
    lab_rows = np.where(labelled)[0]
    occ_lab = occlusion_ratios(idx, lab_rows, args.root, args.toolkit, args.workers,
                               args.occ_cache or os.path.join(args.out, "occ_ratio.npy"))
    occ = occ_lab[np.searchsorted(lab_rows, rows)]

    ours = {}
    for b, (lo, hi) in BINS.items():
        m = (occ > lo) & (occ <= hi)
        ours[b] = metrics.hand_joint_scores(gt_mm[m], pred_mm[m])
    for name, m in (("left", side == 0), ("right", side == 1)):
        ours[name] = metrics.hand_joint_scores(gt_mm[m], pred_mm[m])

    theirs = None
    if not partial:
        theirs = run_toolkit(args.toolkit, args.root, "s0_test", rows, gt_mm, pred_mm, occ, args.out)

    print("\n%-11s %7s | %-17s %-17s %-9s | %-9s %-9s | %s" % (
        "frames", "n", "PA-MPJPE mm", "AUC x100", "RR-MPJPE", "published", "", "within tolerance"))
    ok_all, agree = True, True
    for b in ("all", "occ_50_75", "occ_75_100", "left", "right"):
        o = ours[b]
        if o["frames"] == 0:
            print("%-11s %7d" % (b, 0))
            continue
        line = "%-11s %7d | ours %6.3f (strict %6.3f) | ours %6.2f | %7.2f" % (
            b, o["frames"], o["pa_mpjpe"], o["pa_mpjpe_no_reflection"], 100 * o["pa_auc"], o["rr_mpjpe"])
        if theirs and b in theirs:
            t = theirs[b]
            line += " | toolkit PA %6.3f AUC %6.2f RR %6.2f" % (t[0], 100 * t[1], t[2])
            if abs(t[0] - o["pa_mpjpe"]) > 0.01 or abs(t[1] - o["pa_auc"]) > 0.001 or abs(t[2] - o["rr_mpjpe"]) > 0.01:
                agree = False
        if b in PUBLISHED:
            pm, pa = PUBLISHED[b]
            ok = abs(o["pa_mpjpe"] - pm) <= TOL_MM and abs(100 * o["pa_auc"] - pa) <= TOL_AUC
            ok_all = ok_all and ok
            line += " | paper %.2f / %.1f | %s (%+.2f mm, %+.1f AUC)" % (
                pm, pa, "yes" if ok else "NO", o["pa_mpjpe"] - pm, 100 * o["pa_auc"] - pa)
        print(line)
    if theirs is not None:
        print("\nour metric code vs the toolkit on the same predictions: %s" % ("AGREE" if agree else "DISAGREE"))
    verdict = ("PARTIAL SPLIT: not comparable with the published row" if partial else
               "REPRODUCED within tolerance" if ok_all and agree else "NOT reproduced within tolerance")
    print(verdict)
    with open(os.path.join(args.out, "scores.json"), "w") as f:
        json.dump({"partial": partial, "labelled_frames": int(labelled.sum()), "frames": int(len(rows)),
                   "frames_without_box": no_box, "ours": ours, "toolkit": theirs,
                   "published": PUBLISHED, "tolerance_mm": TOL_MM, "tolerance_auc": TOL_AUC,
                   "metric_code_agrees_with_toolkit": agree if theirs is not None else None,
                   "verdict": verdict}, f, indent=1)
    sys.exit(0 if (partial or (ok_all and agree)) else 1)


if __name__ == "__main__":
    main()
