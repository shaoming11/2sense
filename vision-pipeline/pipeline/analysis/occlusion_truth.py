"""Truth for 'hand hidden behind the object' on an ARCTIC clip: GT hand joints against a z-buffer of the GT object points.
Writes occl_gt.npz: occl (2,T) share of the 21 joints behind an object, inview (2,T) share inside the picture."""
import sys, os, numpy as np, cv2
d = sys.argv[1]; R = int(sys.argv[2]) if len(sys.argv) > 2 else 14
g = np.load(os.path.join(d, "gt.npz")); o = np.load(os.path.join(d, "obj_gt.npz"))
K = g["cam_K"]; Tcw = g["cam_T_cam_world"]; HJ = g["hand_joints_world"]; T = HJ.shape[1]
im = cv2.imread(sorted(__import__("glob").glob(os.path.join(d, "video/extracted_images/*.jpg")))[0]); H, W = im.shape[:2]
OP = o["obj_points"]; OT = o["obj_T_world"]
occl = np.zeros((2, T)); inview = np.zeros((2, T))
for t in range(T):
    z = np.full((H, W), np.inf, np.float32)
    for k in range(len(OP)):
        P = OP[k] @ OT[k, t, :3, :3].T + OT[k, t, :3, 3]; q = P @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
        q = q[q[:, 2] > 0.05]; uv = q[:, :2] / q[:, 2:] * [K[t, 0, 0], K[t, 1, 1]] + K[t, :2, 2]
        for (u, v), zz in zip(uv.astype(int), q[:, 2]):
            if -R <= u < W + R and -R <= v < H + R:
                u0, u1, v0, v1 = max(0, u - R), min(W, u + R + 1), max(0, v - R), min(H, v + R + 1)
                if u0 < u1 and v0 < v1:
                    z[v0:v1, u0:u1] = np.minimum(z[v0:v1, u0:u1], zz)
    for h in range(2):
        q = HJ[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
        if not np.isfinite(q).all(): continue
        uv = q[:, :2] / q[:, 2:] * [K[t, 0, 0], K[t, 1, 1]] + K[t, :2, 2]
        iv = (q[:, 2] > 0) & (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)
        inview[h, t] = iv.mean()
        if iv.any():
            p = uv[iv].astype(int); occl[h, t] = (z[p[:, 1], p[:, 0]] < q[iv, 2] - 0.01).sum() / 21.0
np.savez_compressed(os.path.join(d, "occl_gt.npz"), occl=occl, inview=inview, splat_px=R)
for h in range(2):
    full = (inview[h] > 0.9) & (occl[h] >= 0.8); part = (inview[h] > 0.9) & (occl[h] >= 0.4)
    print("hand %d: in view %d, >=80%% hidden %d, >=40%% hidden %d; hidden frames:" % (h, (inview[h] > 0.9).sum(), full.sum(), part.sum()),
          [(int(a), int(b)) for a, b in __import__("itertools").starmap(lambda s, e: (s, e), [(s, e) for s, e in zip(np.where(np.diff(np.r_[0, full.astype(int)]) == 1)[0], np.where(np.diff(np.r_[full.astype(int), 0]) == -1)[0])])])
