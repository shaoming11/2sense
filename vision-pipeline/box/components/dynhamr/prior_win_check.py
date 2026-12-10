"""Is a prior window in smooth_fit's frame? DYN=<dyn-hamr> python prior_win_check.py <log dir> [hand] [start]
Prints, on that window's seen frames: 2D error of smooth_fit and of the prior against the tracked keypoints (px),
3D wrist gap between the two (mm, world units x1000), and finger-joint jitter (mean |acc|)."""
import os, sys, glob, json, numpy as np, torch
D = sys.argv[1]; b = int(sys.argv[2]) if len(sys.argv) > 2 else 0; s = int(sys.argv[3]) if len(sys.argv) > 3 else 0
sys.path.insert(0, os.environ["DYN"]); os.chdir(os.environ["DYN"])
from body_model import MANO, run_mano
from util.loaders import load_config_from_log, resolve_cfg_paths
cfg = resolve_cfg_paths(load_config_from_log(D))
sm = {k: torch.tensor(v).float() for k, v in np.load(sorted(glob.glob(f"{D}/smooth_fit/*_world_results.npz"))[-1]).items()}
pw = {k: torch.tensor(v).float() for k, v in np.load(f"{D}/prior/win_h{b}_s{s:04d}.npz").items()}
for k in ("trans", "root_orient", "pose_body", "betas", "cam_t", "cam_R"):
    print(k, tuple(sm[k].shape), tuple(pw[k].shape))
n = pw["trans"].shape[1]; e = s + n
hm = MANO(batch_size=n, pose2rot=True, **{k.lower(): v for k, v in dict(cfg.MANO).items()})
def joints(r, sl):
    return run_mano(hm, r["trans"][sl], r["root_orient"][sl], r["pose_body"][sl], r["is_right"][sl], r["betas"][sl])["joints"][0].numpy()
Js = joints({k: (v[b:b+1, s:e] if v.ndim >= 2 and v.shape[1] == sm["trans"].shape[1] else v[b:b+1]) for k, v in sm.items() if k in ("trans", "root_orient", "pose_body", "is_right", "betas")}, slice(None))
Jp = joints({k: pw[k] for k in ("trans", "root_orient", "pose_body", "is_right", "betas")}, slice(None))
R = sm["cam_R"][b, s:e].numpy() if sm["cam_R"].ndim == 4 else sm["cam_R"][0, s:e].numpy()
t = sm["cam_t"][b, s:e].numpy() if sm["cam_t"].ndim == 3 and sm["cam_t"].shape[0] > 1 else sm["cam_t"][0, s:e].numpy()
K = sm["intrins"].numpy()
def proj(J):
    c = np.einsum("tij,tkj->tki", R, J) + t[:, None]; return K[:2] * c[..., :2] / c[..., 2:3] + K[2:]
ti = json.load(open(f"{D}/track_info.json")); s0, s1 = ti["meta"]["seq_interval"]
key = sorted(ti["tracks"].keys(), key=int)[b]; vm = np.array(ti["tracks"][key]["vis_mask"], bool)[s0:s1][s:e]
hm_ = sorted(glob.glob(f"{D}/hamer/*_world_results.npz"))
kp = np.load(hm_[-1]) if hm_ else None
print("seen frames in window", int(vm.sum()), "of", n)
gap = np.linalg.norm(Js[:, 0] - Jp[:, 0], axis=-1) * 1000
print("wrist gap prior vs smooth_fit mm: median %.1f p90 %.1f max %.1f" % (np.median(gap), np.percentile(gap, 90), gap.max()))
d2 = np.linalg.norm(proj(Js) - proj(Jp), axis=-1).mean(1)
print("2D gap prior vs smooth_fit px (mean over joints): median %.1f p90 %.1f" % (np.median(d2[vm]), np.percentile(d2[vm], 90)))
def jit(J):
    L = J - J[:, :1]; return np.linalg.norm(L[2:] - 2 * L[1:-1] + L[:-2], axis=-1).mean() * 1000
def wjit(J):
    return np.linalg.norm(J[2:, 0] - 2 * J[1:-1, 0] + J[:-2, 0], axis=-1).mean() * 1000
print("finger accel (hand frame-free, rel. wrist) mm/f^2: smooth_fit %.2f prior %.2f" % (jit(Js), jit(Jp)))
print("wrist accel mm/f^2: smooth_fit %.2f prior %.2f" % (wjit(Js), wjit(Jp)))
print("betas smooth_fit", np.round(sm["betas"][b].numpy()[:4], 2), "prior", np.round(pw["betas"].numpy().reshape(-1)[:4], 2))
