"""Give every frame of the final clip a full MANO hand, so a mesh exists on filled frames too. PROPOSED.

    python pipeline/fit_mano_joints.py --clip clip_final --params_clip <stage 6 clip> --mano <MANO folder> --out clip_final_mano

Stage 5, the motion prior and hands_from_boxes.py write hand_joints only: 21 points with no hand surface and no
finger angles. This step fits MANO to those joints, per hand:
  * a frame that has MANO parameters in --params_clip and whose joints the final clip did not change keeps them;
  * every other frame with joints is fitted: the wearer's shape is the one --params_clip already uses (held fixed),
    the finger pose starts from the nearest frame that has parameters, the wrist rotation from the rigid motion
    that best carries that frame's joints onto this frame's, and then rotation, finger pose and position are
    optimised so the model's joints land on the clip's joints, with a pull towards the starting finger pose and
    towards smooth change between neighbouring fitted frames.
Output: the clip with hand_global_orient, hand_pose, hand_betas and hand_transl on every frame that has joints.
hand_joints on fitted frames become the fitted model's joints (so parameters and joints agree); how far that
moved them is printed and stored in <out>/fit_mano_joints.npz (residual_mm (2, T), fitted (2, T)).
Limits: a filled hand's finger pose is a guess carried from another frame, bent only as far as the joints ask.
No ground truth is read.
"""
import argparse, copy, os, sys
import numpy as np, torch
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import mano_torch  # noqa: E402

PARAMS = ("hand_global_orient", "hand_pose", "hand_betas", "hand_transl")


def kabsch(A, B):
    """Rotation R with R @ (A - A0) ~ (B - B0), points as rows, about the first point (the wrist)."""
    a = A - A[0]; b = B - B[0]; U, _, Vt = np.linalg.svd(a.T @ b); d = np.sign(np.linalg.det(Vt.T @ U.T))
    return Vt.T @ np.diag([1, 1, d]) @ U.T


def run(a):
    meta, c = clipdata.load(a.clip); pmeta, p = clipdata.load(a.params_clip); T = meta["n_frames"]
    models = mano_torch.load_pair(a.mano, **mano_torch.convention_for(pmeta)); tt = lambda x: torch.as_tensor(x, dtype=torch.float64)  # noqa: E731
    out = {k: v.copy() for k, v in c.items()}
    for k in PARAMS:
        out[k] = np.full(p[k].shape, np.nan)
    res = np.full((2, T), np.nan); fitted = np.zeros((2, T), bool)
    for h in (0, 1):
        J = c["hand_joints"][h]; have = np.isfinite(J).all((1, 2))
        par = np.isfinite(p["hand_pose"][h]).all(1) & np.isfinite(p["hand_joints"][h]).all((1, 2))
        keep = have & par & (np.linalg.norm(np.nan_to_num(J) - np.nan_to_num(p["hand_joints"][h]), axis=2).max(1) < 1e-4)
        for k in PARAMS:
            out[k][h][keep] = p[k][h][keep]
        fit = np.where(have & ~keep)[0]; src = np.where(par)[0]
        if not len(fit):
            continue
        if not len(src):
            print("%s: no frame has MANO parameters to start from; %d frames left as joints only" % (clipdata.HAND_ORDER[h], len(fit))); continue
        near = src[np.abs(src[None] - fit[:, None]).argmin(1)]; beta = np.nanmedian(p["hand_betas"][h][par], 0)
        rot0 = np.stack([(Rotation.from_matrix(kabsch(p["hand_joints"][h][s], J[t])) * Rotation.from_rotvec(p["hand_global_orient"][h][s])).as_rotvec() for s, t in zip(near, fit)])
        pose0 = tt(p["hand_pose"][h][near]); N = len(fit); B = tt(beta).expand(N, 10); tgt = tt(J[fit])
        with torch.no_grad():
            j = models[h](tt(rot0), pose0, B, torch.zeros(N, 3, dtype=torch.float64), joints_only=True)[1]
        rot, pose, tr = (x.clone().requires_grad_(True) for x in (tt(rot0), pose0, tgt[:, 0] - j[:, 0]))
        adj = torch.as_tensor(np.where(np.diff(fit) == 1)[0])
        opt = torch.optim.LBFGS([rot, pose, tr], max_iter=a.iters, history_size=30, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad(); j = models[h](rot, pose, B, tr, joints_only=True)[1]
            loss = (j - tgt).pow(2).sum(2).mean() / 0.005 ** 2 + (pose - pose0).pow(2).mean() / a.sigma_pose ** 2
            if len(adj):
                loss = loss + (pose[adj + 1] - pose[adj]).pow(2).mean() / a.sigma_step ** 2
            loss.backward(); return loss
        opt.step(closure)
        with torch.no_grad():
            j = models[h](rot, pose, B, tr, joints_only=True)[1].numpy()
        r = 1000 * np.linalg.norm(j - J[fit], axis=2).mean(1); res[h, fit] = r; fitted[h, fit] = True
        out["hand_global_orient"][h][fit] = rot.detach().numpy(); out["hand_pose"][h][fit] = pose.detach().numpy()
        out["hand_betas"][h][fit] = beta; out["hand_transl"][h][fit] = tr.detach().numpy(); out["hand_joints"][h][fit] = j
        print("%s: %d frames kept their parameters, %d fitted; fitted joints sit %.1f mm from the clip's (median), %.1f at the 95th percentile" % (
            clipdata.HAND_ORDER[h], keep.sum(), len(fit), np.median(r), np.percentile(r, 95)))
    meta = copy.deepcopy(meta); meta["mano"] = pmeta.get("mano", "")
    for k in PARAMS:
        meta.setdefault("fields", {})[k] = {"stage": 6, "producer": "fit_mano_joints.py on " + os.path.basename(a.clip.rstrip("/")),
                                            "status": "estimated; on filled frames fitted to joints, finger pose carried from the nearest seen frame"}
    clipdata.save(a.out, meta, out); np.savez_compressed(os.path.join(a.out, "fit_mano_joints.npz"), residual_mm=res, fitted=fitted)
    lab = os.path.join(a.clip, "stage5_labels.npz")
    if os.path.exists(lab):
        np.savez_compressed(os.path.join(a.out, "stage5_labels.npz"), **np.load(lab))
    for e in clipdata.validate(a.out)[0]:
        print("ERROR: " + e)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "params_clip", "mano", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--iters", type=int, default=150); ap.add_argument("--sigma_pose", type=float, default=0.5, help="radians: pull towards the starting finger pose")
    ap.add_argument("--sigma_step", type=float, default=0.1, help="radians: finger pose change between neighbouring fitted frames")
    run(ap.parse_args())
