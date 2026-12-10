"""Contact sheet of the forearm axis hand_steady.py fitted, on chosen hand-frames, one row block per clip folder.

Cyan: the arm mask's outline. Green: the fitted axis (dot at its end); no green means no axis was fitted. White: the true
forearm, elbow to wrist (body_gt.npz), when the sequence has it.

  python forearm_axis_sheet.py <seq folder> <clipdir,clipdir> --frames L39,L119,R70 --out sheet.jpg [--arm_masks arm_masks2.npz] [--cols 8]
"""
import os, sys, argparse, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forearm_axis_truth import true_forearm

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("clips"); ap.add_argument("--frames", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--arm_masks", default="arm_masks2.npz"); ap.add_argument("--cols", type=int, default=8); ap.add_argument("--scale", type=float, default=0.5)
ap.add_argument("--names", default="")
a = ap.parse_args(); d = a.seq
AM = np.load(os.path.join(d, a.arm_masks), allow_pickle=True)["masks"]; H, W = AM.shape[2:]
truth = None
if os.path.exists(os.path.join(d, "body_gt.npz")) and os.path.exists(os.path.join(d, "gt.npz")):
    g = np.load(os.path.join(d, "gt.npz")); B = np.load(os.path.join(d, "body_gt.npz"), allow_pickle=True)["body_joints_world"]
    if len(B) != len(g["cam_T_cam_world"]):
        B = B[g["frame_ids"]] if g["frame_ids"].max() < len(B) else B[:len(g["cam_T_cam_world"])]
    truth = (B, g["hand_joints_world"], g["cam_T_cam_world"], g["cam_K"])
cap = cv2.VideoCapture(os.path.join(d, "video.mp4")); want = [(0 if f[0] == "L" else 1, int(f[1:])) for f in a.frames.split(",")]
imgs = {}
for t in sorted({t for _, t in want}):
    cap.set(cv2.CAP_PROP_POS_FRAMES, t); ok, im = cap.read(); imgs[t] = cv2.resize(im, (W, H)) if ok else np.zeros((H, W, 3), np.uint8)
names = a.names.split("|") if a.names else a.clips.split(",")
blocks = []
for c, nm in zip(a.clips.split(","), names):
    S = np.load(os.path.join(d, c, "hand_steady.npz")); LA, LE = S["line_angle"], S["line_end"]; tiles = []
    for h, t in want:
        im = imgs[t].copy(); cs, _ = cv2.findContours(AM[h, t].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(im, cs, -1, (255, 200, 0), 2)
        if truth is not None:
            tf = true_forearm(*truth, h, t, W, H)
            if tf is not None:
                cv2.line(im, tuple(int(v) for v in np.clip(tf[0], -5000, 5000)), tuple(int(v) for v in np.clip(tf[1], -5000, 5000)), (255, 255, 255), 2, cv2.LINE_AA)
        if np.isfinite(LA[h, t]):
            u = np.array([np.cos(LA[h, t]), np.sin(LA[h, t])]); e = LE[h, t]
            cv2.line(im, tuple(int(v) for v in e - 220 * u), tuple(int(v) for v in e), (0, 255, 0), 3, cv2.LINE_AA); cv2.circle(im, tuple(int(v) for v in e), 7, (0, 255, 0), -1)
        cv2.putText(im, "%d %s%s" % (t, "LR"[h], "" if np.isfinite(LA[h, t]) else "  no axis"), (10, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(im, "%d %s%s" % (t, "LR"[h], "" if np.isfinite(LA[h, t]) else "  no axis"), (10, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
        tiles.append(cv2.resize(im, None, fx=a.scale, fy=a.scale, interpolation=cv2.INTER_AREA))
    while len(tiles) % a.cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + a.cols]) for i in range(0, len(tiles), a.cols)]; blk = np.vstack(rows)
    bar = np.full((44, blk.shape[1], 3), 30, np.uint8); cv2.putText(bar, nm, (12, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    blocks += [bar, blk]
cv2.imwrite(a.out, np.vstack(blocks), [cv2.IMWRITE_JPEG_QUALITY, 88]); print(a.out)
