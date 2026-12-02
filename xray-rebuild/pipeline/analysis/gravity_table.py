"""All gravity estimates per sequence, expressed in the ground-truth world so they can be compared.
A unit 'up' in the camera frame at frame t is moved to the GT world by the GT camera rotation."""
import glob, os, sys, json
import numpy as np
sys.path.insert(0, 'pipeline'); import clipdata, gravity_plane as G
W = 'outputs/oakink2-pilot'
Y = np.array([0, 1.0, 0])
def to_gt_world(up_cam, gt):      # (T,3) camera-frame -> mean direction in GT world
    Rwc = np.linalg.inv(gt['cam_T_cam_world'])[:, :3, :3]
    v = np.einsum('tij,tj->ti', Rwc, up_cam); v = v[np.isfinite(v).all(1)]
    return v
def ang(v): return float(np.degrees(np.arccos(np.clip(v[1] / np.linalg.norm(v), -1, 1))))
rows = []
for d in sorted(glob.glob(W + '/scene_*')):
    if not os.path.exists(d + '/depth_metric3d.npz'): continue
    s = os.path.basename(d); gt = np.load(d + '/gt.npz'); dz = np.load(d + '/depth_metric3d.npz')
    gt_Twc = np.linalg.inv(gt['cam_T_cam_world'])
    out = {'seq': s}
    r = G.estimate(dz['depth'], dz['K_half'], gt_Twc); out['m3d_gtposes'] = r['up_world_fused']
    v = to_gt_world(r['up_cam_frame'], gt); out['m3d_frame_mean'] = v.mean(0) / np.linalg.norm(v.mean(0))
    out['m3d_frame_angles'] = np.degrees(np.arccos(np.clip(v[:, 1], -1, 1)))
    for c in ('clip_hawor', 'clip_mint_r'):
        meta, a = clipdata.load(d + '/' + c)
        r = G.estimate(dz['depth'], dz['K_half'], a['cam_T_world_cam'])
        v = to_gt_world(r['up_cam_fused'], gt); out['m3d_' + c] = v
        out['h_' + c] = float(np.nanmedian(r['cam_height_above_plane']))
    sl = np.load(d + '/hawor_slam.npz'); meta, a = clipdata.load(d + '/clip_hawor')
    depth = float(sl['scale']) / np.maximum(sl['disps'], 1e-6); K = a['cam_K'] * depth.shape[2] / meta['image_size'][0]; K[2, 2] = 1
    r = G.estimate(depth, K, a['cam_T_world_cam'][sl['tstamp']], dict(G.SETTINGS, fuse_every=1, points_per_frame=20000), all_T_world_cam=a['cam_T_world_cam'])
    out['slam_hawor'] = to_gt_world(r['up_cam_fused'], gt); out['slam_inl'] = float(r['fused_inlier_share'])
    rows.append(out)
    f = lambda v: '(%+.3f, %+.3f) %.1f deg' % (v[0], v[2], ang(v))
    med = lambda V: np.median(np.degrees(np.arccos(np.clip(V[:, 1], -1, 1))))
    print('%s\n   tilt (x, z) and angle from +y | Metric3D via GT poses %s | Metric3D per frame, mean dir %s (median per-frame angle %.1f) | SLAM geometry via HaWoR poses %s (inliers %.2f)' % (
        s, f(out['m3d_gtposes']), f(out['m3d_frame_mean']), np.median(out['m3d_frame_angles']), f(out['slam_hawor'].mean(0)), out['slam_inl']))
    print('   per-frame angle to +y, median: Metric3D per frame %.1f | Metric3D fused via HaWoR path %.1f | via MINT path %.1f | SLAM geometry via HaWoR path %.1f | camera height above plane: HaWoR %.2f m, MINT %.2f m, GT poses %.2f' % (
        np.median(out['m3d_frame_angles']), med(out['m3d_clip_hawor']), med(out['m3d_clip_mint_r']), med(out['slam_hawor']), out['h_clip_hawor'], out['h_clip_mint_r'],
        float(np.nanmedian(gt_Twc[:, :3, 3] @ out['m3d_gtposes'] + 0))))
