"""Draw predicted and ground-truth hand joints on a few DexYCB frames, to look at.

    python /xray/box/datasets/dexycb/draw_check.py --index ... --pred .../pred.npz --root /data/dexycb --out sheet.jpg

Green = ground truth 2D joints. Red = the prediction's 3D joints projected with
the camera's intrinsics. Half the frames are left hands, half right, when both exist.
Needs numpy and OpenCV (the HaWoR container has both).
"""
import argparse
import os

import cv2
import numpy as np

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]


def draw(img, pts, colour):
    for a, b in BONES:
        cv2.line(img, tuple(int(v) for v in pts[a]), tuple(int(v) for v in pts[b]), colour, 1, cv2.LINE_AA)
    for p in pts:
        cv2.circle(img, tuple(int(v) for v in p), 2, colour, -1, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per_side", type=int, default=6)
    args = ap.parse_args()
    idx = np.load(args.index, allow_pickle=False)
    pred = np.load(args.pred)["joints_mm"]
    ok = idx["valid"] & np.isfinite(pred).all(axis=(1, 2))
    rng = np.random.default_rng(0)
    tiles = []
    for side, name in ((0, "left"), (1, "right")):
        rows = np.where(ok & (idx["mano_side"] == side))[0]
        for i in sorted(rng.choice(rows, size=min(args.per_side, len(rows)), replace=False)):
            img = cv2.imread(os.path.join(args.root, str(idx["color_file"][i])))
            j = pred[i] / 1000.0
            u = idx["fx"][i] * j[:, 0] / j[:, 2] + idx["ppx"][i]
            v = idx["fy"][i] * j[:, 1] / j[:, 2] + idx["ppy"][i]
            draw(img, idx["joint_2d"][i], (0, 255, 0))
            draw(img, np.stack([u, v], axis=1), (0, 0, 255))
            cv2.putText(img, "%s  row %d" % (name, i), (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
            tiles.append(img)
    cols = max(1, args.per_side)
    rows_ = [np.hstack(tiles[k:k + cols]) for k in range(0, len(tiles), cols) if len(tiles[k:k + cols]) == cols]
    cv2.imwrite(args.out, np.vstack(rows_))
    print("wrote", args.out, "with", len(rows_) * cols, "frames")


if __name__ == "__main__":
    main()
