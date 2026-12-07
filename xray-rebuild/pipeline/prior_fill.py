"""Stage 5.6: fill the empty-hand unseen frames with the learned motion prior. PROPOSED. Needs torch (CPU is enough).

    python pipeline/prior_fill.py --clip clip_final --gravity gravity_tracks.npz --poses <object pose npz> \
        --ckpt prior.pt --out clip_prior [--gt <sequence folder>]

Reads the stage 5 clip and its stage5_labels.npz (label 0 observed, 1 grasp lock, 2 resting constant).
Frames with label 2 are replaced by the prior's sample; observed and locked frames are given to the
model as known. The clip is taken at 10 fps in windows of 96 frames, half overlapping, in order: what
an earlier window filled is known to the next. Between the 10 fps frames the fill is interpolated.
Object slots: the two objects whose estimated centres move most in the world; an object keeps its
last known world position on frames without a pose.
--gt prints the mean joint error (camera frame) on the label 2 frames before and after, for the table only.
"""
import argparse, os, sys
import numpy as np, torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import prior_model as pm  # noqa: E402


def object_centres(Twc, poses, T):
    To = np.full((poses.shape[0], T, 4, 4), np.nan); To[:, :min(T, poses.shape[1])] = poses[:, :T]
    c = np.einsum("tij,otj->oti", Twc[:, :3, :3], To[:, :, :3, 3]) + Twc[None, :, :3, 3]
    for o in range(len(c)):                                           # hold the last known position; before the first, the first
        ok = np.where(np.isfinite(c[o]).all(1))[0]
        if len(ok):
            c[o] = c[o][ok[np.clip(np.searchsorted(ok, np.arange(T), side="right") - 1, 0, None)]]
    rng = [np.nanmax(np.linalg.norm(x - np.nanmedian(x, 0), axis=1)) if np.isfinite(x).any() else -1 for x in c]
    return c[np.argsort(rng)[::-1][:2]]


def run(a):
    meta, c = clipdata.load(a.clip); lab = np.load(os.path.join(a.clip, "stage5_labels.npz"))["label"]
    Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = len(Twc); J = c["hand_joints"].copy()
    up = np.load(a.gravity)["up_world_fused"]; oc = object_centres(Twc, np.load(a.poses)["T_cam_obj"], T) if a.poses else np.zeros((0, T, 3))
    ck = torch.load(a.ckpt, map_location="cpu"); model = pm.Denoiser(); model.load_state_dict(ck["model"]); model.eval()
    g = np.arange(0, T, pm.STEP); n0 = len(g)
    if n0 < pm.L:                                                     # a clip shorter than one window (9.6 s): pad with unknown frames, the camera held at its last pose
        print("clip has %d frames at 10 fps, under one window (%d): padded with unknown frames, camera held" % (n0, pm.L))
        g = np.r_[g, np.full(pm.L - n0, g[-1])]
    n = len(g)
    known = (lab[:, g] != 2) & np.isfinite(J[:, g]).all((2, 3)); Jg = J[:, g].copy()
    known[:, n0:] = False
    starts = list(range(0, n - pm.L, pm.L // 2)) + [n - pm.L]
    for s in starts:
        sl = slice(s, s + pm.L)
        if known[:, sl].all():
            continue
        x, cond, have = pm.features(Tcw[g[sl]], Jg[:, sl], known[:, sl], up, oc[:, g[sl]])
        with torch.no_grad():
            out = pm.sample(model, torch.from_numpy(cond)[None], torch.from_numpy(cond[:, -pm.XD:])[None], torch.from_numpy(have)[None], steps=50)[0].numpy()
        jc = out.reshape(pm.L, 2, 21, 3).transpose(1, 0, 2, 3) / pm.XS
        Tw = Twc[g[sl]]; jw = np.einsum("tij,htnj->htni", Tw[:, :3, :3], jc) + Tw[None, :, None, :3, 3]
        new = ~known[:, sl]
        Jg[:, sl] = np.where(new[..., None, None], jw, Jg[:, sl]); known[:, sl] = True
    g, Jg = g[:n0], Jg[:, :n0]
    full = np.stack([[[np.interp(np.arange(T), g, Jg[h, :, j, k]) for k in range(3)] for j in range(21)] for h in (0, 1)]).transpose(0, 3, 1, 2)
    fill = lab == 2
    out = dict(c); out["hand_joints"] = np.where(fill[..., None, None], full, J)
    meta = dict(meta); meta.setdefault("fields", {})["hand_joints"] = {"stage": 5, "producer": "prior_fill.py", "status": "estimated; empty-hand unseen frames from the motion prior",
                                                                        "checkpoint": os.path.basename(a.ckpt), "held_out": list(ck.get("holdout", []))}
    clipdata.save(a.out, meta, out); np.savez_compressed(os.path.join(a.out, "stage5_labels.npz"), **np.load(os.path.join(a.clip, "stage5_labels.npz")))
    print("prior filled %d hand-frames (%.1f%%)" % (fill.sum(), 100 * fill.mean()))
    if a.gt:
        gt = np.load(a.gt + "/gt.npz"); G = gt["cam_T_cam_world"]
        ok = fill[:, :len(G)] & np.isfinite(gt["hand_joints_world"]).all((2, 3))[:, :T]
        tc = np.einsum("tij,htnj->htni", G[:, :3, :3], np.nan_to_num(gt["hand_joints_world"])) + G[None, :, None, :3, 3]
        for name, X in (("before (resting constant)", J), ("after (prior)", out["hand_joints"])):
            ec = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], X) + Tcw[None, :, None, :3, 3]
            e = 1000 * np.linalg.norm(ec[:, :len(G)] - tc[:, :T], axis=3)
            print("  %s: mean joint error %.0f mm, wrist %.0f mm (%d hand-frames)" % (name, e.mean(2)[ok].mean(), e[..., 0][ok].mean(), ok.sum()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "gravity", "ckpt", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--poses", default=""); ap.add_argument("--gt", default="")
    run(ap.parse_args())
