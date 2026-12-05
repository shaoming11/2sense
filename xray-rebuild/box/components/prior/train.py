"""Train the stage 5.6 motion prior (pipeline/prior_model.py). Runs on the box, in the sam2 environment (it has torch).

    ~/xray/envs/sam2/bin/python box/components/prior/train.py --data scratch/prior_data/arctic --holdout s05,s06,s07,s08,s09,s10 \
        --out $XRAY_FS/checkpoints/prior/arctic_a.pt [--steps 30000]

--data: folders of npz files written by make_prior_data.py (several folders allowed).
--holdout: file-name prefixes (subject, scene or sequence) left out of training; the last 2% of training files' windows are a validation split
(--shuffle_val: a random 2% instead).
Each training window: a random start, 96 frames at 10 fps. A hand is "observed" on a frame when at
least 11 of its 21 joints project inside the image in front of the camera (what a hand estimator
could see). On top of that, with probability 0.5 a random span of 1 to 6 s of one hand is hidden,
so the model also learns gaps that the camera's field of view alone would not make.
Loss: mean squared error on the clean joints, the unobserved hand-frames weighted 4 times, plus the
same on frame-to-frame differences. Prints the validation error on unobserved frames in mm.
"""
import argparse, glob, os, sys, time
import numpy as np, torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "pipeline"))
import prior_model as pm  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--data", nargs="+", required=True); ap.add_argument("--holdout", default=""); ap.add_argument("--out", required=True)
ap.add_argument("--steps", type=int, default=30000); ap.add_argument("--batch", type=int, default=128); ap.add_argument("--lr", type=float, default=2e-4); ap.add_argument("--shuffle_val", action="store_true")
a = ap.parse_args(); hold = tuple(filter(None, a.holdout.split(",")))
rng = np.random.default_rng(0)
seqs = []
for f in sorted(sum([glob.glob(d + "/*.npz") for d in a.data], [])):
    if (os.path.basename(f).startswith(hold) and hold) or f.endswith(".skip.npz"):   # .skip.npz: make_prior_data.py's marker for a sequence it left out
        continue
    z = np.load(f); T = z["cam_T_cam_world"][::pm.STEP].astype(np.float64); J = z["hand_joints_world"][:, ::pm.STEP].astype(np.float64)
    if len(T) < pm.L + 1:
        continue
    K = z["cam_K"]; w, h = z["image_size"]
    jc = np.einsum("tij,htnj->htni", T[:, :3, :3], J) + T[None, :, None, :3, 3]
    uv = jc @ K.T; uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-6, 1e-6, uv[..., 2:])
    vis = ((uv[..., 0] >= 0) & (uv[..., 0] < w) & (uv[..., 1] >= 0) & (uv[..., 1] < h) & (jc[..., 2] > 0.05)).sum(2) >= 11
    seqs.append(dict(T=T, J=J, vis=vis, up=z["up_axis"].astype(np.float64), obj=z["obj_T_world"][:, ::pm.STEP, :3, 3].astype(np.float64), name=os.path.basename(f)))
if a.shuffle_val:                                           # validation from a random 2% of sequences, not the last files by name
    seqs = [seqs[i] for i in np.random.default_rng(1).permutation(len(seqs))]
n_val = max(2, len(seqs) // 50); val, train = seqs[-n_val:], seqs[:-n_val]
assert not any(s["name"].startswith(hold) for s in seqs) or not hold, "a held-out file was loaded"
print("%d training sequences, %d validation, held out prefixes %s; observed share %.2f" % (len(train), len(val), hold, np.mean([s["vis"].mean() for s in train])), flush=True)


def window(s, r):
    t0 = r.integers(0, len(s["T"]) - pm.L); sl = slice(t0, t0 + pm.L); obs = s["vis"][:, sl].copy()
    if r.random() < 0.5:
        n = int(r.integers(10, 60)); b = int(r.integers(0, pm.L - n)); obs[r.integers(0, 2), b:b + n] = False
    if r.random() < 0.1:
        obs[:] = obs & (r.random(obs.shape) > 0.3)
    obj = s["obj"][:, sl].copy()
    if r.random() < 0.3:                                   # sometimes one or both object slots are empty
        obj[r.integers(0, len(obj)):] = np.nan
    x, c, o = pm.features(s["T"][sl], s["J"][:, sl], obs, s["up"], obj)
    return x, c, o


def batch(pool, r, n):
    X, C, O = zip(*[window(pool[r.integers(0, len(pool))], r) for _ in range(n)])
    return [torch.from_numpy(np.stack(v)).cuda() for v in (X, C, O)]


model = pm.Denoiser().cuda(); opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01); ab = pm.alphas().cuda()
sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=a.steps, pct_start=0.05)
vr = np.random.default_rng(1); vb = [batch(val, vr, 64) for _ in range(4)]; t0 = time.time()
for step in range(1, a.steps + 1):
    x, c, o = batch(train, rng, a.batch)
    t = torch.randint(0, 1000, (len(x),), device="cuda"); e = torch.randn_like(x)
    xt = ab[t].sqrt()[:, None, None] * x + (1 - ab[t]).sqrt()[:, None, None] * e
    p = model(xt, t.float(), c)
    w = (1 + 3 * (1 - o))[:, :, :, None].expand(-1, -1, -1, 63).reshape(x.shape)
    loss = (w * (p - x) ** 2).mean() + (w[:, 1:] * ((p[:, 1:] - p[:, :-1]) - (x[:, 1:] - x[:, :-1])) ** 2).mean()
    opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sched.step()
    if step % 2000 == 0 or step == a.steps:
        model.eval(); errs = []
        for x, c, o in vb:
            xo = c[:, :, -pm.XD:]; s = pm.sample(model, c, xo, o, steps=25)
            d = (s - x).reshape(len(x), pm.L, 2, 21, 3).norm(dim=-1).mean(-1) / pm.XS * 1000          # mm, mean over joints
            errs.append(d[o == 0])
        model.train(); e = torch.cat(errs)
        print("step %d  loss %.4f  validation, unobserved hand-frames: mean joint error %.0f mm, median %.0f (%d)  %.0f s" % (step, loss.item(), e.mean(), e.median(), len(e), time.time() - t0), flush=True)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        torch.save(dict(model=model.state_dict(), holdout=hold, data=a.data, step=step, val_mm=float(e.mean())), a.out)
