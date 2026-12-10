"""Where the grasp lock's remaining error comes from, on the departures where the hand truly holds.

    python pipeline/analysis/lock_error_split.py [obj_pose_fp_<cond>.npz]      (from vision-pipeline/, on the Mac)
    HOLD_CLIP=clip_hawor_s6m ...   starts from that clip's hand, as in holding_signal.py

Same departures, truth and frames as holding_signal.py (true holding decision, true object).
The lock carries a starting wrist w0 (camera frame, last seen frame t0) with the object:
wrist(t) = M_t w0, M_t = T(t) T(t0)^-1. With g the true wrist, the error vector on frame t is exactly

    M_t (w0 - g0)   +   (M_t g0 - g_t)   [+ (Mest_t - M_t) w0 when the object poses are estimates]
    start error         the hand moving      the object-pose error
                        on the object

M_t is a rigid motion, so the first part keeps the length |w0 - g0| for the whole gap: an error in
the start cannot grow, and the hand's rotation never enters (only the wrist point is carried).
The second part is the oracle row of holding_signal.py. The script checks the identity numerically.

The start error is then split along the viewing ray of the hand and across it. The best any
slide along the ray could do is the scale s* = (g0.w0)/(w0.w0); |s* w0 - g0| is what is left.
"""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata
from fill_baselines import neighbours

W = 'outputs/oakink2-pilot'; BODY = W + '/body'; REF = 'scene_03__A004_da60be61'
CONTACT, WIN = 0.03, 15
POSE = sys.argv[1] if len(sys.argv) > 1 else ''
CLIP = os.environ.get('HOLD_CLIP', '')
SCALES = np.exp(np.linspace(np.log(0.6), np.log(1.6), 50))


def to_cam(T, p): return np.einsum('tij,tnj->tni', T[:, :3, :3], p) + T[:, None, :3, 3]
def obj_cam(T_co, pts): return pts @ T_co[:3, :3].T + T_co[:3, 3]
def mind(hand, P): return float(np.linalg.norm(hand[:, None] - P[None], axis=2).min())
def n(v): return float(np.linalg.norm(v))


def snap_scale(hand, P):
    h = hand[None] * SCALES[:, None, None]
    return float(SCALES[int(np.linalg.norm(h[:, :, None] - P[None, None, ::4], axis=3).min((1, 2)).argmin())])


def ray_split(w, g):
    """(along the ray of w, across it, best scale) of the error w - g, metres."""
    s = float(g @ w / (w @ w)); return abs(1 - s) * n(w), n(s * w - g), s


