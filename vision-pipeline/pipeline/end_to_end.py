"""End-to-end: stages 1, 2, 6, 4 and 5 chained on their own estimates, and the final hands and objects scored.

    python pipeline/end_to_end.py <obj_pose_fp_<cond>.npz> [root=outputs/oakink2-pilot]      (from vision-pipeline/, on the Mac)

Protocol: project doc, stage E, "End-to-end on OakInk2". Per sequence the chain reads the stage 6 clip
(camera path, hands) and a stage 4 pose file. Stage 5 here: on a frame where a hand is not observed,
take the last observed frame t0, pick the object the hand comes nearest to after sliding along its
viewing ray; if that distance is under a threshold (fitted on the other scenes) the slid hand is
carried with the object, otherwise the wrist goes to the resting constant (the median true unseen
wrist of the other sequences) with the last observed hand's shape. `chain()` reads no ground truth
of its own sequence unless a swap asks for it.

Swaps (one at a time, for the attribution table): cam = true camera path, hand = true hand on the
frames HaWoR observed, obj = true object poses, hold = true holding decision and object.
Scored on every hand-frame with a true hand: mean joint error and wrist error in the camera frame,
W-MPJPE (100-frame segments aligned on the first two frames), split by the true hand in or out of
the image. Objects: centre error in the camera frame.
"""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); sys.path.insert(0, 'pipeline/analysis')
import clipdata, world_metrics  # noqa: E402
from fill_baselines import neighbours  # noqa: E402
from eval_obj_pose import errors  # noqa: E402

POSE = sys.argv[1]; W = sys.argv[2] if len(sys.argv) > 2 else 'outputs/oakink2-pilot'
REF = 'scene_03__A004_da60be61'; CLIP = 'clip_hawor_s6'; CONTACT = 0.03
SCALES = np.exp(np.linspace(np.log(0.6), np.log(1.6), 50))


def to_cam(T, p): return np.einsum('tij,tnj->tni', T[:, :3, :3], p) + T[:, None, :3, 3]


def obj_cam(T_co, pts): return pts @ T_co[:3, :3].T + T_co[:3, 3]


def snap(hand, P):
    d = np.linalg.norm((hand[None] * SCALES[:, None, None])[:, :, None] - P[None, None, ::4], axis=3).min((1, 2))
    k = int(d.argmin()); return float(d[k]), float(SCALES[k])


def load(d):
    s = os.path.basename(d); gt = np.load(d + '/gt.npz'); obj = np.load(d + '/obj_gt.npz', allow_pickle=True)
    _, a = clipdata.load(d + '/' + CLIP); Tsrc = np.linalg.inv(a['cam_T_world_cam']); Tcw = gt['cam_T_cam_world']
    q = dict(s=s, scene=s.split('__')[0], T=len(Tcw), Twc_est=a['cam_T_world_cam'], Twc_true=np.linalg.inv(Tcw))
    q['hw'] = np.stack([to_cam(Tsrc, np.nan_to_num(a['hand_joints'][h])) for h in (0, 1)])
    q['seen'] = (a['hand_source'] >= clipdata.OBSERVED_FROM) & np.isfinite(a['hand_joints']).all((2, 3))
    q['hg'] = np.stack([to_cam(Tcw, np.nan_to_num(gt['hand_joints_world'][h])) for h in (0, 1)])
    q['hg_ok'] = np.isfinite(gt['hand_joints_world']).all((2, 3))
    uv = np.einsum('tij,htnj->htni', gt['cam_K'], q['hg']); uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-9, 1e-9, uv[..., 2:])
    Wd, H = 2 * gt['cam_K'][0, 0, 2], 2 * gt['cam_K'][0, 1, 2]
    q['inview'] = ((uv[..., 0] >= 0) & (uv[..., 0] < Wd) & (uv[..., 1] >= 0) & (uv[..., 1] < H) & (q['hg'][..., 2] > 0)).any(2) & q['hg_ok']
    q['T_true'] = np.einsum('tij,otjk->otik', Tcw, obj['obj_T_world']); q['pts'] = obj['obj_points']
    q['T_est'] = np.full_like(q['T_true'], np.nan)
    if os.path.exists(d + '/' + POSE):
        po = np.load(d + '/' + POSE); assert [str(x) for x in po['obj_ids']] == [str(x) for x in obj['obj_ids']]
        q['T_est'][:, :po['T_cam_obj'].shape[1]] = po['T_cam_obj']; q['vis_px'] = po['vis_px']
    else:
        q = None
    return q


