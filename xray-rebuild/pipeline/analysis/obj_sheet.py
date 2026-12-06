"""Sheet: every object track's mask outline and posed mesh points, one colour per track; a hinged object (obj_hinge.py) with its lever turned. python obj_sheet.py <run folder> <out.jpg> [--poses f] [--masks f] frames..."""
import sys, os, cv2, numpy as np, json, argparse
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("out"); ap.add_argument("frames", nargs="+", type=int); ap.add_argument("--poses", default="obj_pose_fit3_kept.npz"); ap.add_argument("--masks", default="obj_masks_meshed.npz")
ap.add_argument("--points", default="obj_points.npz"); ap.add_argument("--cols", type=int, default=3); ap.add_argument("--hands", type=int, default=1); a = ap.parse_args(); R = a.run.rstrip("/")
COL = [(0, 0, 255), (0, 200, 255), (255, 0, 255), (255, 255, 0), (0, 255, 0), (255, 128, 0), (128, 0, 255), (200, 200, 200)]
M = np.load(R + "/" + a.masks)["masks"]; z = np.load(R + "/" + a.poses); P = z["T_cam_obj"]; sc = z["mesh_scale"] if "mesh_scale" in z.files else np.ones(len(P))
pts = np.load(R + "/" + a.points)["obj_points"][:, ::6]; JA = z["joint_angle"] if "joint_angle" in z.files else None
if JA is not None:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from obj_hinge import bend
fx, fy, cx, cy = json.load(open(R + "/inputs.json"))["K"]; K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
HM = np.load(R + "/hand_masks_sam2.npz")["masks"] if a.hands else None
cap = cv2.VideoCapture(R + "/video.mp4"); tiles = []
for t in a.frames:
    cap.set(1, t); ok, img = cap.read(); img = cv2.resize(img, None, fx=1.5, fy=1.5)
    if HM is not None:
        for h in (0, 1):
            cs, _ = cv2.findContours(cv2.resize(HM[h, t].astype(np.uint8), None, fx=1.5, fy=1.5), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); cv2.drawContours(img, cs, -1, (255, 255, 255), 1)
    for i in range(len(M)):
        c = COL[i % 8]; m = cv2.resize(M[i, t].astype(np.uint8), None, fx=1.5, fy=1.5)
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); cv2.drawContours(img, cs, -1, c, 2)
        if m.any():
            ys, xs = np.where(m); cv2.putText(img, "m%d" % i, (int(xs.mean()), int(ys.mean())), 0, 0.7, (0, 0, 0), 4); cv2.putText(img, "m%d" % i, (int(xs.mean()), int(ys.mean())), 0, 0.7, c, 2)
        if i < len(P) and i < len(pts) and np.isfinite(P[i, t]).all():
            q = pts[i] if JA is None else bend(pts[i], z["joint_part"][i, ::6], z["joint_point"][i], z["joint_axis"][i], JA[i, t])
            X = (q * sc[i]) @ P[i, t, :3, :3].T + P[i, t, :3, 3]; uv = X @ K.T; uv = 1.5 * uv[:, :2] / uv[:, 2:]
            for u, v in uv[(X[:, 2] > 0.02)]:
                if 0 <= u < img.shape[1] and 0 <= v < img.shape[0]: cv2.circle(img, (int(u), int(v)), 1, c, -1)
            u, v = uv.mean(0); cv2.putText(img, "p%d" % i, (int(np.clip(u, 0, img.shape[1] - 40)), int(np.clip(v, 20, img.shape[0] - 5))), 0, 0.6, (0, 0, 0), 4); cv2.putText(img, "p%d" % i, (int(np.clip(u, 0, img.shape[1] - 40)), int(np.clip(v, 20, img.shape[0] - 5))), 0, 0.6, c, 1)
    cv2.putText(img, "f%d" % t, (8, 28), 0, 0.9, (255, 255, 255), 2); tiles.append(img)
while len(tiles) % a.cols: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(a.out, np.vstack([np.hstack(tiles[i:i + a.cols]) for i in range(0, len(tiles), a.cols)]), [cv2.IMWRITE_JPEG_QUALITY, 80])
T = M.shape[1]
for i in range(len(M)):
    ar = M[i].sum((1, 2)) / M[i, 0].size; ok = np.isfinite(P[i]).all((1, 2)) if i < len(P) else np.zeros(T, bool)
    print("track %d: mask on %d frames, area median %.3f max %.3f, first-20-frame area %.3f | pose on %d frames | mesh scale %.2f" % (i, (ar > 0).sum(), np.median(ar[ar > 0]) if (ar > 0).any() else 0, ar.max(), ar[:20].mean(), ok.sum(), sc[i] if i < len(sc) else 1))
