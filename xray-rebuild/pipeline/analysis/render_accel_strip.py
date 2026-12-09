"""Jitter, drawn: the same clip before and after a step, each with its per-frame acceleration error as a strip underneath.

    python analysis/render_accel_strip.py <run folder> <truth folder> --before clip_hawor --after clip_hawor_s6g
        [--names "HaWoR, frame by frame" "after the whole-clip solve"] [--out accel_strip.mp4]

Scoring only: reads gt.npz. Acceleration error is world_metrics.accel_errors (second difference of the estimate minus the
truth's, mm/frame^2, after a rigid fit per 100-frame segment), averaged over the hands that have it on that frame.
The hands drawn are each clip's own (left blue, right orange); a hand the clip did not estimate on a frame is not drawn.
"""
import argparse, os, shutil, subprocess, sys
import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import clipdata  # noqa: E402
import world_metrics  # noqa: E402

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
COL = [(235, 99, 37), (26, 115, 217)]          # BGR: left blue (#2563eb), right orange (#d9731a)
BG, INK, MUTED, RULE = (248, 251, 251), (31, 38, 35), (122, 131, 125), (220, 227, 227)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("gt")
    ap.add_argument("--before", required=True); ap.add_argument("--after", required=True)
    ap.add_argument("--names", nargs=2, default=["before", "after"])
    ap.add_argument("--out", default="accel_strip.mp4")
    ap.add_argument("--observed_only", type=int, default=1, help="1: score and draw only frames each clip estimated from the image")
    a = ap.parse_args()
    R = a.run.rstrip("/")
    gt = np.load(a.gt.rstrip("/") + "/gt.npz")
    PW, PH, SH = 640, 362, 150
    cap = cv2.VideoCapture(R + "/video.mp4"); fps = cap.get(cv2.CAP_PROP_FPS) or 30
    clips, accs = [], []
    for name in (a.before, a.after):
        _, c = clipdata.load(R + "/" + name)
        T = min(c["hand_joints"].shape[1], gt["hand_joints_world"].shape[1])
        J = c["hand_joints"][:, :T].copy()
        if a.observed_only:
            J[c["hand_source"][:, :T] < clipdata.OBSERVED_FROM] = np.nan
        e = np.stack([world_metrics.accel_errors(gt["hand_joints_world"][h, :T], J[h]) for h in (0, 1)])
        with np.errstate(all="ignore"):
            accs.append(np.nanmean(e, 0))
        Tcw = np.linalg.inv(c["cam_T_world_cam"][:T]); K = c["cam_K"]
        X = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], np.nan_to_num(J)) + Tcw[None, :, None, :3, 3]
        uv = np.stack([K[0, 0] * X[..., 0] / np.maximum(X[..., 2], 1e-6) + K[0, 2], K[1, 1] * X[..., 1] / np.maximum(X[..., 2], 1e-6) + K[1, 2]], -1)
        clips.append((uv, np.isfinite(J).all((2, 3)) & (X[..., 2] > 0.02).all(2), 2 * K[0, 2], 2 * K[1, 2]))
    T = min(len(x) for x in accs)
    top = float(np.nanpercentile(np.concatenate([x[:T] for x in accs]), 99)) * 1.05
    means = [float(np.nanmean(x[:T])) for x in accs]
    print("acceleration error, mm/frame^2: %s %.1f, %s %.1f (frames scored %d and %d of %d)"
          % (a.names[0], means[0], a.names[1], means[1], int(np.isfinite(accs[0][:T]).sum()), int(np.isfinite(accs[1][:T]).sum()), T))

    def strip(k, t):
        s = np.full((SH, PW, 3), BG, np.uint8)
        x0, x1, y0, y1 = 46, PW - 12, 30, SH - 22
        cv2.rectangle(s, (x0, y0), (x1, y1), RULE, 1)
        px = lambda f: int(x0 + (x1 - x0) * f / max(T - 1, 1))                      # noqa: E731
        py = lambda v: int(y1 - (y1 - y0) * min(v, top) / top)                      # noqa: E731
        col = (160, 160, 160) if k == 0 else COL[0]
        prev = None
        for f in range(T):
            v = accs[k][f]
            if not np.isfinite(v):
                prev = None; continue
            p = (px(f), py(v))
            if prev is not None:
                cv2.line(s, prev, p, col, 1, cv2.LINE_AA)
            prev = p
        my = py(means[k]); cv2.line(s, (x0, my), (x1, my), INK, 1, cv2.LINE_AA)
        cv2.line(s, (px(t), y0), (px(t), y1), (40, 40, 220), 1, cv2.LINE_AA)
        cv2.putText(s, "%s: acceleration error, mean %.1f mm/frame^2" % (a.names[k], means[k]), (x0, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.47, INK, 1, cv2.LINE_AA)
        cv2.putText(s, "%.0f" % top, (8, y0 + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, MUTED, 1, cv2.LINE_AA)
        cv2.putText(s, "0", (30, y1), cv2.FONT_HERSHEY_SIMPLEX, 0.4, MUTED, 1, cv2.LINE_AA)
        v = accs[k][t]
        cv2.putText(s, "frame %d: %s" % (t, ("%.1f" % v) if np.isfinite(v) else "no estimate"), (x0, SH - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.42, MUTED, 1, cv2.LINE_AA)
        return s

    tmp = a.out + ".tmp.mp4"
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (2 * PW, PH + SH))
    for t in range(T):
        ok, im = cap.read()
        if not ok:
            break
        panels = []
        for k, (uv, okh, W, H) in enumerate(clips):
            p = cv2.resize(im, (PW, PH)); sx, sy = PW / W, PH / H
            for h in (0, 1):
                if not okh[h, t]:
                    continue
                q = (uv[h, t] * [sx, sy]).astype(int)
                for i, j in BONES:
                    cv2.line(p, tuple(q[i]), tuple(q[j]), COL[h], 2, cv2.LINE_AA)
            cv2.putText(p, a.names[k], (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(p, a.names[k], (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 1, cv2.LINE_AA)
            panels.append(np.concatenate([p, strip(k, t)], 0))
        vw.write(np.concatenate(panels, 1))
    vw.release(); cap.release()
    if shutil.which("ffmpeg") and subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
                                                  "-movflags", "+faststart", a.out]).returncode == 0:
        os.remove(tmp)
    else:
        os.replace(tmp, a.out)
    print("wrote %s" % a.out)


if __name__ == "__main__":
    main()
