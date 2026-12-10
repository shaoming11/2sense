"""The whole clip from a third-person viewpoint, as a video: the depth maps lifted into the world and
merged, the camera moving through it with its path, hands, objects, and the truth in grey. PROPOSED.

    python pipeline/render_scene3d.py <chain run folder> [--gt <folder>] [--out scene3d.mp4] [--orbit 80]

The video counterpart of view_scene3d.py (same inputs, same gravity frame: up +z, table plane z = 0).
Drawn per frame, from a virtual camera behind and above the person that turns slowly round the table
(--orbit degrees over the clip):
  * the merged depth of the whole clip, dimmed (hands and objects masked out of it);
  * this frame's depth map at full brightness: what the camera sees now, placed where the pipeline puts it;
  * the camera: frustum now, path so far in red, the rest of the path faint; the true camera in grey
    after ONE rigid fit of the true camera positions on the estimated ones (no scale);
  * hands (left blue, right orange; faint = not seen this frame), true hands dotted grey, objects cyan
    (the fitted mesh at its fitted pose), true object surfaces white;
  * the table plane as a grid, the source frame in the corner and the chain's overlay video under it;
  * gravity as a 3D arrow beside the table: red estimated (straight down in this frame), grey true after
    the camera fit; the angle between them is printed beside it.
Points are splatted with a z-buffer; lines are drawn on top without one.
"""
import argparse, os, shutil, subprocess, sys
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import world_metrics  # noqa: E402
from regravity_clip import frame_from_plane  # noqa: E402

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--gt", default="")
ap.add_argument("--gt_up", nargs=3, type=float, default=[0, 1, 0])
ap.add_argument("--out", default="")
ap.add_argument("--size", nargs=2, type=int, default=[1280, 720])
ap.add_argument("--orbit", type=float, default=80, help="degrees the viewpoint turns over the clip")
ap.add_argument("--dist", type=float, default=1.6, help="viewpoint distance from the table centre (m)")
ap.add_argument("--elev", type=float, default=35, help="viewpoint height angle (degrees)")
ap.add_argument("--fuse_stride", type=int, default=4); ap.add_argument("--voxel", type=float, default=0.008)
ap.add_argument("--max_depth", type=float, default=2.0)
ap.add_argument("--poses", default="", help="object poses file in the run folder; default obj_pose_fit.npz, else obj_pose_s6.npz")
ap.add_argument("--clip", default="clip_final", help="the hands to draw: a clip folder in the run (the runner passes its last one, clip_reach)")
ap.add_argument("--points", default="", help="object points file; default: obj_points_fit.npz with obj_pose_fit.npz or obj_pose_final.npz (the mask fit's own "
                                             "points), else obj_points.npz")
ap.add_argument("--from_camera", action="store_true", help="look through the estimated camera instead of orbiting (should match the overlay)")
ap.add_argument("--stills", nargs="*", type=int, default=None, help="only these frames, as PNGs beside --out (to check the view)")
ap.add_argument("--overlay", default="", help="overlay video shown under the source inset; default: the run's "
                "<run>_overlay_mesh_objfit.mp4, else _overlay_mesh, _overlay, <run>/overlay.mp4; 'none' for no second inset")
a = ap.parse_args()
R_ = a.run.rstrip("/"); out = a.out or R_ + "/scene3d.mp4"
gtdir = a.gt or (R_ + "/gt" if os.path.exists(R_ + "/gt/gt.npz") else "")
OW, OH = a.size

