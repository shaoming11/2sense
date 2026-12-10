"""The depth maps as a video, beside the source frames. PROPOSED. Runs on a Mac.

    python pipeline/render_depth.py <run folder> [--depth depth_metric3d_rs_old.npz depth_metric3d_rs.npz] [--out depth.mp4]

One panel for the source frame, then one per depth file, all on the same colour scale (near warm, far
cool; --near / --far metres) so a frame whose depth jumps shows as a change of colour over the whole
table. Each depth panel prints its file, the frame's rescale factor and where it came from (points,
plane, interpolated: depth_rescale.py's scale_source) when the file has them. Pixels under a hand or
object mask are outlined in white when the masks are in the run folder.
"""
import argparse, os, shutil, subprocess
import cv2
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--depth", nargs="+", default=["depth_metric3d_rs_old.npz", "depth_metric3d_rs.npz"])
ap.add_argument("--out", default="")
ap.add_argument("--near", type=float, default=0.2)
ap.add_argument("--far", type=float, default=1.2)
ap.add_argument("--width", type=int, default=636, help="panel width in pixels")
a = ap.parse_args()
R = a.run.rstrip("/"); out = a.out or R + "/depth.mp4"
files = [f for f in a.depth if os.path.exists(R + "/" + f)]
Ds = [dict(np.load(R + "/" + f)) for f in files]                # read each array once: indexing an npz decompresses it again
T, H, W = Ds[0]["depth"].shape
pw = a.width; ph = int(round(pw * H / W))
SRC = {2: "points", 1: "plane", 0: "interp."}

moving = None
for f in ("hand_masks_sam2.npz", "obj_masks_found.npz"):
    if os.path.exists(R + "/" + f):
        m = np.load(R + "/" + f)["masks"]                        # (n, T, h, w): shrunk to the depth grid at once
        m = m[:, :, ::m.shape[2] // H, ::m.shape[3] // W][:, :, :H, :W].any(0)
        moving = m if moving is None else moving | m

def edge(t):
    if moving is None:
        return None
    mk = cv2.resize(moving[t].astype(np.uint8), (pw, ph), interpolation=cv2.INTER_NEAREST)
    return cv2.morphologyEx(mk, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0

def colour(d):
    x = np.clip((d - a.near) / (a.far - a.near), 0, 1)
    im = cv2.applyColorMap((255 * (1 - x)).astype(np.uint8), cv2.COLORMAP_TURBO)   # near = warm
    im[~(d > 0.05)] = 0
    return cv2.resize(im, (pw, ph), interpolation=cv2.INTER_NEAREST)

def text(im, s, y, scale=0.5):
    cv2.putText(im, s, (8, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(im, s, (8, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 1, cv2.LINE_AA)

bar = np.zeros((28, pw * (1 + len(files)), 3), np.uint8)       # colour scale along the bottom
ramp = cv2.applyColorMap((255 * (1 - np.linspace(0, 1, pw * len(files)))).astype(np.uint8)[None], cv2.COLORMAP_TURBO)[0]
bar[:, pw:] = ramp[None]
text(bar, "near %.1f m" % a.near, 19); cv2.putText(bar, "far %.1f m" % a.far, (bar.shape[1] - 110, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
bar[:, :pw] = 40
text(bar, "depth colour scale ->", 19)

cap = cv2.VideoCapture(R + "/video.mp4")
vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), 30, (pw * (1 + len(files)), ph + bar.shape[0]))
for t in range(T):
    ok, fr = cap.read()
    fr = cv2.resize(fr, (pw, ph), interpolation=cv2.INTER_AREA) if ok else np.zeros((ph, pw, 3), np.uint8)
    text(fr, "frame %d" % t, 20)
    e = edge(t); panels = [fr]
    for f, z in zip(files, Ds):
        im = colour(z["depth"][t].astype(np.float32))
        if e is not None:
            im[e] = 255
        text(im, f, 20)
        if "scale" in z:
            src = SRC.get(int(z["scale_source"][t]), "?") if "scale_source" in z else "points, else nearest frame"
            text(im, "scale %.2f  (%s)" % (z["scale"][t], src), 42)
        panels.append(im)
    vw.write(np.vstack([np.hstack(panels), bar]))
vw.release(); cap.release()
if shutil.which("ffmpeg"):                                       # OpenCV writes MPEG-4 Part 2; re-encode as H.264
    tmp = out[:-4] + "_h264.mp4"
    if subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", tmp]).returncode == 0:
        os.replace(tmp, out)
print("wrote %s (%d frames, %.1f MB)" % (out, T, os.path.getsize(out) / 1e6))
