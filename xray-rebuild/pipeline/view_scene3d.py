"""The whole clip in 3D: depth maps lifted into the world through the camera path, with the camera,
the fitted table, hands and objects in the same view. One interactive HTML page. PROPOSED. Runs on a Mac.

    python pipeline/view_scene3d.py <chain run folder> [--gt <folder with gt.npz, obj_gt.npz>] [--out scene3d.html]

Why: the overlay draws the 3D result back through the same camera, so depth along the ray, scale,
gravity and camera drift all cancel there. Here they show:
  * the camera path is wrong   -> the merged depth of different frames does not line up (a doubled
                                  table edge, objects smeared along the path)
  * gravity is wrong           -> the table in the cloud tilts against the grid at z = 0
  * a hand or object is at the wrong depth -> it floats off, or sinks into, the cloud and the table
With --gt the truth is drawn in grey after ONE rigid fit of the true camera positions onto the
estimated ones (no scale, nothing else fitted), so a scale error stays visible as a size difference
and a gravity error as a tilt between the grey up arrow and the blue one.

Reads from the run folder: clip_final/ (camera and hands; the camera is the same as stage 6's),
depth_metric3d_rs.npz (Metric3D rescaled against the camera path, depth_rescale.py),
gravity_tracks.npz (gravity_tracks.py: up and the table plane), video.mp4, and when present
hand_masks_sam2.npz and obj_masks_found.npz (kept out of the merged cloud, since hands and held
objects move), obj_pose_fit.npz or obj_pose_s6.npz with obj_points.npz.

Everything is drawn in the gravity frame of regravity_clip.py: up is +z, the fitted plane is z = 0,
the first camera sits above the origin looking along +x.
"""
import argparse, os, sys
import cv2
import numpy as np
import plotly.graph_objects as go

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import world_metrics  # noqa: E402
from regravity_clip import frame_from_plane  # noqa: E402

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]

ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--gt", default="", help="folder with gt.npz and obj_gt.npz; default <run>/gt when it exists")
ap.add_argument("--gt_up", nargs=3, type=float, default=[0, 1, 0], help="up in the truth's world (OakInk2: +y, assumed)")
ap.add_argument("--out", default="")
ap.add_argument("--stride", type=int, default=10, help="video frames between slider steps")
ap.add_argument("--fuse_stride", type=int, default=4, help="video frames between depth maps merged into the scene")
ap.add_argument("--px", type=int, default=3, help="pixel step on the depth grid for the merged scene")
ap.add_argument("--voxel", type=float, default=0.01, help="merged scene thinned to one point per voxel (m)")
ap.add_argument("--max_depth", type=float, default=2.5)
a = ap.parse_args()
R_ = a.run.rstrip("/")
out = a.out or R_ + "/scene3d.html"
gtdir = a.gt or (R_ + "/gt" if os.path.exists(R_ + "/gt/gt.npz") else "")

# ---------- load ----------
_, c = clipdata.load(R_ + "/clip_final")
Tw = c["cam_T_world_cam"]; T = len(Tw)
dz = np.load(R_ + "/depth_metric3d_rs.npz"); D = dz["depth"].astype(np.float32); Kh = dz["K_half"]; _, H, W = D.shape
g = np.load(R_ + "/gravity_tracks.npz")
A = frame_from_plane(g["up_world_fused"], float(g["plane_d_world"]), Tw[0])
Tg = A @ Tw                                                     # camera to gravity frame
RA, tA = A[:3, :3], A[:3, 3]
hands = c["hand_joints"] @ RA.T + tA                            # (2, T, 21, 3)
seen = c["hand_source"] >= 2