def departures(q, swaps):
    """Per hand, per unseen frame: (h, t, t0, object, dsnap, scale). Uses only the chain's inputs unless swapped."""
    hw = np.where(q['seen'][..., None, None] & q['hg_ok'][..., None, None], q['hg'], q['hw']) if 'hand' in swaps else q['hw']
    To = q['T_true'] if 'obj' in swaps else q['T_est']; ok = np.isfinite(To).all((2, 3)); out = []
    for h in (0, 1):
        last, _ = neighbours(q['seen'][h]); cache = {}
        for t in np.where(~q['seen'][h])[0]:
            t0 = int(last[t])
            if t0 < 0: out.append((h, int(t), -1, -1, np.inf, 1.0)); continue
            if t0 not in cache:
                if 'hold' in swaps:      # the truly touched object, if any
                    okt = np.isfinite(q['T_true'][:, t0]).all((1, 2))
                    dt = {o: np.linalg.norm(q['hg'][h, t0][:, None] - obj_cam(q['T_true'][o, t0], q['pts'][o])[None], axis=2).min() for o in np.where(okt)[0]} if q['hg_ok'][h, t0] else {}
                    o = min(dt, key=dt.get) if dt else -1
                    if o >= 0 and (dt[o] >= CONTACT or not ok[o, t0]): o = -1
                    cache[t0] = (o, 0.0 if o >= 0 else np.inf, snap(hw[h, t0], obj_cam(To[o, t0], q['pts'][o]))[1] if o >= 0 else 1.0)
                else:
                    sn = {o: snap(hw[h, t0], obj_cam(To[o, t0], q['pts'][o])) for o in np.where(ok[:, t0])[0]}
                    o = min(sn, key=lambda k: sn[k][0]) if sn else -1
                    cache[t0] = (o, sn[o][0], sn[o][1]) if o >= 0 else (-1, np.inf, 1.0)
            out.append((h, int(t), t0) + cache[t0])
    return hw, To, ok, out


_DEPS = {}


def chain(q, swaps, thr, rest):
    """Final hands in the camera frame (2, T, 21, 3) and a per-frame label: 0 observed, 1 lock, 2 constant."""
    key = (q['s'], frozenset(swaps))
    if key not in _DEPS: _DEPS[key] = departures(q, swaps)      # the slide search is the slow part; it does not depend on the threshold
    hw, To, ok, deps = _DEPS[key]
    H = hw.copy(); lab = np.zeros(q['seen'].shape, int)
    for h, t, t0, o, ds, sc in deps:
        if o >= 0 and ds <= thr and ok[o, t]:
            M = To[o, t] @ np.linalg.inv(To[o, t0]); H[h, t] = (hw[h, t0] * sc) @ M[:3, :3].T + M[:3, 3]; lab[h, t] = 1
        else:
            if t0 >= 0: shape = hw[h, t0] - hw[h, t0, 0]
            else:
                later = np.where(q['seen'][h, t:])[0]; shape = hw[h, t + later[0]] - hw[h, t + later[0], 0] if len(later) else np.zeros((21, 3))
            H[h, t] = rest[h] + shape; lab[h, t] = 2
    return H, lab


def hand_rows(q, H, Twc):
    """Per hand-frame: joint error cam, wrist error cam, W-MPJPE; NaN where there is no true hand."""
    e = np.where(q['hg_ok'], np.linalg.norm(H - q['hg'], axis=3).mean(2) * 1000, np.nan)
    w = np.where(q['hg_ok'], np.linalg.norm(H[:, :, 0] - q['hg'][:, :, 0], axis=2) * 1000, np.nan)
    Wm = np.full(e.shape, np.nan)
    for h in (0, 1):
        g = to_cam(q['Twc_true'], q['hg'][h]); g[~q['hg_ok'][h]] = np.nan
        Wm[h] = world_metrics.segment_errors(g, to_cam(Twc, H[h]), first_frames=2, with_scale=False)
    return e, w, Wm


S = [q for q in (load(d.rstrip('/')) for d in sorted(glob.glob(W + '/*__*/')) if os.path.basename(d.rstrip('/')) != REF and os.path.exists(d + CLIP)) if q is not None]
names = [q['s'] for q in S]; scenes = sorted({q['scene'] for q in S})
print('%s, object poses %s: %d sequences' % (W, POSE, len(S)))


def rest_for(q):
    if q['s'] not in _REST: _REST[q['s']] = _rest(q)
    return _REST[q['s']]


_REST = {}


def _rest(q):
    return [np.median(np.concatenate([p['hg'][h][p['hg_ok'][h] & ~p['seen'][h], 0] for p in S if p['s'] != q['s']]), axis=0) for h in (0, 1)]


def fit_thr(train, swaps):
    """The dsnap threshold that minimises mean wrist error on the unseen frames of the training sequences."""
    if 'hold' in swaps: return 1.0
    best = (np.inf, 0.0)
    for thr in (0.0, 0.002, 0.005, 0.01, 0.015, 0.02, 0.03, 0.05, 0.08):
        v = []
        for p in train:
            H, lab = chain(p, swaps, thr, rest_for(p)); m = (lab > 0) & p['hg_ok']
            v.append(np.linalg.norm(H[:, :, 0] - p['hg'][:, :, 0], axis=2)[m])
        e = np.concatenate(v).mean()
        if e < best[0]: best = (e, thr)
    return best[1]


