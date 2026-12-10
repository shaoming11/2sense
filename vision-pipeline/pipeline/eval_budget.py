"""Where the final hand error of run_clip.py runs comes from. Scoring only: reads ground truth.

    python pipeline/eval_budget.py <chain folder>=<dataset sequence folder> [...] [--clip clip_final] [--json out.json]

Every hand-frame with a true hand is put in one class:
  seen     the true hand is in the image and the chain has it as observed (stage 5 label 0)
  missed   the true hand is in the image but the chain filled it (label 1 or 2): a detection gap
  lock     the true hand is out of the image, filled by the grasp lock (label 1)
  fill     the true hand is out of the image, filled by the constant or the prior (label 2)
  ghost    the true hand is out of the image but the chain has it as observed
  none     the chain has no estimate (counted as coverage lost, not as error)
Per class: share of hand-frames, mean and median joint error (camera frame, mm), and the class's part of
the clip's mean error (share x mean). The parts add up to the clip's mean over the frames with an estimate.
Also printed, for the seen class only: the share of frames over 150 mm (gross failures), the mean without
them, how much of the error is along the camera ray, and the mean if left and right were swapped.
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

CLASSES = ("seen", "missed", "lock", "fill", "ghost")


def budget(R, S, clip):
    gt = np.load(S + "/gt.npz"); G = gt["cam_T_cam_world"]; K = gt["cam_K"][0]; T = len(G)
    Jw = gt["hand_joints_world"]; Jok = np.isfinite(Jw).all((2, 3))
    Jt = np.einsum("tij,htnj->htni", G[:, :3, :3], np.nan_to_num(Jw)) + G[None, :, None, :3, 3]
    uv = Jt @ K.T; uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-9, 1e-9, uv[..., 2:])
    iv = ((uv[..., 0] >= 0) & (uv[..., 0] < 2 * K[0, 2]) & (uv[..., 1] >= 0) & (uv[..., 1] < 2 * K[1, 2]) & (Jt[..., 2] > 0)).any(2) & Jok
    _, c = clipdata.load(R + "/" + clip); Tcw = np.linalg.inv(c["cam_T_world_cam"]); n = min(T, len(Tcw))
    E = np.einsum("tij,htnj->htni", Tcw[:n, :3, :3], np.nan_to_num(c["hand_joints"][:, :n])) + Tcw[None, :n, None, :3, 3]
    have = np.isfinite(c["hand_joints"][:, :n]).all((2, 3)); Jt, Jok, iv = Jt[:, :n], Jok[:, :n], iv[:, :n]
    lp = R + "/clip_s5/stage5_labels.npz"
    lab = np.load(lp)["label"][:, :n] if os.path.exists(lp) else np.where(c["hand_source"][:, :n] >= clipdata.OBSERVED_FROM, 0, 2)
    d = E - Jt; e = 1000 * np.linalg.norm(d, axis=3).mean(2)
    cls = {"seen": iv & (lab == 0), "missed": iv & (lab != 0), "lock": ~iv & (lab == 1), "fill": ~iv & (lab == 2), "ghost": ~iv & (lab == 0)}
    tot = Jok.sum(); est = Jok & have; out = {"hand_frames": int(tot), "coverage": float(est.sum() / max(tot, 1)), "mean": float(e[est].mean()), "median": float(np.median(e[est]))}
    for k, m in cls.items():
        m = m & est
        out[k] = {"share": float(m.sum() / max(est.sum(), 1)), "mean": float(e[m].mean()) if m.any() else np.nan,
                  "median": float(np.median(e[m])) if m.any() else np.nan, "part": float(e[m].sum() / max(est.sum(), 1))}
    m = cls["seen"] & est
    if m.any():
        ray = Jt[..., 0, :] / np.linalg.norm(Jt[..., 0, :], axis=-1, keepdims=True); along = 1000 * (d[..., 0, :] * ray).sum(-1)
        wr = 1000 * np.linalg.norm(d[..., 0, :], axis=-1); es = 1000 * np.linalg.norm(E[::-1] - Jt, axis=3).mean(2); ms = m & m[::-1]
        out["seen_detail"] = {"gross_share": float((e[m] > 150).mean()), "mean_without_gross": float(e[m][e[m] <= 150].mean()) if (e[m] <= 150).any() else np.nan,
                              "wrist_along_ray_median": float(np.median(along[m])), "wrist_across_ray_median": float(np.median(np.sqrt(np.maximum(wr[m] ** 2 - along[m] ** 2, 0)))),
                              "mean_both_seen": float(e[ms].mean()) if ms.any() else np.nan, "mean_both_seen_swapped": float(es[ms].mean()) if ms.any() else np.nan}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("pairs", nargs="+"); ap.add_argument("--clip", default="clip_final"); ap.add_argument("--json", default=""); a = ap.parse_args()
    res = {}
    for p in a.pairs:
        R, S = p.split("="); res[os.path.basename(R.rstrip("/"))] = budget(R.rstrip("/"), S.rstrip("/"), a.clip)
    print("%-26s %5s %5s %5s | %s" % ("clip (%s)" % a.clip, "cover", "mean", "med", " | ".join("%-21s" % (k + ": share mean part") for k in CLASSES)))
    for k, r in res.items():
        print("%-26s %4.0f%% %5.0f %5.0f | %s" % (k[:26], 100 * r["coverage"], r["mean"], r["median"],
              " | ".join("%4.0f%% %5.0f %5.0f     " % (100 * r[c]["share"], r[c]["mean"], r[c]["part"]) for c in CLASSES)))
    print("%-26s %5s %5.0f %5.0f | %s" % ("median over clips", "", np.median([r["mean"] for r in res.values()]), np.median([r["median"] for r in res.values()]),
          " | ".join("%4.0f%% %5.0f %5.0f     " % (100 * np.median([r[c]["share"] for r in res.values()]), np.nanmedian([r[c]["mean"] for r in res.values()]), np.median([r[c]["part"] for r in res.values()])) for c in CLASSES)))
    print("\nseen frames: share over 150 mm, mean without them, wrist error along / across the ray (median mm), both hands seen: mean as is / swapped")
    for k, r in res.items():
        s = r.get("seen_detail")
        if s:
            print("%-26s %4.0f%% %5.0f   %+5.0f / %4.0f   %5.0f / %5.0f" % (k[:26], 100 * s["gross_share"], s["mean_without_gross"], s["wrist_along_ray_median"], s["wrist_across_ray_median"], s["mean_both_seen"], s["mean_both_seen_swapped"]))
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
