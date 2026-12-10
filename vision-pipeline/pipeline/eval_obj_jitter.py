"""How much the objects of a run shake, per pose file. Scoring only when --gt is given.

    python pipeline/eval_obj_jitter.py <chain folder> --poses obj_pose_megapose_rgb.npz obj_pose_s6.npz [--masks obj_masks_meshed.npz]
        [--gt <dataset sequence folder>] [--true_objects] [--stride 3] [--json out.json]

Every number is taken on every --stride-th frame, so a pose file with an estimate on every third frame and one
with a pose on every frame are compared on the same steps. Per pose file, pooled over objects:

  no truth needed
    image px/step   the drawn object centre minus the centre of its mask, and how much that offset changes from one
                    step to the next (median, 90th percentile). The object's real motion is in both, so it cancels:
                    what is left is the pose moving against the pixels.
    world acc       second difference of the object centre in the clip's world, mm per step^2 (median, 90th).
    period          mean image step on steps that end on a full search (every --full-th estimate) / on the others.
  with --gt
    centre mm       distance from the true object centre, camera frame (median), and the share within 20 mm.
    rest mm/step    the estimated world centre's speed on steps where the true object moves under 1 mm (median, 90th):
                    an object lying still should score 0.
    rest cam        the same for the TRUE object carried by the ESTIMATED camera path: the shake the camera path adds
                    on its own, which no object fix removes.
A found object is matched to the true object whose drawn centre is nearest its mask centre (median under 60 px).
--true_objects: the pose file's objects are the dataset's own, in obj_gt.npz order (the FoundationPose test files);
then masks are not used and the image numbers are left out.
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--poses", nargs="+", required=True); ap.add_argument("--masks", default="obj_masks_meshed.npz")
ap.add_argument("--gt", default=""); ap.add_argument("--true_objects", action="store_true"); ap.add_argument("--stride", type=int, default=3); ap.add_argument("--full", type=int, default=5)
ap.add_argument("--on", default="", help="score every file only on the object-frames where this pose file has a pose"); ap.add_argument("--clip", default="clip_final"); ap.add_argument("--json", default=""); a = ap.parse_args()
R = a.run.rstrip("/"); st = a.stride
_, c = clipdata.load(R + "/" + a.clip) if os.path.exists(R + "/" + a.clip) else clipdata.load(R + "/clip_hawor"); Twc = c["cam_T_world_cam"]; K = c["cam_K"]; K = K[0] if K.ndim == 3 else K
gt = og = None
if a.gt:
    gt = np.load(a.gt + "/gt.npz"); og = np.load(a.gt + "/obj_gt.npz", allow_pickle=True); G = gt["cam_T_cam_world"]
cen = None
if not a.true_objects and os.path.exists(R + "/" + a.masks):
    M = np.load(R + "/" + a.masks)["masks"]; N, Tm = M.shape[:2]; cen = np.full((N, Tm, 2), np.nan)
    ys, xs = np.mgrid[:M.shape[2], :M.shape[3]]
    for o in range(N):
        for t in range(0, Tm, st):
            m = M[o, t]
            if m.sum() >= 300:
                cen[o, t] = [xs[m].mean(), ys[m].mean()]
    del M
q = lambda x, p: float(np.nanpercentile(x, p)) if np.isfinite(x).any() else float("nan")
res = {}
for pf in a.poses:
    P = np.load(R + "/" + pf, allow_pickle=True)["T_cam_obj"].astype(float); N, T = P.shape[:2]; T = min(T, len(Twc)); P = P[:, :T]
    if a.on:
        Q = np.load(R + "/" + a.on, allow_pickle=True)["T_cam_obj"]; n_ = min(T, Q.shape[1]); P[:, n_:] = np.nan; P[:, :n_][~np.isfinite(Q[:, :n_]).all((2, 3))] = np.nan
    tc = P[:, ::st, :3, 3]; uv = tc @ K.T; uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) > 1e-6, uv[..., 2:], np.nan)
    tw = np.einsum("tij,otj->oti", Twc[:T:st, :3, :3], tc) + Twc[None, :T:st, :3, 3]
    r = {"object_frames": int(np.isfinite(tc).all(2).sum())}
    acc = 1000 * np.linalg.norm(np.diff(tw, 2, axis=1), axis=2); r["world_acc_med"], r["world_acc_p90"] = q(acc, 50), q(acc, 90)
    if cen is not None:
        off = uv - cen[:, :T:st][:, :uv.shape[1]]; step = np.linalg.norm(np.diff(off, axis=1), axis=2); r["image_step_med"], r["image_step_p90"] = q(step, 50), q(step, 90)
        idx = np.arange(1, step.shape[1] + 1); full = idx % a.full == 0
        r["period"] = float(np.nanmean(step[:, full]) / np.nanmean(step[:, ~full])) if np.isfinite(step[:, full]).any() and np.isfinite(step[:, ~full]).any() else float("nan")
    if gt is not None:
        n = min(T, len(G)); Tt = np.einsum("tij,otjk->otik", G[:n], og["obj_T_world"][:, :n]); tt = Tt[:, ::st, :3, 3]; ns = tt.shape[1]
        uvt = tt @ K.T; uvt = uvt[..., :2] / np.where(np.abs(uvt[..., 2:]) > 1e-6, uvt[..., 2:], np.nan)
        if a.true_objects:
            match = {o: o for o in range(min(N, len(tt)))}
        else:
            match = {}
            for o in range(N):
                if cen is None:
                    break
                d = [np.nanmedian(np.linalg.norm(cen[o, :n:st][:ns] - uvt[k], axis=1)) if np.isfinite(cen[o, :n:st][:ns]).any() else np.inf for k in range(len(tt))]
                if len(d) and np.nanmin(d) < 60:
                    match[o] = int(np.nanargmin(d))
        e, rest, restcam = [], [], []; twt_true = og["obj_T_world"][:, :n:st, :3, 3]
        for o, k in match.items():
            e.append(1000 * np.linalg.norm(tc[o, :ns] - tt[k], axis=1)); still = np.linalg.norm(np.diff(twt_true[k], axis=0), axis=1) < 0.001
            v = 1000 * np.linalg.norm(np.diff(tw[o, :ns], axis=0), axis=1); rest.append(np.where(still, v, np.nan))
            tce = np.einsum("tij,tj->ti", Twc[:n:st, :3, :3], tt[k]) + Twc[:n:st, :3, 3]; restcam.append(np.where(still, 1000 * np.linalg.norm(np.diff(tce, axis=0), axis=1), np.nan))
        if e:
            e, rest, restcam = np.concatenate(e), np.concatenate(rest), np.concatenate(restcam)
            r.update(matched=len(match), centre_med=q(e, 50), within20=float(np.nanmean(e[np.isfinite(e)] < 20)) if np.isfinite(e).any() else float("nan"),
                     rest_med=q(rest, 50), rest_p90=q(rest, 90), restcam_med=q(restcam, 50), restcam_p90=q(restcam, 90))
    res[pf] = r
print("%-34s %6s | %-13s %-6s | %-13s | %-13s %-7s | %-13s | %-13s" % (os.path.basename(R)[:34], "frames", "image px/step", "period", "world acc", "centre mm", "<20mm", "rest mm/step", "rest cam"))
f2 = lambda r, a_, b_: "%5.1f / %5.1f" % (r[a_], r[b_]) if a_ in r else "      -      "
for pf, r in res.items():
    print("  %-32s %6d | %s %6s | %s | %s %7s | %s | %s" % (pf[:32], r["object_frames"], f2(r, "image_step_med", "image_step_p90"), "%.2f" % r["period"] if "period" in r else "-", f2(r, "world_acc_med", "world_acc_p90"),
          "%5.0f (%d obj)" % (r["centre_med"], r["matched"]) if "centre_med" in r else "      -      ", "%.0f%%" % (100 * r["within20"]) if "within20" in r else "-", f2(r, "rest_med", "rest_p90"), f2(r, "restcam_med", "restcam_p90")))
if a.json:
    json.dump(res, open(a.json, "w"), indent=1)
