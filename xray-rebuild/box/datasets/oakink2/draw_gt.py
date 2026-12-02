"""Draw OakInk2 ground-truth hand joints on a few egocentric frames, to look at.

    python /xray/box/datasets/oakink2/draw_gt.py --work /work/oakink2 --out /work/oakink2/gt_sheet.jpg

Blue = left hand, red = right hand (BGR drawing colours chosen so they differ).
If the joints sit on the hands, the MANO settings, the camera direction and the
intrinsics are all read the right way round.
"""
import argparse
import glob
import os

import cv2
import numpy as np

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pred", default="", help="optional: also draw a clip folder name found inside each sequence")
    args = ap.parse_args()
    tiles = []
    for d in sorted(glob.glob(os.path.join(args.work, "scene_*"))):
        gt = np.load(os.path.join(d, "gt.npz"))
        cap = cv2.VideoCapture(os.path.join(d, "video.mp4"))
        T = len(gt["frame_ids"])
        for t in (T // 4, 3 * T // 4):
            cap.set(cv2.CAP_PROP_POS_FRAMES, t)
            ok, img = cap.read()
            for h, colour in ((0, (255, 80, 0)), (1, (0, 0, 255))):
                j = gt["hand_joints_world"][h, t]
                if not np.isfinite(j).all():
                    continue
                c = j @ gt["cam_T_cam_world"][t, :3, :3].T + gt["cam_T_cam_world"][t, :3, 3]
                if (c[:, 2] <= 0.01).any():
                    continue
                uv = (c @ gt["cam_K"][t].T)
                uv = uv[:, :2] / uv[:, 2:]
                for a, b in BONES:
                    cv2.line(img, tuple(int(v) for v in uv[a]), tuple(int(v) for v in uv[b]), colour, 1, cv2.LINE_AA)
                for p in uv:
                    cv2.circle(img, tuple(int(v) for v in p), 2, colour, -1, cv2.LINE_AA)
            cv2.putText(img, "%s f%d" % (os.path.basename(d)[:14], t), (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        (255, 255, 255), 2)
            tiles.append(img)
    rows = [np.hstack(tiles[k:k + 4]) for k in range(0, len(tiles), 4)]
    cv2.imwrite(args.out, np.vstack(rows))
    print("wrote", args.out, len(tiles), "frames")


if __name__ == "__main__":
    main()
