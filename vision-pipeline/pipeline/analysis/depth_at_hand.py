"""Measurement: how good is Metric3D depth at the hand? Depth at the ground-truth joints' pixels
against the joints' true depth, for in-view hands. Also the candidates' own wrist depth error."""
import glob, os, sys
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata
W = 'outputs/oakink2-pilot'
def sample(depth, u, v, r=2):
    h, w = depth.shape; u, v = int(round(u)), int(round(v))
    if not (r <= u < w - r and r <= v < h - r): return np.nan
    return float(np.median(depth[v - r:v + r + 1, u - r:u + r + 1]))
tot = {}
for d in sorted(glob.glob(W + '/scene_*')):
    if not os.path.exists(d + '/depth_metric3d.npz'): continue
    g = np.load(d + '/gt.npz'); dz = np.load(d + '/depth_metric3d.npz'); D = dz['depth']
    R = g['cam_T_cam_world']; cam = np.einsum('tij,htnj->htni', R[:, :3, :3], g['hand_joints_world']) + R[None, :, None, :3, 3]
    uv = np.einsum('tij,htnj->htni', g['cam_K'], cam); uv = uv[..., :2] / uv[..., 2:]
    res = {'wrist': [], 'palm (middle mcp)': [], 'hand median, 21 joints': []}
    for h in (0, 1):
        for t in range(len(D)):
            if not np.isfinite(cam[h, t]).all(): continue
            s = np.array([sample(D[t], *(uv[h, t, j] / 2)) for j in range(21)])
            if np.isfinite(s).sum() < 11: continue
            res['wrist'].append(s[0] - cam[h, t, 0, 2]); res['palm (middle mcp)'].append(s[9] - cam[h, t, 9, 2])
            res['hand median, 21 joints'].append(np.nanmedian(s - cam[h, t, :, 2]))
    line = os.path.basename(d)[:15]
    for k, v in res.items():
        v = np.array(v) * 1000; v = v[np.isfinite(v)]; tot.setdefault(k, []).append(v)
        line += ' | %s: bias %+.0f, median %+.0f, IQR %.0f mm' % (k, v.mean(), np.median(v), np.subtract(*np.percentile(v, [75, 25])))
    print(line)
for k, v in tot.items():
    v = np.concatenate(v); print('ALL %s: n=%d bias %+.0f median %+.0f IQR %.0f, |err| median %.0f mm' % (k, len(v), v.mean(), np.median(v), np.subtract(*np.percentile(v, [75, 25])), np.median(np.abs(v))))
