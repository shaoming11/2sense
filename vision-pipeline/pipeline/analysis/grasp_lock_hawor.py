"""Grasp lock with TRUE object poses but HaWoR's own last-seen hand (after stage 6).

Everything is done in the camera frame, which is where HaWoR's hand and the true object can meet
without a world alignment: object pose in the true camera, HaWoR's wrist in HaWoR's camera.
Contact at the last seen frame is decided from HaWoR's hand, with a tolerance, because that hand
is several cm off in depth. Same unseen frames as eval_body ("wrist not given", HaWoR condition)."""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata
from fill_baselines import neighbours
W = 'outputs/oakink2-pilot'; BODY = W + '/body'; REF = 'scene_03__A004_da60be61'
def to_cam(T, p): return np.einsum('tij,tnj->tni', T[:, :3, :3], p) + T[:, None, :3, 3]
def nearest(hand_c, T_co, pts):
    best = (-1, np.inf)
    for o in range(len(T_co)):
        if not np.isfinite(T_co[o]).all(): continue
        p = pts[o] @ T_co[o][:3, :3].T + T_co[o][:3, 3]
        d = np.linalg.norm(hand_c[:, None] - p[None], axis=2).min()
        if d < best[1]: best = (o, d)
    return best
import itertools
for TOL, MOVED in itertools.product((0.06, 0.10), (0.03, 0.10)):
    lock, body, rest_e, true_touch, n_unseen = [], [], [], [], 0
    S = {}
    for d in sorted(glob.glob(W + '/scene_*')):
        s = os.path.basename(d)
        if s == REF or not os.path.exists(BODY + '/%s/hawor/joints.npz' % s): continue
        gt = np.load(d + '/gt.npz'); bg = np.load(d + '/body_gt.npz'); obj = np.load(d + '/obj_gt.npz', allow_pickle=True)
        wr = np.load(BODY + '/%s/hawor/wrist.npz' % s); res = np.load(BODY + '/%s/hawor/joints.npz' % s, allow_pickle=True); fr = np.load(BODY + '/%s/hawor/frame.npz' % s)
        meta, a = clipdata.load(d + '/' + str(fr['clip'])); Tsrc = np.linalg.inv(a['cam_T_world_cam'])
        Tcw = gt['cam_T_cam_world']; g = to_cam(Tcw, bg['body_joints_world'].astype(float))
        Minv = np.linalg.inv(fr['M']); pred = to_cam(Tsrc, res['joints'].astype(float) @ Minv[:3, :3].T + Minv[:3, 3])
        hw = np.stack([to_cam(Tsrc, np.nan_to_num(a['hand_joints'][h])) for h in (0, 1)])          # HaWoR hand, its camera
        hg = np.stack([to_cam(Tcw, np.nan_to_num(gt['hand_joints_world'][h])) for h in (0, 1)])     # true hand, true camera
        T_co = np.einsum('tij,otjk->otik', Tcw, obj['obj_T_world'])
        valid = res['frame_valid'] & np.isfinite(g).all((1, 2)); vis = wr['visible']
        S[s] = (g, valid, vis)
        for h in (0, 1):
            last, _ = neighbours(vis[:, h]); cache = {}
            for t in np.where(valid & ~vis[:, h])[0]:
                n_unseen += 1
                t0 = last[t]
                if t0 < 0 or not np.isfinite(a['hand_joints'][h, t0]).all(): continue
                if t0 not in cache:
                    o, dist = nearest(hw[h, t0], T_co[:, t0], obj['obj_points'])
                    cache[t0] = (o, dist, nearest(hg[h, t0], T_co[:, t0], obj['obj_points'])[1] < 0.03)
                o, dist, truly = cache[t0]
                if dist > TOL or not np.isfinite(T_co[o, t]).all(): continue
                if MOVED and np.linalg.norm(obj['obj_T_world'][o, t, :3, 3] - obj['obj_T_world'][o, t0, :3, 3]) < MOVED: continue
                M = T_co[o, t] @ np.linalg.inv(T_co[o, t0])
                w = M[:3, :3] @ hw[h, t0, 0] + M[:3, 3]
                lock.append(np.linalg.norm(w - g[t, 20 + h]) * 1000); body.append(np.linalg.norm(pred[t, 20 + h] - g[t, 20 + h]) * 1000)
                true_touch.append(truly); rest_e.append((s, h, t))
    rest = {}
    for s, (g, valid, vis) in S.items():
        for h in (0, 1):
            rest[(s, h)] = np.median(np.concatenate([og[ov & ~ovis[:, h], 20 + h] for k, (og, ov, ovis) in S.items() if k != s]), axis=0)
    re = np.array([np.linalg.norm(S[s][0][t, 20 + h] - rest[(s, h)]) * 1000 for s, h, t in rest_e])
    lock, body, tt = np.array(lock), np.array(body), np.array(true_touch)
    print('object moved at least %d mm since the last seen frame;' % (MOVED * 1000), end=' ')
    print('contact tolerance %2.0f mm: lock applies to %4.1f%% of %d unseen hand-frames (%d); truly touching at the last seen frame on %.0f%% of them' % (TOL * 1000, 100 * len(lock) / n_unseen, n_unseen, len(lock), 100 * tt.mean()))
    print('    lock %.0f (median %.0f) | body candidate %.0f (%.0f) | resting pose %.0f (%.0f)   ||  lock where truly touching %.0f (median %.0f), where not %.0f' % (
        lock.mean(), np.median(lock), body.mean(), np.median(body), re.mean(), np.median(re), lock[tt].mean(), np.median(lock[tt]), lock[~tt].mean() if (~tt).any() else float('nan')))
