"""Hand-frames truly out of the picture that are still drawn in it, and truly visible ones pushed out."""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, clipdata
work, clips, seqs = sys.argv[1], sys.argv[2].split(","), sys.argv[3:]
for cl in clips:
    a = b = n_out = n_in = 0
    for sq in seqs:
        d = os.path.join(work, sq); G = np.load(os.path.join(d, "occl_gt.npz")); iv = G["inview"]
        m, c = clipdata.load(os.path.join(d, cl)); J = c["hand_joints"]; K = np.asarray(c["cam_K"]); Tcw = np.linalg.inv(c["cam_T_world_cam"]); W, H = m["image_size"]
        for h in range(2):
            for t in range(min(J.shape[1], iv.shape[1])):
                if not np.isfinite(J[h, t]).all(): continue
                q = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; uv = q[:, :2] / np.maximum(q[:, 2:], 1e-6) * [K[0, 0], K[1, 1]] + K[:2, 2]
                drawn = ((q[:, 2] > 0) & (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)).mean() > 0.2
                if iv[h, t] < 0.1: n_out += 1; a += drawn
                elif iv[h, t] > 0.9: n_in += 1; b += not drawn
    print("%-28s truly out of the picture, estimated: %d, still drawn in it: %d | truly in view: %d, drawn outside: %d" % (cl, n_out, a, n_in, b))
