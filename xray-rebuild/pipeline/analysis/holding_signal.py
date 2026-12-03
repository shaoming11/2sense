"""Which hand is holding which object when it goes out of view? Rules scored against the truth.

    python pipeline/analysis/holding_signal.py            (from xray-rebuild/, on the Mac)

Protocol: project doc, stage 5, "The 'is holding' signal". True object poses throughout; HaWoR's
hand after stage 6; camera frame; the unseen hand-frames of eval_body's HaWoR condition.

A departure is (sequence, hand, t0): seen at t0, unseen on the frames that follow. For each one the
candidate object is the one HaWoR's hand comes nearest to once the hand may slide along its viewing
ray (HaWoR's depth is several cm off, its direction is not). Features of a departure:
    d3        nearest joint-to-surface distance as HaWoR placed the hand, m
    dsnap     the same after the best slide along the ray;  slide = |log of that scale|
    move      how far the object's centre moved in the world over the WIN frames before t0, m
    rel       how far the wrist moved relative to the object over those frames (rms), m
    close     mean fingertip-to-wrist distance over wrist-to-middle-knuckle distance (small = closed)
    other     the other hand's snapped distance to the same object at t0 (1 if unseen)
    after     how far the object moved in the world while the hand was unseen, m
    dnext     snapped distance to the same object when the hand is next seen (1 if never)
`after` and `dnext` look ahead, which an offline pipeline may do.
Every threshold and the logistic model are fitted on three scenes and applied to the fourth.
"""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata
from fill_baselines import neighbours

W = 'outputs/oakink2-pilot'; BODY = W + '/body'; REF = 'scene_03__A004_da60be61'
CONTACT, CARRIED, WIN = 0.03, 0.05, 15
SCALES = np.exp(np.linspace(np.log(0.6), np.log(1.6), 50))
TIPS, MCP = [4, 8, 12, 16, 20], 9
FEATS = ['d3', 'dsnap', 'slide', 'move', 'rel', 'close', 'other', 'after', 'dnext']


def to_cam(T, p): return np.einsum('tij,tnj->tni', T[:, :3, :3], p) + T[:, None, :3, 3]


def obj_cam(T_co, pts): return pts @ T_co[:3, :3].T + T_co[:3, 3]


def mind(hand, P): return float(np.linalg.norm(hand[:, None] - P[None], axis=2).min())


def snap(hand, P):
    """Best slide of the hand along its viewing ray toward the surface points P: (distance, scale)."""
    h = hand[None] * SCALES[:, None, None]                                   # (S,21,3)
    d = np.linalg.norm(h[:, :, None] - P[None, None, ::4], axis=3).min((1, 2))
    k = int(d.argmin())
    return float(d[k]), float(SCALES[k])