deps, rows, wdef, back = [], [], [], {k: [] for k in range(WIN + 1)}
for d in sorted(glob.glob(W + '/scene_*')):
    s = os.path.basename(d)
    if s == REF or not os.path.exists(BODY + '/%s/hawor/joints.npz' % s): continue
    gt = np.load(d + '/gt.npz'); bg = np.load(d + '/body_gt.npz'); obj = np.load(d + '/obj_gt.npz', allow_pickle=True)
    wr = np.load(BODY + '/%s/hawor/wrist.npz' % s); res = np.load(BODY + '/%s/hawor/joints.npz' % s, allow_pickle=True); fr = np.load(BODY + '/%s/hawor/frame.npz' % s)
    meta, a = clipdata.load(d + '/' + (CLIP or str(fr['clip']))); Tsrc = np.linalg.inv(a['cam_T_world_cam'])
    Tcw = gt['cam_T_cam_world']; g = to_cam(Tcw, bg['body_joints_world'].astype(float))
    hw = np.stack([to_cam(Tsrc, np.nan_to_num(a['hand_joints'][h])) for h in (0, 1)])
    hg = np.stack([to_cam(Tcw, np.nan_to_num(gt['hand_joints_world'][h])) for h in (0, 1)])
    hw_ok = np.isfinite(a['hand_joints']).all((2, 3)); hg_ok = np.isfinite(gt['hand_joints_world']).all((2, 3))
    T_co = np.einsum('tij,otjk->otik', Tcw, obj['obj_T_world']); pts = obj['obj_points']; O = len(T_co)
    ok = np.isfinite(T_co).all((2, 3))
    T_e = None
    if POSE:
        if not os.path.exists(d + '/' + POSE): continue
        po = np.load(d + '/' + POSE); T_e = np.full_like(T_co, np.nan); T_e[:, :po['T_cam_obj'].shape[1]] = po['T_cam_obj']
    valid = res['frame_valid'] & np.isfinite(g).all((1, 2)); vis = wr['visible']
    for h in (0, 1):
        both = hg_ok[h] & np.isfinite(g[:, 20 + h]).all(1)
        wdef += list(np.linalg.norm(hg[h, both, 0] - g[both, 20 + h], axis=1) * 1000)
        last, nxt = neighbours(vis[:, h]); un = np.where(valid & ~vis[:, h])[0]
        for t0 in sorted({int(last[t]) for t in un if last[t] >= 0}):
            if not (hw_ok[h, t0] and hg_ok[h, t0] and np.isfinite(g[t0]).all()): continue
            dt = {o: mind(hg[h, t0], obj_cam(T_co[o, t0], pts[o])) for o in range(O) if ok[o, t0]}
            if not dt: continue
            o = min(dt, key=lambda k: dt[k])
            if dt[o] >= CONTACT: continue
            ts = [int(t) for t in un if last[t] == t0 and ok[o, t]]
            if not ts: continue
            g0 = g[t0, 20 + h]; w0 = hw[h, t0, 0]; P0 = obj_cam(T_co[o, t0], pts[o]); Ti0 = np.linalg.inv(T_co[o, t0])
            ssnap = snap_scale(hw[h, t0], P0); al, ac, sbest = ray_split(w0, g0)
            # start from the last WIN seen frames: each frame's slid wrist, put in the object's frame, median
            seen = [t for t in range(max(0, t0 - WIN), t0 + 1) if vis[t, h] and hw_ok[h, t] and ok[o, t]]
            loc = np.array([np.linalg.inv(T_co[o, t])[:3, :3] @ (hw[h, t, 0] * snap_scale(hw[h, t], obj_cam(T_co[o, t], pts[o]))) + np.linalg.inv(T_co[o, t])[:3, 3] for t in seen])
            wwin = T_co[o, t0, :3, :3] @ np.median(loc, 0) + T_co[o, t0, :3, 3]
            starts = dict(placed=w0, slid=w0 * ssnap, best_ray=w0 * sbest, window=wwin)
            dep = dict(s=s, h=h, t0=t0, n=len(ts), along=al * 1000, across=ac * 1000, seen=len(seen),
                       **{'e0_' + k: n(v - g0) * 1000 for k, v in starts.items()})
            al2, ac2, _ = ray_split(w0 * ssnap, g0); dep['slid_along'] = al2 * 1000; dep['slid_across'] = ac2 * 1000
            deps.append(dep)
            for k in range(WIN + 1):                    # HaWoR's wrist error k frames before the hand leaves
                t = t0 - k
                if t >= 0 and vis[t, h] and hw_ok[h, t] and np.isfinite(g[t, 20 + h]).all() and ok[o, t]:
                    a_, c_, _ = ray_split(hw[h, t, 0], g[t, 20 + h])
                    wsn = hw[h, t, 0] * snap_scale(hw[h, t], obj_cam(T_co[o, t], pts[o]))
                    back[k].append((n(hw[h, t, 0] - g[t, 20 + h]) * 1000, a_ * 1000, c_ * 1000, n(wsn - g[t, 20 + h]) * 1000, len(deps) - 1))
            for t in ts:
                M = T_co[o, t] @ Ti0; hand_moved = M[:3, :3] @ g0 + M[:3, 3] - g[t, 20 + h]
                r = dict(dep=len(deps) - 1, s=s, moved=n(hand_moved) * 1000)
                for k, v in starts.items():
                    e = M[:3, :3] @ v + M[:3, 3] - g[t, 20 + h]; r[k] = n(e) * 1000
                    assert abs(n(e - hand_moved) - n(v - g0)) < 1e-6          # the identity: the start part keeps its length
                if T_e is not None and np.isfinite(T_e[o, t]).all() and np.isfinite(T_e[o, t0]).all():
                    Me = T_e[o, t] @ np.linalg.inv(T_e[o, t0])
                    for k in ('placed', 'slid'):
                        v = starts[k]; r['est_' + k] = n(Me[:3, :3] @ v + Me[:3, 3] - g[t, 20 + h]) * 1000
                    r['pose_term'] = n((Me[:3, :3] - M[:3, :3]) @ starts['slid'] + Me[:3, 3] - M[:3, 3]) * 1000
                rows.append(r)

D = np.array([r['dep'] for r in rows]); Q = np.array([r['s'] for r in rows]); names = sorted(set(Q))
col = lambda k: np.array([r.get(k, np.nan) for r in rows])  # noqa: E731
dcol = lambda k: np.array([d[k] for d in deps])  # noqa: E731
nf = dcol('n')


def boot(v, m=None, B=2000):
    m = np.ones(len(v), bool) if m is None else m
    rng = np.random.default_rng(0); su = np.array([v[(Q == q) & m].sum() for q in names]); c = np.array([((Q == q) & m).sum() for q in names])
    k = rng.integers(0, len(names), (B, len(names))); me = su[k].sum(1) / np.maximum(c[k].sum(1), 1)
    return np.percentile(me, 2.5), np.percentile(me, 97.5)


print('hand clip:', CLIP or "the body run's (clip_hawor_s6)", '| object poses for the last table:', POSE or 'none')
print('%d true-hold departures, %d unseen frames after them, %d sequences' % (len(deps), len(rows), len(names)))
wdef = np.array(wdef)
print('wrist definition: hand-label joint 0 against the body-label wrist the errors are scored on, on %d frames: mean %.1f mm, median %.1f, 95%% under %.1f' % (
    len(wdef), wdef.mean(), np.median(wdef), np.percentile(wdef, 95)))