def mask_small(f):
    if not os.path.exists(R_ + "/" + f):
        return None
    m = np.load(R_ + "/" + f)["masks"]                          # (n, T, 480, 848)
    return m[:, :, ::m.shape[2] // H, ::m.shape[3] // W][:, :, :H, :W].any(0)
moving = mask_small("hand_masks_sam2.npz")
om = mask_small("obj_masks_found.npz")
if om is not None:
    moving = om if moving is None else moving | om

objs = []
pf = next((R_ + "/" + f for f in ("obj_pose_fit.npz", "obj_pose_s6.npz") if os.path.exists(R_ + "/" + f)), "")
if pf and os.path.exists(R_ + "/obj_points.npz"):
    zp = np.load(pf); pts = np.load(R_ + "/obj_points.npz")["obj_points"][:, ::8]
    sc = zp["mesh_scale"] if "mesh_scale" in zp.files else np.ones(len(pts))
    for i in range(len(pts)):
        objs.append((pts[i] * sc[i], A[None] @ zp["T_world_obj"][i]))

frames_rgb = []
cap = cv2.VideoCapture(R_ + "/video.mp4")
for t in range(T):
    ok, im = cap.read()
    frames_rgb.append(cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA)[:, :, ::-1] if ok else np.zeros((H, W, 3), np.uint8))
cap.release()

uu, vv = np.meshgrid(np.arange(W), np.arange(H))
rays = np.stack([(uu - Kh[0, 2]) / Kh[0, 0], (vv - Kh[1, 2]) / Kh[1, 1], np.ones_like(uu, float)], -1)

def lift(t, px, drop_moving):
    d = D[t, ::px, ::px]; ok = (d > 0.05) & (d < a.max_depth) & np.isfinite(d)
    if drop_moving and moving is not None:
        ok &= ~moving[t, ::px, ::px]
    X = rays[::px, ::px][ok] * d[ok][:, None]
    return X @ Tg[t, :3, :3].T + Tg[t, :3, 3], frames_rgb[t][::px, ::px][ok]

# ---------- merged static scene ----------
P, C = [], []
for t in range(0, T, a.fuse_stride):
    if np.isfinite(Tg[t]).all():
        p, col = lift(t, a.px, True); P.append(p); C.append(col)
P = np.concatenate(P); C = np.concatenate(C).astype(float)
key = np.floor(P / a.voxel).astype(np.int64)
_, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True); inv = inv.ravel()
P = np.stack([np.bincount(inv, P[:, k]) for k in range(3)], 1) / cnt[:, None]
C = np.stack([np.bincount(inv, C[:, k]) for k in range(3)], 1) / cnt[:, None]
keep = cnt >= 2                                                 # seen from more than one merged frame
P, C = P[keep], C[keep]
print("merged scene: %d points (voxel %.0f mm, seen at least twice)" % (len(P), a.voxel * 1000))

# ---------- truth, one rigid fit on the camera path ----------
info = []
gt = None
if gtdir:
    gz = np.load(gtdir + "/gt.npz"); Gcw = np.linalg.inv(gz["cam_T_cam_world"])[:T]
    up_c = np.einsum("tij,j->ti", gz["cam_T_cam_world"][:T, :3, :3], np.array(a.gt_up) / np.linalg.norm(a.gt_up))
    cosang = (up_c * g["up_cam_fused"][:T]).sum(1)              # both in the camera frame: no world alignment
    info.append("up vs truth, no alignment: median %.1f deg" % np.nanmedian(np.degrees(np.arccos(np.clip(cosang, -1, 1)))))
    m = np.isfinite(Gcw).all((1, 2)) & np.isfinite(Tg).all((1, 2))
    s, Rf, tf = world_metrics.fit(Gcw[m, :3, 3], Tg[m, :3, 3], with_scale=False)
    ss, _, _ = world_metrics.fit(Gcw[m, :3, 3], Tg[m, :3, 3], with_scale=True)
    G = lambda x: x @ Rf.T + tf
    rms = np.sqrt(((G(Gcw[m, :3, 3]) - Tg[m, :3, 3]) ** 2).sum(1).mean()) * 1000
    up_gt = Rf @ (np.array(a.gt_up) / np.linalg.norm(a.gt_up))
    ang = np.degrees(np.arccos(np.clip(up_gt[2], -1, 1)))
    info += ["camera path after one rigid fit: %.0f mm RMS; estimate is %.2f x true size" % (rms, 1 / ss),
             "true up after that fit: %.1f deg from estimated up" % ang]
    gt = dict(cam=G(Gcw[:, :3, 3]), camR=Rf @ Gcw[:, :3, :3], hands=G(gz["hand_joints_world"][:, :T]), up=up_gt, objs=[])
    if os.path.exists(gtdir + "/obj_gt.npz"):
        og = np.load(gtdir + "/obj_gt.npz")
        for i in range(len(og["obj_ids"])):
            Tm = og["obj_T_world"][i][:T]; p = og["obj_points"][i][::3]
            gt["objs"].append(G(np.einsum("tij,nj->tni", Tm[:, :3, :3], p) + Tm[:, None, :3, 3]))
