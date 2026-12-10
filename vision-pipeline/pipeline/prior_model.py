"""Stage 5.6: a small diffusion model over both hands' motion, given the head path and the objects. PROPOSED.

Shared by the trainer (box/components/prior/train.py) and the fill step (pipeline/prior_fill.py).

What it models. A window is 96 frames at 10 fps (9.6 s). Per frame the model outputs both hands'
21 joints in that frame's CAMERA frame (126 numbers, metres). It is conditioned, per frame, on
  * the camera's motion from the previous window frame (rotation as 6 numbers, translation),
  * the up direction in the camera frame,
  * up to two objects: centre in the camera frame, and a flag that the slot is filled,
  * which hands are observed on that frame, and the observed joints (zero where not observed).
So it fills unobserved hand-frames from the observed ones around them, the head path and the objects.
Nothing in the conditioning is an image.

The denoiser is a transformer encoder that predicts the clean joints (x0) from the noised ones.
Sampling is DDIM with the observed frames written back in after every step.
"""
import math

import numpy as np
import torch
import torch.nn as nn

L, STEP = 96, 3            # window length, and the stride in 30 fps frames (10 fps)
XD, CD = 126, 9 + 3 + 8 + 2 + 126
XS = 2.0                   # joints are multiplied by this before the model sees them


def rot6(R):
    return R[..., :3, :2].reshape(*R.shape[:-2], 6)


def features(Tcw, joints_w, obs, up_w, obj_centres_w):
    """One window, numpy. Tcw (L,4,4) world to camera; joints_w (2,L,21,3) world, NaN allowed where not observed;
    obs (2,L) bool; up_w (3,); obj_centres_w (K<=2, L, 3) world, NaN where unknown. Returns x (L,126), cond (L,CD), have (L,2)."""
    n = Tcw.shape[0]
    jc = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], np.nan_to_num(joints_w)) + Tcw[None, :, None, :3, 3]
    x = jc.transpose(1, 0, 2, 3).reshape(n, XD) * XS
    Twc = np.linalg.inv(Tcw); rel = np.tile(np.eye(4), (n, 1, 1)); rel[1:] = Tcw[1:] @ Twc[:-1]
    up_c = Tcw[:, :3, :3] @ up_w
    oc = np.zeros((n, 8))
    for k in range(min(2, len(obj_centres_w))):
        c = np.einsum("tij,tj->ti", Tcw[:, :3, :3], np.nan_to_num(obj_centres_w[k])) + Tcw[:, :3, 3]
        ok = np.isfinite(obj_centres_w[k]).all(1)
        oc[:, 4 * k:4 * k + 3] = np.where(ok[:, None], c, 0) * XS; oc[:, 4 * k + 3] = ok
    o = obs.T.astype(np.float64)                                    # (L, 2)
    xo = (x.reshape(n, 2, 63) * o[:, :, None]).reshape(n, XD)
    cond = np.concatenate([rot6(rel), rel[:, :3, 3] * 10, up_c, oc, o, xo], 1)
    return x.astype(np.float32), cond.astype(np.float32), o.astype(np.float32)


class Denoiser(nn.Module):
    def __init__(self, d=256, layers=6, heads=4):
        super().__init__()
        self.inp = nn.Linear(XD + CD, d); self.t = nn.Sequential(nn.Linear(d, d), nn.SiLU(), nn.Linear(d, d))
        self.pos = nn.Parameter(torch.zeros(L, d)); nn.init.normal_(self.pos, std=0.02)
        self.enc = nn.TransformerEncoder(nn.TransformerEncoderLayer(d, heads, 4 * d, dropout=0.1, batch_first=True, norm_first=True), layers)
        self.out = nn.Linear(d, XD); self.d = d

    def forward(self, xt, t, cond):
        h = self.inp(torch.cat([xt, cond], -1)) + self.pos[None, :xt.shape[1]]
        f = torch.exp(-math.log(10000) * torch.arange(self.d // 2, device=xt.device) / (self.d // 2))
        te = torch.cat([torch.sin(t[:, None] * f), torch.cos(t[:, None] * f)], -1)
        return self.out(self.enc(h + self.t(te)[:, None]))


def alphas(n=1000):
    s = 0.008; t = torch.linspace(0, 1, n + 1)
    a = torch.cos((t + s) / (1 + s) * math.pi / 2) ** 2
    return (a / a[0])[1:].clamp(1e-5, 0.9999)


@torch.no_grad()
def sample(model, cond, x_obs, have, steps=50, seed=0):
    """cond (B,L,CD), x_obs (B,L,126) observed joints (scaled), have (B,L,2). Returns x (B,L,126), observed frames kept."""
    ab = alphas().to(cond.device); g = torch.Generator(device=cond.device).manual_seed(seed)
    m = have[:, :, :, None].expand(-1, -1, -1, 63).reshape(x_obs.shape)
    x = torch.randn(x_obs.shape, generator=g, device=cond.device)
    ts = torch.linspace(999, 0, steps).long().to(cond.device)
    for i, t in enumerate(ts):
        x0 = model(x, t.float().expand(len(x)), cond); x0 = torch.where(m > 0, x_obs, x0)
        if i == len(ts) - 1:
            return x0
        a, an = ab[t], ab[ts[i + 1]]
        eps = (x - a.sqrt() * x0) / (1 - a).sqrt()
        x = an.sqrt() * x0 + (1 - an).sqrt() * eps
