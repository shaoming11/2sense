"""Is each object's mesh matched to its mask? A sheet to look at and an overlap number. [bench when read against a clip]

    python pipeline/analysis/mesh_vs_mask.py <run folder> <out.jpg> [--masks=obj_masks_glass_cut.npz] <poses.npz>[:<points.npz>] [...]

For every poses file (points default obj_points.npz; the mask fit's are obj_pose_fit.npz:obj_points_fit.npz) and every
object: the mesh's surface points are drawn through the camera at that file's pose (times its mesh_scale), closed into
a filled outline, and compared with the object's SAM 2 mask (obj_masks_meshed.npz) on every frame that has one, pixels
under a hand mask left out. Overlap is intersection over union. A frame with a mask and no pose counts 0; a pose
estimator that ran on every third frame therefore scores low on its own file, which is right: nothing is drawn there.
The sheet has one row per file and object: six frames across the clip, the mesh in cyan, the mask's outline in white.
"""
import json, os, sys
import cv2, numpy as np

d, out = sys.argv[1], sys.argv[2]
MASKS = next((x.split("=", 1)[1] for x in sys.argv[3:] if x.startswith("--masks=")), "obj_masks_meshed.npz")   # one mask track per object, in the poses' order
sys.argv = [x for x in sys.argv if not x.startswith("--masks=")]
K = np.array(json.load(open(d + "/inputs.json"))["K"]); Km = np.array([[K[0], 0, K[2]], [0, K[1], K[3]], [0, 0, 1]])
MM = np.load(d + "/" + MASKS, allow_pickle=True)["masks"]; T = MM.shape[1]
HM = np.load(d + "/hand_masks_sam2.npz")["masks"].any(0) if os.path.exists(d + "/hand_masks_sam2.npz") else np.zeros(MM.shape[1:], bool)
cap = cv2.VideoCapture(d + "/video.mp4"); frames = [int(x) for x in np.linspace(5, T - 6, 6)]; rows = []


def sil(pts, P, s, shape):
    X = (pts * s) @ P[:3, :3].T + P[:3, 3]
    if not np.isfinite(X).all() or (X[:, 2] < 0.05).any():
        return None
    uv = X @ Km.T; uv = (uv[:, :2] / uv[:, 2:]).astype(int); ok = (uv[:, 0] >= 0) & (uv[:, 0] < shape[1]) & (uv[:, 1] >= 0) & (uv[:, 1] < shape[0])
    dr = np.zeros(shape, np.uint8); dr[uv[ok, 1], uv[ok, 0]] = 1
    dr = cv2.morphologyEx(cv2.dilate(dr, np.ones((5, 5), np.uint8)), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return cv2.erode(dr, np.ones((3, 3), np.uint8)) > 0


for arg in sys.argv[3:]:
    f, pf = (arg.split(":") + ["obj_points.npz"])[:2]
    if not os.path.exists(d + "/" + f) or not os.path.exists(d + "/" + pf):
        print("%-30s missing" % f); continue
    z = np.load(d + "/" + f); PP = z["T_cam_obj"]; allpts = np.load(d + "/" + pf, allow_pickle=True)["obj_points"]
    for o in range(min(len(PP), len(MM), len(allpts))):
        pts = np.asarray(allpts[o], float); P = PP[o]; M = MM[o]; s = float(z["mesh_scale"][o]) if "mesh_scale" in z.files else 1.0; ious = []
        for t in range(min(T, len(P))):
            if M[t].sum() < 150:
                continue
            dr = sil(pts, P[t], s, M[t].shape); vis = ~HM[t] if t < len(HM) else np.ones(M[t].shape, bool)
            ious.append(0.0 if dr is None else (dr & M[t] & vis).sum() / max(((dr | M[t]) & vis).sum(), 1))
        if not ious:
            continue
        ious = np.array(ious); name = f.replace("obj_pose_", "").replace(".npz", "")
        print("%-30s object %d  mesh against mask: overlap median %.2f  10th pct %.2f  share of frames over 0.5 %.2f  (%d frames)" % (f, o, np.median(ious), np.percentile(ious, 10), (ious > 0.5).mean(), len(ious)))
        tiles = []
        for t in frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES, t); ok, im = cap.read(); im = cv2.resize(im, (M.shape[2], M.shape[1])) if ok else np.zeros(M.shape[1:] + (3,), np.uint8)
            dr = sil(pts, P[t], s, M[t].shape) if t < len(P) else None
            if dr is not None:
                ov = im.copy(); ov[dr] = (255, 255, 0); im = cv2.addWeighted(ov, 0.45, im, 0.55, 0)
            cs, _ = cv2.findContours(M[t].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); cv2.drawContours(im, cs, -1, (255, 255, 255), 2)
            x0, y0, w, h = cv2.boundingRect(M[t].astype(np.uint8)) if M[t].any() else (0, 0, M.shape[2], M.shape[1])
            cx, cy = x0 + w // 2, y0 + h // 2; r = int(max(w, h) * 0.9) + 30
            crop = cv2.resize(im[max(0, cy - r):cy + r, max(0, cx - r):cx + r], (300, 300))
            cv2.putText(crop, "%d" % t, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4); cv2.putText(crop, "%d" % t, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            tiles.append(crop)
        bar = np.full((300, 250, 3), 30, np.uint8)
        for i, w_ in enumerate([name[:22], "object %d" % o, "median %.2f" % np.median(ious), "worst tenth %.2f" % np.percentile(ious, 10)]):
            cv2.putText(bar, w_, (8, 40 + 34 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        rows.append(np.hstack([bar] + tiles))
if rows:
    cv2.imwrite(os.path.join(d, out) if not os.path.isabs(out) else out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85]); print("wrote", out)