print("\n".join(info))

# ---------- drawing helpers ----------
def segs(J):
    """bones of one hand (21, 3) as a line with None gaps"""
    if not np.isfinite(J).all():
        return [], [], []
    xs, ys, zs = [], [], []
    for i, j in BONES:
        xs += [J[i, 0], J[j, 0], None]; ys += [J[i, 1], J[j, 1], None]; zs += [J[i, 2], J[j, 2], None]
    return xs, ys, zs

def frustum(Cc, Rc, depth=0.08):
    if not (np.isfinite(Cc).all() and np.isfinite(Rc).all()):
        return [], [], []
    cs = [np.array([(u - Kh[0, 2]) / Kh[0, 0], (v - Kh[1, 2]) / Kh[1, 1], 1.0]) * depth for u, v in ((0, 0), (W, 0), (W, H), (0, H))]
    cs = [Rc @ q + Cc for q in cs]
    pts = [Cc, cs[0], cs[1], Cc, cs[2], cs[3], Cc, cs[0], cs[3], None, cs[1], cs[2]]
    return ([q[0] if q is not None else None for q in pts], [q[1] if q is not None else None for q in pts],
            [q[2] if q is not None else None for q in pts])

def rgb(col):
    return ["rgb(%d,%d,%d)" % tuple(x) for x in np.asarray(col).astype(int)]

def line(name, xyz, color, width=4, dash=None, show=True):
    x, y, z = xyz
    return go.Scatter3d(x=x, y=y, z=z, mode="lines", name=name, line=dict(color=color, width=width, dash=dash),
                        showlegend=show, hoverinfo="skip")

def cloud(name, p, color, size=2, opacity=1.0):
    p = np.asarray(p).reshape(-1, 3)
    return go.Scatter3d(x=p[:, 0], y=p[:, 1], z=p[:, 2], mode="markers", name=name, hoverinfo="skip",
                        marker=dict(size=size, color=color, opacity=opacity))

# ---------- static layers ----------
lo, hi = np.percentile(P[:, :2], 1, 0), np.percentile(P[:, :2], 99, 0)
static = [cloud("depth, merged (hands and objects masked)", P, rgb(C), 1.5)]
gx = np.linspace(lo[0], hi[0], 11); gy = np.linspace(lo[1], hi[1], 11); xs, ys, zs = [], [], []
for x in gx:
    xs += [x, x, None]; ys += [lo[1], hi[1], None]; zs += [0, 0, None]
for y in gy:
    xs += [lo[0], hi[0], None]; ys += [y, y, None]; zs += [0, 0, None]
static.append(line("fitted table plane (z = 0)", (xs, ys, zs), "rgba(40,120,255,0.6)", 2))
fp = g["points"] @ RA.T + tA
static.append(cloud("feature-track points (what gravity is fitted to)", fp, "rgba(255,200,0,0.8)", 1.5))
cp = Tg[:, :3, 3]
static.append(line("camera path", (cp[:, 0], cp[:, 1], cp[:, 2]), "red", 4))
o = cp[0] - np.array([0, 0, cp[0, 2]])
static.append(line("estimated up (0.2 m)", ([o[0], o[0]], [o[1], o[1]], [0, 0.2]), "blue", 8))
if gt:
    gc = gt["cam"]
    static.append(line("true camera path (grey, one rigid fit)", (gc[:, 0], gc[:, 1], gc[:, 2]), "rgb(120,120,120)", 4))
    u = gt["up"] * 0.2
    static.append(line("true up after the fit", ([o[0], o[0] + u[0]], [o[1], o[1] + u[1]], [0, u[2]]), "rgb(120,120,120)", 8))