deps, frames = [], []      # departures; unseen hand-frames (dicts)
n_unseen = 0
S = {}
for d in sorted(glob.glob(W + '/scene_*')):
    s = os.path.basename(d)
    if s == REF or not os.path.exists(BODY + '/%s/hawor/joints.npz' % s): continue
    gt = np.load(d + '/gt.npz'); bg = np.load(d + '/body_gt.npz'); obj = np.load(d + '/obj_gt.npz', allow_pickle=True)
    wr = np.load(BODY + '/%s/hawor/wrist.npz' % s); res = np.load(BODY + '/%s/hawor/joints.npz' % s, allow_pickle=True); fr = np.load(BODY + '/%s/hawor/frame.npz' % s)
    meta, a = clipdata.load(d + '/' + str(fr['clip'])); Tsrc = np.linalg.inv(a['cam_T_world_cam'])
    Tcw = gt['cam_T_cam_world']; g = to_cam(Tcw, bg['body_joints_world'].astype(float))
    Minv = np.linalg.inv(fr['M']); pred = to_cam(Tsrc, res['joints'].astype(float) @ Minv[:3, :3].T + Minv[:3, 3])
    hw = np.stack([to_cam(Tsrc, np.nan_to_num(a['hand_joints'][h])) for h in (0, 1)])
    hg = np.stack([to_cam(Tcw, np.nan_to_num(gt['hand_joints_world'][h])) for h in (0, 1)])
    hw_ok = np.isfinite(a['hand_joints']).all((2, 3)); hg_ok = np.isfinite(gt['hand_joints_world']).all((2, 3))
    oT = obj['obj_T_world']; T_co = np.einsum('tij,otjk->otik', Tcw, oT); pts = obj['obj_points']; O = len(oT)
    o_ok = np.isfinite(T_co).all((2, 3))
    centre = np.stack([np.einsum('tij,j->ti', oT[o, :, :3, :3], pts[o].mean(0)) + oT[o, :, :3, 3] for o in range(O)])   # world
    valid = res['frame_valid'] & np.isfinite(g).all((1, 2)); vis = wr['visible']; T = len(valid)
    S[s] = (g, valid, vis)
    for h in (0, 1):
        last, nxt = neighbours(vis[:, h])
        un = np.where(valid & ~vis[:, h])[0]
        n_unseen += len(un)
        for t in un:
            frames.append(dict(s=s, h=h, t=int(t), dep=-1, gw=g[t, 20 + h], body=float(np.linalg.norm(pred[t, 20 + h] - g[t, 20 + h]) * 1000)))
        for t0 in sorted({int(last[t]) for t in un if last[t] >= 0}):
            if not hw_ok[h, t0]: continue
            fi = [i for i in range(len(frames) - len(un), len(frames)) if last[frames[i]['t']] == t0]
            cand = [o for o in range(O) if o_ok[o, t0]]
            if not cand: continue
            P = {o: obj_cam(T_co[o, t0], pts[o]) for o in cand}
            sn = {o: snap(hw[h, t0], P[o]) for o in cand}
            o = min(cand, key=lambda k: sn[k][0])
            f = dict(d3=mind(hw[h, t0], P[o]), dsnap=sn[o][0], slide=abs(np.log(sn[o][1])))
            w = [t for t in range(max(0, t0 - WIN), t0 + 1) if vis[t, h] and hw_ok[h, t] and o_ok[o, t]]
            rel = np.array([np.linalg.inv(T_co[o, t])[:3, :3] @ hw[h, t, 0] + np.linalg.inv(T_co[o, t])[:3, 3] for t in w])
            f['move'] = float(np.linalg.norm(centre[o, w[-1]] - centre[o, w[0]])); f['rel'] = float(np.sqrt(((rel - rel[-1]) ** 2).sum(1).mean()))
            j = hw[h, t0]; f['close'] = float(np.linalg.norm(j[TIPS] - j[0], axis=1).mean() / (np.linalg.norm(j[MCP] - j[0]) + 1e-9))
            f['other'] = snap(hw[1 - h, t0], P[o])[0] if vis[t0, 1 - h] and hw_ok[1 - h, t0] else 1.0
            ts = [frames[i]['t'] for i in fi]; ok_after = [t for t in ts if o_ok[o, t]]
            f['after'] = float(max([np.linalg.norm(centre[o, t] - centre[o, t0]) for t in ok_after], default=0.0))
            t1 = nxt[ts[-1]]
            f['dnext'] = snap(hw[h, t1], obj_cam(T_co[o, t1], pts[o]))[0] if t1 >= 0 and hw_ok[h, t1] and o_ok[o, t1] else 1.0
            # truth
            touch_o, o_true, carried = False, -1, False
            if hg_ok[h, t0]:
                dt = {k: mind(hg[h, t0], P[k]) for k in cand}; o_true = min(cand, key=lambda k: dt[k])
                if dt[o_true] >= CONTACT: o_true = -1
                touch_o = o_true == o
                if o_true >= 0:
                    Ti = np.linalg.inv(T_co[o_true, t0]); r0 = Ti[:3, :3] @ g[t0, 20 + h] + Ti[:3, 3]
                    dev = [np.linalg.norm(np.linalg.inv(T_co[o_true, t])[:3, :3] @ g[t, 20 + h] + np.linalg.inv(T_co[o_true, t])[:3, 3] - r0) for t in ts if o_ok[o_true, t]]
                    carried = bool(dev) and max(dev) < CARRIED
            # the lock's wrist on every unseen frame of this departure, for each choice of object and starting hand
            starts = {'hawor': hw[h, t0, 0], 'snap': hw[h, t0, 0] * sn[o][1], 'true': g[t0, 20 + h] if hg_ok[h, t0] and np.isfinite(g[t0]).all() else None}   # the true wrist the errors are measured on
            if o_true >= 0: starts['snap_true_obj'] = hw[h, t0, 0] * snap(hw[h, t0], P[o_true])[1]
            for i in fi:
                t = frames[i]['t']; frames[i]['dep'] = len(deps)
                for name, w0 in starts.items():
                    oo = o_true if name in ('true', 'snap_true_obj') else o
                    if w0 is None or oo < 0 or not o_ok[oo, t]: continue
                    M = T_co[oo, t] @ np.linalg.inv(T_co[oo, t0])
                    frames[i]['lock_' + name] = float(np.linalg.norm(M[:3, :3] @ w0 + M[:3, 3] - g[t, 20 + h]) * 1000)
                if o_true >= 0 and o_ok[o_true, t]:
                    M = T_co[o_true, t] @ np.linalg.inv(T_co[o_true, t0])
                    frames[i]['lock_hawor_true_obj'] = float(np.linalg.norm(M[:3, :3] @ hw[h, t0, 0] + M[:3, 3] - g[t, 20 + h]) * 1000)
            deps.append(dict(s=s, scene=s[:8], h=h, t0=t0, n=len(fi), touch=touch_o, any_touch=o_true >= 0, carried=carried, **f))