# ---------- load, in the gravity frame ----------
_, c = clipdata.load(R_ + "/" + a.clip); Tw = c["cam_T_world_cam"]; T = len(Tw)
dz = np.load(R_ + "/depth_metric3d_rs.npz"); D = dz["depth"].astype(np.float32); Kh = dz["K_half"]; _, H, W = D.shape
src = dz["scale_source"] if "scale_source" in dz.files else None
g = np.load(R_ + "/gravity_tracks.npz")
A = frame_from_plane(g["up_world_fused"], float(g["plane_d_world"]), Tw[0]); Tg = A @ Tw; RA, tA = A[:3, :3], A[:3, 3]
hands = c["hand_joints"] @ RA.T + tA; seen = c["hand_source"] >= 2
moving = None
for f in ("hand_masks_sam2.npz", "obj_masks_found.npz"):
    if os.path.exists(R_ + "/" + f):
        m = np.load(R_ + "/" + f)["masks"]; m = m[:, :, ::m.shape[2] // H, ::m.shape[3] // W][:, :, :H, :W].any(0)
        moving = m if moving is None else moving | m
objs = []
pf = R_ + "/" + a.poses if a.poses else next((R_ + "/" + f for f in ("obj_pose_fit.npz", "obj_pose_s6.npz") if os.path.exists(R_ + "/" + f)), "")
qf = R_ + "/" + (a.points or ("obj_points_fit.npz" if os.path.basename(pf) in ("obj_pose_fit.npz", "obj_pose_final.npz")
                                 and os.path.exists(R_ + "/obj_points_fit.npz") else "obj_points.npz"))
if pf and os.path.exists(pf) and os.path.exists(qf):
    zp = np.load(pf, allow_pickle=True); zq = np.load(qf, allow_pickle=True); qid = [str(x) for x in zq["obj_ids"]]
    sc = zp["mesh_scale"] if "mesh_scale" in zp.files else np.ones(len(zp["obj_ids"]))
    for i, oid in enumerate(zp["obj_ids"]):                       # by id, not by row: a track dropped upstream has no pose at all
        if str(oid) not in qid or not np.isfinite(zp["T_world_obj"][i]).all((1, 2)).any():
            continue
        objs.append((zq["obj_points"][qid.index(str(oid))][::4] * sc[i], A[None] @ zp["T_world_obj"][i]))
frames = []
cap = cv2.VideoCapture(R_ + "/video.mp4")
for t in range(T):
    ok, im = cap.read(); frames.append(im if ok else np.zeros((480, 848, 3), np.uint8))
cap.release()
small = [cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA) for f in frames]       # BGR, depth grid
IW, IH = 336, 190                                                            # inset size
ov_path = a.overlay if a.overlay not in ("", "none") else ""
if not a.overlay:
    ov_path = next((p for p in (R_ + "_overlay_mesh_objfit.mp4", R_ + "_overlay_mesh.mp4", R_ + "_overlay.mp4", R_ + "/overlay.mp4") if os.path.exists(p)), "")
ov = []
if ov_path:
    cap = cv2.VideoCapture(ov_path)
    while True:
        ok, im = cap.read()
        if not ok:
            break
        ov.append(cv2.resize(im, (IW, IH), interpolation=cv2.INTER_AREA))
    cap.release()
ov_step = max(1, int(round(T / len(ov)))) if ov else 1                       # render_chain.py draws every 2nd frame by default
if ov:
    print("overlay inset: %s, %d frames, one per %d clip frames" % (os.path.basename(ov_path), len(ov), ov_step))

uu, vv = np.meshgrid(np.arange(W), np.arange(H))
rays = np.stack([(uu - Kh[0, 2]) / Kh[0, 0], (vv - Kh[1, 2]) / Kh[1, 1], np.ones_like(uu, float)], -1)

def lift(t, px, drop_moving):
    d = D[t, ::px, ::px]; ok = (d > 0.05) & (d < a.max_depth)
    if drop_moving and moving is not None:
        ok &= ~moving[t, ::px, ::px]
    X = rays[::px, ::px][ok] * d[ok][:, None]
    return X @ Tg[t, :3, :3].T + Tg[t, :3, 3], small[t][::px, ::px][ok].astype(np.float32)

P, C = [], []
for t in range(0, T, a.fuse_stride):
    p, col = lift(t, 2, True); P.append(p); C.append(col)
