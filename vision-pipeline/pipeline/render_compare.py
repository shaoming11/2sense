"""Draw two or more clips' hands on the same video, side by side, with one renderer.

    python render_compare.py --video video.mp4 --mano <MANO folder> --out compare.mp4 \
        --clip before=<clip folder> --clip after=<clip folder>

Every panel is drawn by the same code (MANO mesh from the clip's parameters, projected
through the clip's own camera), so a difference between panels is a difference in
the data, not in the drawing. Left hand blue, right hand orange. A hand the clip
marks as infilled is drawn in grey: it was not seen on that frame.
"""
import argparse
import os
import subprocess
import sys

import cv2
import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import mano_torch  # noqa: E402

COLOURS = [(235, 160, 60), (60, 150, 245)]        # BGR: left blue, right orange
GREY = (170, 170, 170)


def clip_vertices(folder, mano_dir):
    """Per hand: camera-frame vertices (T, 778, 3) with NaN, projected through the clip's K."""
    meta, a = clipdata.load(folder)
    models = mano_torch.load_pair(mano_dir, **mano_torch.convention_for(meta))
    Tcw = np.linalg.inv(a["cam_T_world_cam"])
    out = []
    for h in (0, 1):
        ok = np.isfinite(a["hand_joints"][h]).all(axis=(1, 2))
        v = np.full((meta["n_frames"], 778, 3), np.nan)
        if ok.any():
            t = lambda k: torch.as_tensor(a[k][h][ok], dtype=torch.float64)  # noqa: E731
            with torch.no_grad():
                vw = models[h](t("hand_global_orient"), t("hand_pose"), t("hand_betas"), t("hand_transl"))[0].numpy()
            if "hand_scale" in a:                          # hand_depth_scale.py: the hand's size against its MANO shape
                tr = a["hand_transl"][h][ok][:, None]; vw = a["hand_scale"][h] * (vw - tr) + tr
            v[ok] = np.einsum("tij,tnj->tni", Tcw[ok, :3, :3], vw) + Tcw[ok, None, :3, 3]
        out.append(v)
    return meta, a, out, [m.faces for m in models]


def draw_hand(img, verts_cam, faces, K, colour, flip):
    if not np.isfinite(verts_cam).all() or (verts_cam[:, 2] < 0.05).any():
        return
    uv = verts_cam @ K.T
    uv = uv[:, :2] / uv[:, 2:]
    tri = verts_cam[faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    if flip:                                          # the left hand's faces wind the other way
        n = -n
    facing = -(n * tri.mean(axis=1)).sum(axis=1) / np.linalg.norm(tri.mean(axis=1), axis=1)
    order = np.argsort(-tri[:, :, 2].mean(axis=1))    # far to near
    layer = img.copy()
    pts = np.round(uv[faces] * 8).astype(np.int32)
    for f in order:
        if facing[f] <= 0:
            continue
        shade = 0.45 + 0.55 * facing[f]
        cv2.fillConvexPoly(layer, pts[f], tuple(int(c * shade) for c in colour), lineType=cv2.LINE_AA, shift=3)
    cv2.addWeighted(layer, 0.7, img, 0.3, 0, dst=img)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--mano", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--clip", action="append", required=True, help="label=<clip folder>, once per panel")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--frames", type=int, default=0, help="0 = to the end")
    args = ap.parse_args()

    panels = []
    for spec in args.clip:
        label, folder = spec.split("=", 1)
        panels.append((label,) + clip_vertices(folder, args.mano))
    cap = cv2.VideoCapture(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(3)), int(cap.get(4))
    W = w * len(panels)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, h),
                            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", args.out], stdin=subprocess.PIPE)
    t = -1
    while True:
        ok, frame = cap.read()
        t += 1
        if not ok or (args.frames and t >= args.start + args.frames):
            break
        if t < args.start:
            continue
        row = []
        for label, meta, a, verts, faces in panels:
            img = frame.copy()
            if t < meta["n_frames"]:
                # farther hand first
                for hnd in sorted((0, 1), key=lambda k: -np.nan_to_num(verts[k][t][:, 2].mean(), nan=1e9)):
                    seen = a["hand_source"][hnd, t] >= clipdata.OBSERVED_FROM
                    draw_hand(img, verts[hnd][t], faces[hnd], a["cam_K"], COLOURS[hnd] if seen else GREY, flip=False)
            cv2.rectangle(img, (0, 0), (12 + 11 * len(label), 26), (0, 0, 0), -1)
            cv2.putText(img, label, (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
            row.append(img)
        enc.stdin.write(np.hstack(row).tobytes())
    enc.stdin.close()
    enc.wait()
    print("wrote %s (%d panels)" % (args.out, len(panels)))


if __name__ == "__main__":
    main()
