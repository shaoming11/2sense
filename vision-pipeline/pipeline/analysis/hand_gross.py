"""Gross hand failures: how common, and do three tests that read no ground truth catch them?

    python pipeline/analysis/hand_gross.py outputs/oakink2-pilot [clip_hawor_s6]      (from vision-pipeline/, on the Mac)

Protocol: project doc, stage 2, "Catching gross hand failures". Every hand-frame the clip marks as
observed (hand_source >= OBSERVED_FROM) with a true wrist. Wrist error in the camera frame.
    flicker   the frame is in a run of fewer than RUN consecutive observed frames
    reach     the wrist is more than REACH m from the camera
    speed     the wrist moves more than SPEED m/s against a neighbouring observed frame
`trusted(a, fps)` is what holding_signal.py imports for its "from last trusted frame" rows.
"""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata

RUN, REACH, SPEED, GROSS = 5, 0.80, 1.5, 150.0


def tests(a, fps, run=RUN, reach=REACH, speed=SPEED):
    """(flicker, reach, speed) bool (2, T) for a clip's arrays; False where the hand is not observed."""
    obs = (a['hand_source'] >= clipdata.OBSERVED_FROM) & np.isfinite(a['hand_joints']).all((2, 3))
    Tsrc = np.linalg.inv(a['cam_T_world_cam'])
    w = np.einsum('tij,htj->hti', Tsrc[:, :3, :3], np.nan_to_num(a['hand_joints'][:, :, 0])) + Tsrc[None, :, :3, 3]   # wrist, camera frame
    fl, rc, sp = (np.zeros(obs.shape, bool) for _ in range(3))
    for h in (0, 1):
        o = obs[h]; T = len(o); t = 0
        while t < T:
            if not o[t]:
                t += 1; continue
            e = t
            while e < T and o[e]: e += 1
            fl[h, t:e] = (e - t) < run
            if e - t > 1:
                v = np.linalg.norm(np.diff(w[h, t:e], axis=0), axis=1) * fps
                sp[h, t:e - 1] |= v > speed; sp[h, t + 1:e] |= v > speed
            t = e
        rc[h] = o & (np.linalg.norm(w[h], axis=1) > reach)
    return fl & obs, rc, sp, obs, w


def trusted(a, fps):
    fl, rc, sp, obs, _ = tests(a, fps)
    return obs & ~(fl | rc | sp)


if __name__ == '__main__':
    W = sys.argv[1]; CLIP = sys.argv[2] if len(sys.argv) > 2 else 'clip_hawor_s6'
    rows = []          # err, in_view, flicker, reach, speed, run-length, dist, speed value, seq index
    E, V, SEQ, FEAT = [], [], [], {}
    sweeps = {('run', r): [] for r in (2, 3, 5, 8, 12)} | {('reach', r): [] for r in (0.6, 0.7, 0.8, 0.9)} | {('speed', r): [] for r in (0.75, 1.0, 1.5, 2.0, 3.0)}
    base = []
    names = []
    for d in sorted(glob.glob(W + '/*__*/')):
        d = d.rstrip('/')
        if not os.path.exists(d + '/' + CLIP) or not os.path.exists(d + '/gt.npz'): continue
        gt = np.load(d + '/gt.npz'); _, a = clipdata.load(d + '/' + CLIP); fps = float(gt['fps'])
        fl, rc, sp, obs, w = tests(a, fps)
        Tcw = gt['cam_T_cam_world']
        g = np.einsum('tij,htnj->htni', Tcw[:, :3, :3], gt['hand_joints_world']) + Tcw[None, :, None, :3, 3]
        uv = np.einsum('tij,htnj->htni', gt['cam_K'], g); uv = uv[..., :2] / uv[..., 2:]
        Wd, H = 2 * gt['cam_K'][0, 0, 2], 2 * gt['cam_K'][0, 1, 2]
        inv = ((uv[..., 0] >= 0) & (uv[..., 0] < Wd) & (uv[..., 1] >= 0) & (uv[..., 1] < H) & (g[..., 2] > 0)).any(2)
        ok = obs & np.isfinite(g[:, :, 0]).all(2)
        err = np.linalg.norm(w - g[:, :, 0], axis=2) * 1000
        k = len(names); names.append(os.path.basename(d))
        base.append(np.c_[err[ok], inv[ok], fl[ok], rc[ok], sp[ok], np.full(ok.sum(), k)])
        for (kind, val) in sweeps:
            f2, r2, s2, _, _ = tests(a, fps, **{kind: val})
            sweeps[(kind, val)].append({'run': f2, 'reach': r2, 'speed': s2}[kind][ok])
    B = np.concatenate(base); err, inv, fl, rc, sp, sq = B.T; inv, fl, rc, sp = inv > 0, fl > 0, rc > 0, sp > 0
    gross = err > GROSS
    print('%s, %s: %d sequences, %d observed hand-frames with a true wrist' % (W, CLIP, len(names), len(err)))
    print('wrist error mean %.0f mm, median %.0f | gross (over %d mm): %.2f%% of frames, carrying %.0f%% of the summed error | no true joint inside the image on %.2f%% of frames; of the gross frames, %.0f%%' % (
        err.mean(), np.median(err), GROSS, 100 * gross.mean(), 100 * err[gross].sum() / err.sum(), 100 * (~inv).mean(), 100 * (~inv)[gross].mean()))
    print('gross frames by sequence:', ', '.join('%s %d' % (names[int(k)][-8:], gross[sq == k].sum()) for k in np.unique(sq[gross])))

    def line(name, f):
        print('  %-34s flags %5.2f%% of frames | of flagged, gross %5.1f%% (mean error %4.0f mm) | of gross, flagged %5.1f%% | mean error on the frames kept %5.1f mm (all %5.1f)' % (
            name, 100 * f.mean(), 100 * gross[f].mean() if f.any() else np.nan, err[f].mean() if f.any() else np.nan, 100 * f[gross].mean() if gross.any() else np.nan, err[~f].mean(), err.mean()))

    print('tests at the protocol values (run under %d frames, reach over %.2f m, speed over %.1f m/s):' % (RUN, REACH, SPEED))
    line('flicker', fl); line('reach', rc); line('speed', sp); line('any', fl | rc | sp)
    print('sweep, one test at a time:')
    for (kind, val), parts in sweeps.items():
        line('%s %s' % (kind, val), np.concatenate(parts) > 0)