P = np.concatenate(P); C = np.concatenate(C)
key = np.floor(P / a.voxel).astype(np.int64)
_, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True); inv = inv.ravel()
P = np.stack([np.bincount(inv, P[:, k]) for k in range(3)], 1) / cnt[:, None]
C = np.stack([np.bincount(inv, C[:, k]) for k in range(3)], 1) / cnt[:, None]
P, C = P[cnt >= 2], C[cnt >= 2]
print("merged scene: %d points" % len(P))

gt = None
if gtdir:
    gz = np.load(gtdir + "/gt.npz"); Gcw = np.linalg.inv(gz["cam_T_cam_world"])[:T]
    ok = np.isfinite(Gcw).all((1, 2)) & np.isfinite(Tg).all((1, 2))
    _, Rf, tf = world_metrics.fit(Gcw[ok, :3, 3], Tg[ok, :3, 3], with_scale=False)
    up_gt = Rf @ (np.array(a.gt_up, float) / np.linalg.norm(a.gt_up))
    gt = dict(cam=Gcw[:, :3, 3] @ Rf.T + tf, camR=Rf @ Gcw[:, :3, :3], hands=gz["hand_joints_world"][:, :T] @ Rf.T + tf,
              down=-up_gt, down_deg=np.degrees(np.arccos(np.clip(up_gt[2], -1, 1))))
    if os.path.exists(gtdir + "/obj_gt.npz"):                                    # true object surfaces, same fit
        go = np.load(gtdir + "/obj_gt.npz")
        gt["objs"] = [(go["obj_points"][j], go["obj_T_world"][j]) for j in range(len(go["obj_ids"]))]

# ---------- the virtual camera ----------
lo, hi = np.percentile(P[:, :2], 5, 0), np.percentile(P[:, :2], 95, 0)
target = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0])
target = 0.5 * target + 0.5 * np.r_[Tg[:, :2, 3].mean(0), 0.15]            # between the table and the head
fwd = np.nanmean(Tg[:, :2, 2], 0)                                           # the camera's mean viewing direction, flat
base_az = np.degrees(np.arctan2(-fwd[1], -fwd[0]))                          # so the viewpoint starts behind the person
fv = Kh[0, 0] * OW / W if a.from_camera else 0.9 * OW
cx, cy = (Kh[0, 2] * OW / W, Kh[1, 2] * OW / W) if a.from_camera else (OW / 2, OH / 2)

def view(t):
    if a.from_camera:                                                        # through the estimated camera: should match the overlay
        Rv = Tg[t, :3, :3].T
        return Rv, -Rv @ Tg[t, :3, 3]
    az = np.radians(base_az + 25 - a.orbit * (t / max(T - 1, 1) - 0.5)); el = np.radians(a.elev)
    eye = target + a.dist * np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    f = target - eye; f /= np.linalg.norm(f); r = np.cross(f, [0, 0, 1]); r /= np.linalg.norm(r); u = np.cross(r, f)
    Rv = np.stack([r, -u, f])                                                # world to view, OpenCV axes
    return Rv, -Rv @ eye