# resting constant: the median true unseen wrist of the other sequences
rest = {}
for s, (g, valid, vis) in S.items():
    for h in (0, 1):
        rest[(s, h)] = np.median(np.concatenate([og[ov & ~ovis[:, h], 20 + h] for k, (og, ov, ovis) in S.items() if k != s]), axis=0)
for f in frames:
    f['rest'] = float(np.linalg.norm(f['gw'] - rest[(f['s'], f['h'])]) * 1000)
R = np.array([f['rest'] for f in frames]); B = np.array([f['body'] for f in frames]); D = np.array([f['dep'] for f in frames])
X = np.array([[d[k] for k in FEATS] for d in deps]); y = np.array([d['touch'] for d in deps]); anyt = np.array([d['any_touch'] for d in deps])
car = np.array([d['carried'] for d in deps]); scene = np.array([d['scene'] for d in deps]); nfr = np.array([d['n'] for d in deps])
lockcol = lambda name: np.array([f.get('lock_' + name, np.nan) for f in frames])  # noqa: E731
print('%d sequences, %d unseen hand-frames, resting constant alone %.0f mm (median %.0f), body candidate %.0f' % (len(S), len(frames), R.mean(), np.median(R), B.mean()))
print('%d departures; the true hand is touching an object at %d of them (%.0f%% of unseen frames follow those); HaWoR\'s nearest object is that object at %d; carried through the gap at %d' % (
    len(deps), anyt.sum(), 100 * nfr[anyt].sum() / len(frames), y.sum(), car.sum()))
print('unseen frames per departure: median %d, 90%% under %d; frames in gaps of 30 or more: %.0f%%' % (np.median(nfr), np.percentile(nfr, 90), 100 * nfr[nfr >= 30].sum() / nfr.sum()))
print('gaps of 30 frames or more: %d departures, of which truly holding %d; they carry %.0f%% of the frames that follow a true hold' % ((nfr >= 30).sum(), (anyt & (nfr >= 30)).sum(), 100 * nfr[anyt & (nfr >= 30)].sum() / max(nfr[anyt].sum(), 1)))


def score(use, col, label, truth=None):
    """use: bool per departure. col: lock error per frame for the chosen start. Prints one row; returns the all-frames mean."""
    truth = y if truth is None else truth
    L = lockcol(col); ap = (D >= 0) & use[np.clip(D, 0, None)] & np.isfinite(L)
    allf = np.where(ap, L, R)
    prec = truth[use].mean() if use.any() else float('nan'); rec = (truth & use).sum() / max(anyt.sum(), 1)
    fp = truth[np.clip(D, 0, None)] & ap
    print('  %-46s calls %4d  precision %3.0f%%  recall %3.0f%%  | applies to %4.1f%% of frames: lock %4.0f (med %4.0f), constant %4.0f, body %4.0f; lock on true holds %4.0f (med %3.0f), on false %4.0f | ALL FRAMES %5.1f' % (
        label, use.sum(), 100 * prec, 100 * rec, 100 * ap.mean(), L[ap].mean() if ap.any() else np.nan, np.median(L[ap]) if ap.any() else np.nan,
        R[ap].mean() if ap.any() else np.nan, B[ap].mean() if ap.any() else np.nan, L[fp].mean() if fp.any() else np.nan, np.median(L[fp]) if fp.any() else np.nan,
        L[ap & ~fp].mean() if (ap & ~fp).any() else np.nan, allf.mean()))
    return allf.mean()


def allframes(use, col):
    L = lockcol(col); ap = (D >= 0) & use[np.clip(D, 0, None)] & np.isfinite(L)
    return np.where(ap, L, R).mean()