print('\nLock error on those frames by starting wrist, mean (median) mm; "start" is |w0 - g0|, constant through a gap')
print('  %-34s %14s %14s' % ('', 'lock error', 'start part'))
for k, lab in (('placed', 'as HaWoR placed it'), ('slid', 'slid onto the object'), ('best_ray', 'best possible slide along the ray'), ('window', 'slid, median of last %d seen frames' % WIN)):
    e0 = dcol('e0_' + k)[D]; lo, hi = boot(col(k))
    print('  %-34s %5.0f (%4.0f) [%3.0f-%3.0f]   %5.0f (%4.0f)' % (lab, col(k).mean(), np.median(col(k)), lo, hi, e0.mean(), np.median(e0)))
print('  %-34s %5.0f (%4.0f)   the hand moving on the object: the true-hand row' % ('start part zero', col('moved').mean(), np.median(col('moved'))))
for k, lab in (('window', 'window start'), ('best_ray', 'best slide')):
    df = col(k) - col('slid'); lo, hi = boot(df)
    print('  %s minus slid, same frames: %+.0f mm (95%% interval over sequences %+.0f to %+.0f)' % (lab, df.mean(), lo, hi))

print('\nThe start error at t0, frame-weighted mean (median over departures) mm')
for a_, lab in ((dcol('e0_placed'), 'as placed: total'), (dcol('along'), 'as placed: along the ray'), (dcol('across'), 'as placed: across the ray'),
                (dcol('e0_slid'), 'slid: total'), (dcol('slid_along'), 'slid: along the ray'), (dcol('slid_across'), 'slid: across the ray')):
    print('  %-28s %5.0f (%4.0f)' % (lab, (a_ * nf).sum() / nf.sum(), np.median(a_)))

print('\nWhere the mean comes from (slid start):')
tot = np.array([col('slid')[D == i].sum() for i in range(len(deps))]); order = np.argsort(-tot); cum = np.cumsum(tot[order]) / tot.sum()
print('  %d of %d departures carry half the summed error, %d carry 80%%' % ((cum < 0.5).sum() + 1, len(deps), (cum < 0.8).sum() + 1))
for lo_, hi_ in ((1, 5), (5, 15), (15, 30), (30, 10 ** 6)):
    m = (nf >= lo_) & (nf < hi_); fm = m[D]
    if fm.any():
        print('  gaps of %3d to %-7s frames: %3d departures, %4d frames: slid %4.0f = start %4.0f and hand moving %4.0f (alone); best slide %4.0f; window %4.0f' % (
            lo_, hi_ - 1 if hi_ < 10 ** 6 else 'more', m.sum(), fm.sum(), col('slid')[fm].mean(), dcol('e0_slid')[D][fm].mean(), col('moved')[fm].mean(), col('best_ray')[fm].mean(), col('window')[fm].mean()))
print('  worst ten departures: frames, start error slid, hand-moving part')
for i in order[:10]:
    print('    %-28s hand %d t0 %4d  frames %3d  start %4.0f  moved %4.0f  seen in window %2d' % (deps[i]['s'], deps[i]['h'], deps[i]['t0'], nf[i], deps[i]['e0_slid'], col('moved')[D == i].mean(), deps[i]['seen']))

print('\nHaWoR wrist error k frames before the hand leaves view, over departures with a seen frame there: median mm (mean)')
print('   k    n   as placed      along     across       slid')
for k in (0, 1, 2, 3, 5, 8, 10, 15):
    b = np.array(back[k])
    if len(b):
        print('  %2d %4d  %4.0f (%4.0f)  %4.0f (%4.0f)  %4.0f (%4.0f)  %4.0f (%4.0f)' % (k, len(b), np.median(b[:, 0]), b[:, 0].mean(), np.median(b[:, 1]), b[:, 1].mean(), np.median(b[:, 2]), b[:, 2].mean(), np.median(b[:, 3]), b[:, 3].mean()))
ids = set.intersection(*[set(np.array(back[k])[:, 4].astype(int)) for k in (0, 5, 10)])
print('  the same %d departures at k = 0, 5, 10 (slid, median): %s' % (len(ids), '  '.join('%.0f' % np.median([x[3] for x in back[k] if x[4] in ids]) for k in (0, 5, 10))))

if POSE:
    m = np.isfinite(col('est_slid'))
    print('\nWith the estimated object poses (%d of %d frames have one at both ends), mean (median) mm, same frames' % (m.sum(), len(rows)))
    for k, lab in (('slid', 'slid start, true object motion'), ('est_slid', 'slid start, estimated object motion'), ('pose_term', 'the object-pose part alone'), ('moved', 'the hand-moving part alone')):
        print('  %-38s %5.0f (%4.0f)' % (lab, col(k)[m].mean(), np.median(col(k)[m])))
    print('  (the slide here uses the true object at t0; holding_signal.py slides onto the estimated one)')