def proj(X, Rv, tv):
    Y = X @ Rv.T + tv; z = Y[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.stack([fv * Y[:, 0] / z + cx, fv * Y[:, 1] / z + cy], 1), z

def splat(img, zbuf, X, col, Rv, tv, r=1):
    uv, z = proj(X, Rv, tv); ok = z > 0.05
    uv, z, col = uv[ok], z[ok], col[ok]; u = uv[:, 0].astype(int); v = uv[:, 1].astype(int)
    for du in range(-r + 1, r + 1):
        for dv in range(-r + 1, r + 1):
            uu_, vv_ = u + du, v + dv; k = (uu_ >= 0) & (uu_ < OW) & (vv_ >= 0) & (vv_ < OH)
            o = np.argsort(-z[k])                                               # far first, near written last
            uk, vk, zk, ck = uu_[k][o], vv_[k][o], z[k][o], col[k][o]
            closer = zk < zbuf[vk, uk]
            img[vk[closer], uk[closer]] = ck[closer]; zbuf[vk[closer], uk[closer]] = zk[closer]

def polyline(img, X, Rv, tv, color, w=2, closed=False, dotted=False):
    X = np.asarray(X, float)
    if len(X) < 2:
        return
    uv, z = proj(X, Rv, tv)
    for i in range(len(X) - 1 + closed):
        j = (i + 1) % len(X)
        if dotted and i % 2:
            continue
        if z[i] > 0.05 and z[j] > 0.05 and np.isfinite(uv[[i, j]]).all():
            cv2.line(img, tuple(np.round(uv[i]).astype(int)), tuple(np.round(uv[j]).astype(int)), color, w, cv2.LINE_AA)

def frustum_lines(img, Cc, Rc, Rv, tv, color, w=2, depth=0.1):
    if not (np.isfinite(Cc).all() and np.isfinite(Rc).all()):
        return
    cs = [Rc @ (np.array([(u - Kh[0, 2]) / Kh[0, 0], (v - Kh[1, 2]) / Kh[1, 1], 1.0]) * depth) + Cc for u, v in ((0, 0), (W, 0), (W, H), (0, H))]
    polyline(img, cs, Rv, tv, color, w, closed=True)
    for q in cs:
        polyline(img, [Cc, q], Rv, tv, color, w)

def hand(img, J, Rv, tv, color, w=2, dotted=False):
    if np.isfinite(J).all():
        for i, j in BONES:
            polyline(img, [J[i], J[j]], Rv, tv, color, w, dotted=dotted)

def dots(img, X, Rv, tv, color):
    uv, z = proj(X, Rv, tv); ok = (z > 0.05) & np.isfinite(uv).all(1)
    u, v = np.round(uv[ok]).T.astype(int); k = (u >= 0) & (u < OW) & (v >= 0) & (v < OH)
    img[v[k], u[k]] = color

def arrow(img, start, direction, length, Rv, tv, color, w=3, label=""):
    """a 3D arrow: shaft plus a cone of four lines at the tip"""
    d = np.asarray(direction, float); d /= np.linalg.norm(d); tip = start + length * d
    polyline(img, [start, tip], Rv, tv, color, w)
    p = np.cross(d, [1, 0, 0] if abs(d[0]) < 0.9 else [0, 1, 0]); p /= np.linalg.norm(p); q = np.cross(d, p)
    back = tip - 0.18 * length * d
    for k in range(4):
        ang = k * np.pi / 2
        polyline(img, [tip, back + 0.07 * length * (np.cos(ang) * p + np.sin(ang) * q)], Rv, tv, color, w)
    if label:
        uv, z = proj(np.array([tip]), Rv, tv)
        if z[0] > 0.05 and np.isfinite(uv).all():
            u, v = np.round(uv[0]).astype(int)
            cv2.putText(img, label, (u + 8, v), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(img, label, (u + 8, v), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1, cv2.LINE_AA)

g_at = np.array([target[0], hi[1] + 0.05, 0.0])                             # beside the table, standing on its plane
G_LEN = 0.3

grid = []
gx =np.arange(np.floor(lo[0] * 10) / 10, hi[0] + 0.1, 0.1); gy = np.arange(np.floor(lo[1] * 10) / 10, hi[1] + 0.1, 0.1)
grid = [[[x, gy[0], 0], [x, gy[-1], 0]] for x in gx] + [[[gx[0], y, 0], [gx[-1], y, 0]] for y in gy]
cp = Tg[:, :3, 3]
Cdim = C * 0.4 + 15
SRC = {2: "scale from tracked points", 1: "scale from the table plane", 0: "scale interpolated"}

vw = None if a.stills else cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), 30, (OW, OH))
for t in (a.stills or range(T)):
    Rv, tv = view(t)
    img = np.full((OH, OW, 3), 24, np.uint8); zbuf = np.full((OH, OW), np.inf)
    for s_, e_ in grid:
        polyline(img, [s_, e_], Rv, tv, (90, 70, 40), 1)
    splat(img, zbuf, P, Cdim, Rv, tv, 1)
    if np.isfinite(Tg[t]).all():
        p, col = lift(t, 2, False); splat(img, zbuf, p, col, Rv, tv, 2)
    polyline(img, cp, Rv, tv, (60, 60, 110), 1)                                  # whole path, faint
    polyline(img, cp[:t + 1], Rv, tv, (40, 40, 255), 2)                          # path so far
    if gt:
        polyline(img, gt["cam"][:t + 1], Rv, tv, (170, 170, 170), 1)
        frustum_lines(img, gt["cam"][t], gt["camR"][t], Rv, tv, (170, 170, 170), 1)
        for h in (0, 1):
            hand(img, gt["hands"][h, t], Rv, tv, (160, 160, 160), 1, dotted=True)
    arrow(img, g_at + [0, 0, G_LEN], [0, 0, -1], G_LEN, Rv, tv, (60, 60, 255), 4,
          "gravity: red estimated" + (", grey true (%.1f deg apart)" % gt["down_deg"] if gt else ""))
    if gt:                                                                       # true gravity, same start, after the camera fit
        arrow(img, g_at + [0, 0, G_LEN], gt["down"], G_LEN, Rv, tv, (200, 200, 200), 1)
    frustum_lines(img, Tg[t, :3, 3], Tg[t, :3, :3], Rv, tv, (40, 40, 255), 2)
    for h, col in ((0, (255, 110, 40)), (1, (0, 150, 255))):
        hand(img, hands[h, t], Rv, tv, col if seen[h, t] else tuple(int(x * 0.45) for x in col), 2)
    for pts, Tm in objs:
        if np.isfinite(Tm[t]).all():
            dots(img, pts @ Tm[t, :3, :3].T + Tm[t, :3, 3], Rv, tv, (255, 255, 0))
    for pts, To in (gt or {}).get("objs", []):                                   # true surfaces on top, white
        if np.isfinite(To[t]).all():
            dots(img, (pts @ To[t, :3, :3].T + To[t, :3, 3]) @ Rf.T + tf, Rv, tv, (235, 235, 235))
    img[10:10 + IH, OW - IW - 10:OW - 10] = cv2.resize(frames[t], (IW, IH))
    cv2.rectangle(img, (OW - IW - 11, 9), (OW - 9, 10 + IH), (40, 40, 255), 1)
    if ov:
        y0 = 20 + IH
        img[y0:y0 + IH, OW - IW - 10:OW - 10] = ov[min(t // ov_step, len(ov) - 1)]
        cv2.rectangle(img, (OW - IW - 11, y0 - 1), (OW - 9, y0 + IH), (200, 200, 200), 1)
        cv2.putText(img, "overlay", (OW - 76, y0 + IH - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(img, "overlay", (OW - 76, y0 + IH - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    lines = ["frame %d" % t, "red: estimated camera, its path so far" + ("; grey: truth after one rigid fit" if gt else ""),
             "bright points: this frame's depth; dim: the whole clip merged; grid: fitted table plane (z = 0)"]
    if src is not None:
        lines.append(SRC.get(int(src[t]), "") + " (%.2f)" % dz["scale"][t])
    for i, s_ in enumerate(lines):
        cv2.putText(img, s_, (12, 26 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 230), 1, cv2.LINE_AA)
    if vw is None:
        cv2.imwrite("%s_%04d.png" % (out[:-4], t), img); continue
    vw.write(img)
if vw is None:
    sys.exit("wrote %d stills next to %s" % (len(a.stills), out))
vw.release()
if shutil.which("ffmpeg"):
    tmp = out[:-4] + "_h264.mp4"
    if subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", tmp]).returncode == 0:
        os.replace(tmp, out)
print("wrote %s (%d frames, %.1f MB)" % (out, T, os.path.getsize(out) / 1e6))
