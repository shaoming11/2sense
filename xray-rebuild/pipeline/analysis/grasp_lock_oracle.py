"""Upper bound for a grasp-lock fill, using ground-truth object poses and the true last-seen hand.

For each hand-frame the candidate did not see (same frames as eval_body's "wrist not given", HaWoR
condition), find the last frame it did see. If the true hand was touching an object there (any joint
within CONTACT of the object's surface), carry the true wrist rigidly on that object's true pose.
With an argument (a pose file name such as obj_pose_fp_none_reinit.npz) the object's MOTION between
the two frames comes from that file's estimated poses, put in the world with the true camera; the
contact decision and the last-seen hand stay true. That isolates what object-pose error costs.
Report how many unseen frames that covers and the wrist error there, beside the body candidate and
the resting-pose constant on the same frames. Everything in the camera frame, mm."""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata
from fill_baselines import neighbours
W = 'outputs/oakink2-pilot'; BODY = W + '/body'; REF = 'scene_03__A004_da60be61'; CONTACT = 0.03
def to_cam(T, p): return np.einsum('tij,tnj->tni', T[:, :3, :3], p) + T[:, None, :3, 3]
def nearest_obj(hand, obj_T, obj_pts):
    """hand (21,3) world; returns (index of nearest object, distance m)."""
    best = (-1, np.inf)
    for o in range(len(obj_T)):
        if not np.isfinite(obj_T[o]).all(): continue
        p = obj_pts[o] @ obj_T[o][:3, :3].T + obj_T[o][:3, 3]
        d = np.linalg.norm(hand[:, None] - p[None], axis=2).min()
        if d < best[1]: best = (o, d)
    return best
S = {}
for d in sorted(glob.glob(W + '/scene_*')):
    s = os.path.basename(d)
    if s == REF or not os.path.exists(BODY + '/%s/hawor/joints.npz' % s): continue
    gt = np.load(d + '/gt.npz'); body = np.load(d + '/body_gt.npz'); obj = np.load(d + '/obj_gt.npz', allow_pickle=True)
    wr = np.load(BODY + '/%s/hawor/wrist.npz' % s); res = np.load(BODY + '/%s/hawor/joints.npz' % s, allow_pickle=True); fr = np.load(BODY + '/%s/hawor/frame.npz' % s)
    Tcw = gt['cam_T_cam_world']
    if len(sys.argv) > 1:
        if not os.path.exists(d + '/' + sys.argv[1]): continue
        est = np.load(d + '/' + sys.argv[1])
        assert list(est['obj_ids']) == list(obj['obj_ids'])
        motion_T = np.einsum('tij,ntjk->ntik', np.linalg.inv(Tcw), est['T_cam_obj'])
    else:
        motion_T = obj['obj_T_world']
    g = to_cam(Tcw, body['body_joints_world'].astype(float))
    Minv = np.linalg.inv(fr['M']); Tsrc = np.linalg.inv(clipdata.load(d + '/' + str(fr['clip']))[1]['cam_T_world_cam'])
    pred = to_cam(Tsrc, res['joints'].astype(float) @ Minv[:3, :3].T + Minv[:3, 3])
    valid = res['frame_valid'] & np.isfinite(g).all((1, 2)); vis = wr['visible']
    H = gt['hand_joints_world']; wrist_w = body['body_joints_world'][:, [20, 21]].astype(float)
    S[s] = dict(g=g, valid=valid, vis=vis, pred=pred, lock=np.full((len(g), 2), np.nan), touch_now=np.zeros((len(g), 2), bool), dist=np.full((len(g), 2), np.nan))
    for h in (0, 1):
        last, _ = neighbours(vis[:, h])
        cache = {}
        for t in np.where(valid & ~vis[:, h])[0]:
            if np.isfinite(H[h, t]).all():
                o_now, d_now = nearest_obj(H[h, t], obj['obj_T_world'][:, t], obj['obj_points'])
                S[s]['dist'][t, h] = d_now; S[s]['touch_now'][t, h] = d_now < CONTACT
            t0 = last[t]
            if t0 < 0 or not np.isfinite(H[h, t0]).all(): continue
            if t0 not in cache: cache[t0] = nearest_obj(H[h, t0], obj['obj_T_world'][:, t0], obj['obj_points'])
            o, dist = cache[t0]
            if dist > CONTACT or not np.isfinite(motion_T[o, t]).all() or not np.isfinite(motion_T[o, t0]).all(): continue
            M = motion_T[o, t] @ np.linalg.inv(motion_T[o, t0])
            w = M[:3, :3] @ wrist_w[t0, h] + M[:3, 3]
            S[s]['lock'][t, h] = np.linalg.norm((Tcw[t, :3, :3] @ w + Tcw[t, :3, 3]) - g[t, 20 + h]) * 1000
rows = {k: [] for k in ('lock', 'body', 'rest', 'body_rest', 'rest_all', 'body_all')}
n_unseen = n_lock = n_touch = 0
for s, v in S.items():
    for h in (0, 1):
        pool = np.concatenate([o['g'][o['valid'] & ~o['vis'][:, h], 20 + h] for k, o in S.items() if k != s])
        rest = np.median(pool, axis=0)
        m = v['valid'] & ~v['vis'][:, h]
        e_body = np.linalg.norm(v['pred'][:, 20 + h] - v['g'][:, 20 + h], axis=1) * 1000
        e_rest = np.linalg.norm(v['g'][:, 20 + h] - rest, axis=1) * 1000
        ok = m & np.isfinite(v['lock'][:, h])
        n_unseen += m.sum(); n_lock += ok.sum(); n_touch += (m & v['touch_now'][:, h]).sum()
        rows['lock'].append(v['lock'][ok, h]); rows['body'].append(e_body[ok]); rows['rest'].append(e_rest[ok])
        rows['rest_all'].append(e_rest[m]); rows['body_all'].append(e_body[m])
f = lambda k: (np.concatenate(rows[k]).mean(), np.median(np.concatenate(rows[k])))
print('unseen hand-frames: %d | true hand touching an object on that frame: %.1f%% | lock applies (touching at the last seen frame): %.1f%%' % (n_unseen, 100 * n_touch / n_unseen, 100 * n_lock / n_unseen))
print('on the %d frames the lock applies:  oracle grasp lock %.0f (median %.0f) | body candidate %.0f (%.0f) | resting pose %.0f (%.0f)' % ((n_lock,) + f('lock') + f('body') + f('rest')))
print('on all unseen frames:  body candidate %.0f (%.0f) | resting pose %.0f (%.0f)' % (f('body_all') + f('rest_all')))
lock_or_rest = np.concatenate([np.where(np.isfinite(v['lock'][:, h]), v['lock'][:, h], np.linalg.norm(v['g'][:, 20 + h] - np.median(np.concatenate([o['g'][o['valid'] & ~o['vis'][:, h], 20 + h] for k, o in S.items() if k != s]), axis=0), axis=1) * 1000)[v['valid'] & ~v['vis'][:, h]] for s, v in S.items() for h in (0, 1)])
print('oracle lock where it applies, resting pose elsewhere, all unseen frames: %.0f (median %.0f)' % (lock_or_rest.mean(), np.median(lock_or_rest)))
