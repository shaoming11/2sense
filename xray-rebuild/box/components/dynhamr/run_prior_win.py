"""Dyn-HaMR's HMP motion-prior stage on clips longer than 128 frames.

The released prior code (HMP/fitting.py) is hard-wired to one 128-frame window: get_stage2_res asserts
len(pose) == 128 and the outputs are reshaped to (.., 128, ..). This wrapper runs it per hand on 128-frame windows
(stride 112, so 16 frames overlap; the last window starts at T-128) and stitches them back: positions blended
linearly across the overlap, rotations by a weighted, sign-aligned quaternion mean. A window where that hand is seen
on fewer than MIN_SEEN frames keeps smooth_fit. The stitched result goes to <out_dir>/prior/<seq>_000000_world_results.npz
with smooth_fit's keys and betas (one shape per hand, so bone lengths do not step at seams).

Run from the dyn-hamr folder with run_opt.py's own arguments (root_fit and smooth_fit resume from their checkpoints):
    python <this> data=video_xray data.seq=<seq> run_opt=True run_vis=False is_static=False exp_name=<exp> run_prior=True
Env: MAXWIN=n stops after n windows (a check run), MIN_SEEN (default 16).
"""
import os, sys, glob, time
import numpy as np, torch
from scipy.spatial.transform import Rotation

import runpy
sys.path.insert(0, os.getcwd()); sys.path.append("src/human_body_prior"); sys.path.append("HMP/")
import HMP.fitting  # noqa: E402  (run_opt.py does `from HMP.fitting import run_prior`: same module object)

G = HMP.fitting.run_prior.__globals__      # the fitting module run_prior actually calls into
ORIG = G["multi_stage_opt"]
W, STRIDE = 128, 112
MAXWIN = int(os.environ.get("MAXWIN", "0")); MIN_SEEN = int(os.environ.get("MIN_SEEN", "16"))


def starts(T):
    if T <= W:
        return [0]
    s = list(range(0, T - W + 1, STRIDE))
    if s[-1] != T - W:
        s.append(T - W)
    return s


def cut(d, b, B, s, e, T):
    out = {}
    for k, v in d.items():
        if torch.is_tensor(v) or isinstance(v, np.ndarray):
            if v.ndim >= 1 and v.shape[0] == B and B > 1:
                v = v[b:b + 1]
            if v.ndim >= 2 and v.shape[1] == T:
                v = v[:, s:e]
            out[k] = v.clone() if torch.is_tensor(v) else v.copy()
        else:
            out[k] = v
    return out


def ramp(s, e, T, ov):
    n = e - s; w = np.ones(n)
    if s > 0:
        w = np.minimum(w, (np.arange(n) + 1) / (ov + 1))
    if e < T:
        w = np.minimum(w, (n - np.arange(n)) / (ov + 1))
    return w


def windowed(opt, device, obs_data, res_dict, hand_model, config_f, exp, init):
    r = res_dict[0]; B, T = r["trans"].shape[:2]
    vis = obs_data["vis_mask"]; vis = (vis.cpu().numpy() if torch.is_tensor(vis) else np.asarray(vis)).astype(bool)
    sm = {k: (v.cpu().numpy() if torch.is_tensor(v) else np.asarray(v)) for k, v in r.items()}
    ss = starts(T); ov = W - STRIDE
    acc_t = np.zeros((B, T, 3)); acc_q = np.zeros((B, T, 16, 4)); acc_w = np.zeros((B, T))
    q_sm = Rotation.from_rotvec(np.concatenate([sm["root_orient"][..., None, :], sm["pose_body"]], 2).reshape(-1, 3)).as_quat().reshape(B, T, 16, 4)
    done = 0; log = []
    for b in range(B):
        for s in ss:
            e = min(s + W, T); w = ramp(s, e, T, ov)
            n_seen = int(vis[b, s:e].sum())
            src = "smooth_fit"
            if n_seen >= MIN_SEEN and not (MAXWIN and done >= MAXWIN):
                t0 = time.time()
                ORIG(opt, device, cut(obs_data, b, B, s, e, T), (cut(r, b, B, s, e, T),), hand_model, config_f, exp, init)
                sp = G["args"].save_path
                f = sorted(glob.glob(os.path.join(sp, "*_000000_world_results.npz")))[-1]
                o = dict(np.load(f)); os.rename(f, os.path.join(sp, "win_h%d_s%04d.npz" % (b, s)))
                tr = o["trans"].reshape(-1, 3)[: e - s]; ro = o["root_orient"].reshape(-1, 3)[: e - s]
                pb = o["pose_body"].reshape(-1, 15, 3)[: e - s]
                if np.isfinite(tr).all() and np.isfinite(ro).all() and np.isfinite(pb).all():
                    q = Rotation.from_rotvec(np.concatenate([ro[:, None], pb], 1).reshape(-1, 3)).as_quat().reshape(e - s, 16, 4)
                    src = "prior %.0fs" % (time.time() - t0); done += 1
                else:
                    src = "smooth_fit (prior gave NaN)"
            if src.startswith("smooth_fit"):
                tr = sm["trans"][b, s:e]; q = q_sm[b, s:e]
            ref = q_sm[b, s:e]                                   # align quaternion signs to one reference
            q = np.where((q * ref).sum(-1, keepdims=True) < 0, -q, q)
            acc_t[b, s:e] += w[:, None] * tr; acc_q[b, s:e] += w[:, None, None] * q; acc_w[b, s:e] += w
            log.append("hand %d window %d-%d seen %d: %s" % (b, s, e, n_seen, src)); print(log[-1], flush=True)
    t = acc_t / acc_w[..., None]; q = acc_q / np.linalg.norm(acc_q, axis=-1, keepdims=True)
    aa = Rotation.from_quat(q.reshape(-1, 4)).as_rotvec().reshape(B, T, 16, 3)
    out = dict(sm); out["trans"] = t.astype(np.float32); out["root_orient"] = aa[:, :, 0].astype(np.float32)
    out["pose_body"] = aa[:, :, 1:].astype(np.float32)
    sp = G["args"].save_path; os.makedirs(sp, exist_ok=True)
    seq = os.path.basename(str(G["args"].vid_path)).split(".")[0]
    np.savez(os.path.join(sp, seq + "_000000_world_results.npz"), **out)
    open(os.path.join(sp, "windows.txt"), "w").write("\n".join(log) + "\n")
    print("PRIOR_STITCHED", os.path.join(sp, seq + "_000000_world_results.npz"), "windows run", done, flush=True)


G["multi_stage_opt"] = windowed
if __name__ == "__main__":
    sys.argv[0] = os.path.join(os.getcwd(), "run_opt.py")
    runpy.run_path(sys.argv[0], run_name="__main__")