print('\nCeilings (true holding decision, true object):')
score(anyt, 'true', 'oracle: true decision, true hand', truth=anyt)
score(anyt, 'hawor_true_obj', 'true decision, HaWoR hand', truth=anyt)
score(anyt, 'snap_true_obj', 'true decision, HaWoR hand snapped', truth=anyt)
score(anyt & car, 'hawor_true_obj', 'true decision AND carried, HaWoR hand', truth=anyt)
score(anyt & car, 'snap_true_obj', 'true decision AND carried, HaWoR snapped', truth=anyt)
print('\nWhat each feature looks like (median): true holds | not')
for k, name in enumerate(FEATS):
    print('  %-6s %.3f | %.3f' % (name, np.median(X[y, k]), np.median(X[~y, k])))


def logit_fit(A, b, w, l2=1.0, it=50):
    th = np.zeros(A.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-A @ th)); H = (A * (w * p * (1 - p))[:, None]).T @ A + l2 * np.eye(len(th)); th += np.linalg.solve(H, A.T @ (w * (b - p)) - l2 * th)
    return th


def cv(make_use, label, col):
    """make_use(train_mask) -> function(features) -> bool, fitted on the training scenes only."""
    use = np.zeros(len(deps), bool)
    for sc in sorted(set(scene)):
        tr = scene != sc
        use[~tr] = make_use(tr)(X[~tr])
    return score(use, col, label)


def thresh_rule(cols_signs):
    """A rule 'feature_k * sign < threshold' for each (k, sign), ANDed; thresholds chosen on the training scenes to minimise the all-frames error there."""
    def make(tr, col):
        th = [np.inf] * len(cols_signs)
        for _ in range(2):                       # coordinate descent, two passes
            for i, (k, sg) in enumerate(cols_signs):
                best = (np.inf, np.inf)
                for q in np.unique(np.quantile(sg * X[tr, k], np.linspace(0.02, 1, 50))):
                    th2 = list(th); th2[i] = q
                    u = np.zeros(len(deps), bool); u[tr] = np.all([sg2 * X[tr, k2] <= t2 for (k2, sg2), t2 in zip(cols_signs, th2)], axis=0)
                    e = allframes(u, col)
                    if e < best[0]: best = (e, q)
                th[i] = best[1]
        return lambda Z: np.all([sg2 * Z[:, k2] <= t2 for (k2, sg2), t2 in zip(cols_signs, th)], axis=0)
    return make


def logit_rule(feat_idx):
    def make(tr, col):
        mu = X[tr][:, feat_idx].mean(0)
        Z = lambda A: np.c_[np.ones(len(A)), (np.log1p(A[:, feat_idx] * 20) - np.log1p(mu * 20))]  # noqa: E731  distances compressed
        th = logit_fit(Z(X[tr]), y[tr].astype(float), nfr[tr] / nfr[tr].mean())
        p_tr = 1 / (1 + np.exp(-Z(X[tr]) @ th)); best = (np.inf, 0.5)
        for q in np.linspace(0.05, 0.95, 37):
            u = np.zeros(len(deps), bool); u[tr] = p_tr >= q
            e = allframes(u, col)
            if e < best[0]: best = (e, q)
        return lambda A: 1 / (1 + np.exp(-Z(A) @ th)) >= best[1]
    return make


ix = {n: i for i, n in enumerate(FEATS)}
for col, tag in (('hawor', 'HaWoR hand'), ('snap', 'HaWoR hand snapped')):
    print('\nRules, thresholds fitted on three scenes and applied to the fourth; lock from the %s:' % tag)
    r = lambda spec: (lambda tr: thresh_rule(spec)(tr, col))  # noqa: E731
    cv(r([(ix['d3'], 1)]), 'near (d3)', col)
    cv(r([(ix['dsnap'], 1)]), 'near after the slide (dsnap)', col)
    cv(r([(ix['dsnap'], 1), (ix['move'], -1)]), 'near + object moved before', col)
    cv(r([(ix['dsnap'], 1), (ix['move'], -1), (ix['rel'], 1)]), 'near + moved before + hand kept its place', col)
    cv(r([(ix['dsnap'], 1), (ix['close'], 1)]), 'near + fingers closed', col)
    cv(r([(ix['dsnap'], 1), (ix['after'], -1)]), 'near + object moved while unseen', col)
    cv(r([(ix['dsnap'], 1), (ix['dnext'], 1)]), 'near + near again when next seen', col)
    cv(r([(ix['dsnap'], 1), (ix['after'], -1), (ix['other'], -1)]), 'near + moved while unseen + other hand away', col)
    lg = lambda names: (lambda tr: logit_rule([ix[n] for n in names])(tr, col))  # noqa: E731
    cv(lg(['d3', 'dsnap', 'slide', 'move', 'rel', 'close', 'other']), 'logistic, no look-ahead', col)
    cv(lg(FEATS), 'logistic, all features', col)