# ---------- per-frame layers ----------
steps = [t for t in range(0, T, a.stride) if np.isfinite(Tg[t]).all()]

def dynamic(t):
    p, col = lift(t, 6, False)
    tr = [cloud("this frame's depth", p, rgb(col), 2.5),
          line("camera now", frustum(Tg[t, :3, 3], Tg[t, :3, :3]), "red", 5)]
    for h, (nm, cs) in enumerate((("left", ("rgb(40,90,255)", "rgba(40,90,255,0.35)")), ("right", ("rgb(255,140,0)", "rgba(255,140,0,0.35)")))):
        tr.append(line("%s hand (faint = not seen this frame)" % nm, segs(hands[h, t]), cs[0] if seen[h, t] else cs[1], 6))
    po = [(Tm[t, :3, :3] @ pts.T).T + Tm[t, :3, 3] for pts, Tm in objs if np.isfinite(Tm[t]).all()]
    tr.append(cloud("objects (estimate)", np.concatenate(po) if po else np.zeros((0, 3)), "cyan", 2))
    if gt:
        tr.append(line("camera now, true", frustum(gt["cam"][t], gt["camR"][t]), "rgb(120,120,120)", 5))
        for h in (0, 1):
            tr.append(line("true %s hand" % ("left", "right")[h], segs(gt["hands"][h, t]), "rgb(110,110,110)", 6, "dot"))
        go_ = [ob[t] for ob in gt["objs"] if np.isfinite(ob[t]).all()]
        tr.append(cloud("objects (truth)", np.concatenate(go_) if go_ else np.zeros((0, 3)), "rgb(150,150,150)", 2))
    return tr

first = dynamic(steps[0])
n0 = len(static)
fig = go.Figure(data=static + first)
idx = list(range(n0, n0 + len(first)))
fig.frames = [go.Frame(name=str(t), data=dynamic(t), traces=idx) for t in steps]
fig.update_layout(
    title=dict(text="%s<br><sup>%s</sup>" % (os.path.basename(R_), " | ".join(info)), x=0.01),
    scene=dict(aspectmode="data", xaxis_title="x (m, first camera's forward)", yaxis_title="y (m)", zaxis_title="z (m, up)",
               camera=dict(eye=dict(x=-1.2, y=-1.2, z=0.9))),
    legend=dict(x=1.0, y=1.0, xanchor="right", font=dict(size=10), bgcolor="rgba(255,255,255,0.7)"), margin=dict(l=0, r=0, t=60, b=0), height=900,
    sliders=[dict(active=0, currentvalue=dict(prefix="frame "), pad=dict(t=30),
                  steps=[dict(label=str(t), method="animate", args=[[str(t)], dict(mode="immediate", frame=dict(duration=0, redraw=True), transition=dict(duration=0))]) for t in steps])],
    updatemenus=[dict(type="buttons", x=0.0, y=1.0, xanchor="left", buttons=[
        dict(label="play", method="animate", args=[None, dict(frame=dict(duration=150, redraw=True), fromcurrent=True, transition=dict(duration=0))]),
        dict(label="pause", method="animate", args=[[None], dict(mode="immediate", frame=dict(duration=0, redraw=False))])]),
        # flat views: the table should be a thin line at z = 0 from the side and the front
        dict(type="buttons", direction="right", x=0.12, y=1.0, xanchor="left", buttons=[
            dict(label=lb, method="relayout", args=[{"scene.camera": dict(eye=e, up=dict(x=0, y=0, z=1) if lb != "top" else dict(x=1, y=0, z=0),
                                                                         projection=dict(type=pr))}])
            for lb, e, pr in (("3D", dict(x=-1.2, y=-1.2, z=0.9), "perspective"), ("side (along y)", dict(x=0, y=-2.5, z=0), "orthographic"),
                              ("front (along x)", dict(x=-2.5, y=0, z=0), "orthographic"), ("top", dict(x=0, y=0, z=2.5), "orthographic"))])])
fig.write_html(out, include_plotlyjs="cdn")
print("wrote %s (%.1f MB), %d slider steps" % (out, os.path.getsize(out) / 1e6, len(steps)))