def run(swaps, label):
    rows = []
    thr = {sc: fit_thr([p for p in S if p['scene'] != sc], swaps) for sc in scenes}
    for k, q in enumerate(S):
        H, lab = chain(q, swaps, thr[q['scene']], rest_for(q))
        e, w, Wm = hand_rows(q, H, q['Twc_true'] if 'cam' in swaps else q['Twc_est'])
        rows.append((e, w, Wm, lab, q['inview'], np.full(e.shape, k)))
    return label, rows, thr


def baseline(clip, label):
    rows = []
    for k, q in enumerate(S):
        _, a = clipdata.load('%s/%s/%s' % (W, q['s'], clip)); Tsrc = np.linalg.inv(a['cam_T_world_cam'])
        H = np.stack([to_cam(Tsrc, np.nan_to_num(a['hand_joints'][h])) for h in (0, 1)]); H[~np.isfinite(a['hand_joints']).all((2, 3))] = np.nan
        e, w, Wm = hand_rows(q, H, a['cam_T_world_cam'])
        rows.append((e, w, Wm, np.where(q['seen'], 0, 2), q['inview'], np.full(e.shape, k)))
    return label, rows, None


def cat(rows, i): return np.concatenate([r[i].ravel() for r in rows])


def show(res, ref=None):
    label, rows, thr = res; e, w, Wm, lab, inv, sq = (cat(rows, i) for i in range(6)); have = np.isfinite(cat(rows, 0)) | np.isnan(cat(rows, 0))
    truth = np.concatenate([q['hg_ok'].ravel() for q in S]); inv = inv > 0
    f = lambda v, m: '%4.0f' % np.nanmean(v[m & truth]) if (m & truth & np.isfinite(v)).any() else '   -'  # noqa: E731
    line = '  %-44s | all: joints %s wrist %s W %s | in view (%d): %s %s %s | out of view (%d): %s %s %s | no estimate %4.1f%% | lock on %4.1f%% of frames' % (
        label, f(e, truth), f(w, truth), f(Wm, truth), (inv & truth).sum(), f(e, inv), f(w, inv), f(Wm, inv), (~inv & truth).sum(), f(e, ~inv), f(w, ~inv), f(Wm, ~inv),
        100 * (truth & ~np.isfinite(e)).sum() / truth.sum(), 100 * (lab == 1)[truth].mean())
    if ref is not None:
        e0 = cat(ref[1], 0); m = truth & np.isfinite(e) & np.isfinite(e0); d = (e - e0)
        rng = np.random.default_rng(0); ks = np.arange(len(S)); sums = np.array([d[m & (sq == k)].sum() for k in ks]); cnt = np.array([(m & (sq == k)).sum() for k in ks])
        b = rng.integers(0, len(ks), (2000, len(ks))); bs = sums[b].sum(1) / cnt[b].sum(1)
        line += ' | joints against %s on shared frames: %+.0f (%+.0f to %+.0f)' % (ref[0].strip(), d[m].mean(), *np.percentile(bs, [2.5, 97.5]))
    print(line)
    return res


print('hands, mm; every hand-frame with a true hand (%d)' % sum(q['hg_ok'].sum() for q in S))
b1 = show(baseline('clip_hawor', 'HaWoR as released, its infiller'))
b2 = show(baseline('clip_hawor_interp', 'HaWoR, blend fill'))
full = show(run(set(), 'the chain, all estimated'), b1); show(full, b2)
print('  thresholds on the nearness after the slide, by held-out scene:', full[2])
print('one stage replaced by ground truth:')
for sw, lab in (({'cam'}, 'true camera path'), ({'hand'}, 'true hand on observed frames'), ({'obj'}, 'true object poses'), ({'hold'}, 'true holding decision'), ({'hold', 'obj'}, 'true decision and true object poses'), ({'hand', 'obj', 'hold'}, 'true hand, objects and decision')):
    show(run(sw, lab), full)

print('objects (stage 4, %s), camera frame, object-frames with a true pose and 300 visible pixels' % POSE)
c, n_all, n_no = [], 0, 0
for q in S:
    for o in range(len(q['pts'])):
        m = np.isfinite(q['T_true'][o]).all((1, 2)) & (q['vis_px'][o][:q['T']] >= 300) if q['vis_px'].shape[1] >= q['T'] else None
        if m is None: m = np.zeros(q['T'], bool); m[:q['vis_px'].shape[1]] = np.isfinite(q['T_true'][o, :q['vis_px'].shape[1]]).all((1, 2)) & (q['vis_px'][o] >= 300)
        has = np.isfinite(q['T_est'][o]).all((1, 2)); n_all += m.sum(); n_no += (m & ~has).sum()
        if (m & has).any(): c.append(errors(q['T_est'][o][m & has], q['T_true'][o][m & has], q['pts'][o][::4].astype(np.float64))['c'])
c = np.concatenate(c) if c else np.zeros(0)
if len(c): print('  centre error median %.0f mm, mean %.0f | within 20 mm %.1f%% | no pose on %.1f%% of %d object-frames' % (np.median(c), c.mean(), 100 * (c < 20).mean(), 100 * n_no / max(n_all, 1), n_all))
