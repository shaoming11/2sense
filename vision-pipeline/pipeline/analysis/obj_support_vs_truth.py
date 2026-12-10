"""Objects in the gravity frame against truth: do they stand on the table? Scoring only.

    python pipeline/analysis/obj_support_vs_truth.py <run folder> --poses obj_pose_fit.npz [more.npz ...] [--clip clip_final] [--depth depth_metric3d_rs.npz]

The overlay checks an object's outline from the head camera, and an outline is blind along the ray: a bigger object
further away, sunk into the table or tilted, draws the same. This scores what the overlay cannot see. Everything is
moved into the gravity frame (regravity_clip.frame_from_plane: table plane z = 0, up +z); truth after ONE rigid fit
of the true camera positions on the estimated ones (world_metrics.fit, no scale). Each found object is paired with
the true object whose centre it follows most closely in the camera frame.

Per pose file and object, median over the frames in each group (10th to 90th percentile in brackets):
  bottom, top      the lowest and highest surface point above the table plane (mm), ours and true;
  base spread      how far apart in height the lowest 3% of the surface points are (mm, 90th percentile of them
                   minus the lowest): near 0 when the object stands on a face, tens of mm when it rests on an edge
                   or a corner; the same on the true mesh beside it. (A principal-axis angle was tried first; it is
                   meaningless on a generated mesh whose three sides are nearly equal.)
  centre           3D distance between the surface-point centres, ours and true (mm);
  front vs depth   with --depth: on pixels inside the object's mask and not under a hand, the drawn front surface
                   minus the depth map, and minus the true front surface (mm). Front surface = the nearest point
                   in each 4 x 4 cell of the half-size depth grid, kept only where the cell has at least 3 points
                   (a single point may be from the back). And the depth map minus the true front surface, the depth's own error.
Turning, per object over all frames with a pose (printed after the groups):
  round axis       for an object round about an axis (both meshes: spread of the distance from the best axis under
                   25% of its mean), the angle between the fitted and the true axis in the world, ends not told apart,
                   median and 90th percentile (degrees); and each one's angle from vertical. Nothing is aligned first;
  spin             the signed turn about the vertical since the first frame with a pose, ours minus true, median
                   and 90th percentile of its size (degrees); nothing aligned. A round object's spin shows nowhere
                   in its outline: only a hand can tell it;
  turn error       the fitted rotation against the true one after ONE constant rotation that maps the mesh's axes
                   onto the true mesh's (the meshes are made separately), median and 90th percentile (degrees). It
                   absorbs any constant error: a jar lying on its side the whole clip scores 7 degrees. Read it as
                   "does the object turn when the truth does", not as "is it the right way up";
  turned in all    the sum of the frame-to-frame turns over the clip (degrees), ours and true: an object that spins
                   while it is only held shows as a large sum on our side.
Groups: frames where the true object rests on the table (true bottom within 15 mm of the plane and the true centre
moving under 4 mm over 10 frames), rests elsewhere (still, but higher: the lid on the container), and moving.
"""
import argparse, os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import clipdata, world_metrics  # noqa: E402,E401
from regravity_clip import frame_from_plane  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--poses", nargs="+", required=True)
ap.add_argument("--clip", default="clip_final"); ap.add_argument("--depth", default=""); ap.add_argument("--points", default="obj_points.npz")
ap.add_argument("--gt", default="", help="truth folder; default <run>/gt")
a = ap.parse_args(); R = a.run.rstrip("/"); gd = a.gt or R + "/gt"

_, c = clipdata.load(R + "/" + a.clip); Tw = c["cam_T_world_cam"]; T = len(Tw); Tcw = np.linalg.inv(Tw)
g = np.load(R + "/gravity_tracks.npz"); A = frame_from_plane(g["up_world_fused"], float(g["plane_d_world"]), Tw[0]); Tg = A @ Tw
gz = np.load(gd + "/gt.npz"); G = gz["cam_T_cam_world"][:T]; Gcw = np.linalg.inv(G)
ok = np.isfinite(Gcw).all((1, 2)) & np.isfinite(Tg).all((1, 2)); _, Rf, tf = world_metrics.fit(Gcw[ok, :3, 3], Tg[ok, :3, 3], with_scale=False)
go = np.load(gd + "/obj_gt.npz", allow_pickle=True); NG = len(go["obj_ids"])
pts_all = np.load(R + "/" + a.points, allow_pickle=True)["obj_points"]

def true_world(j):                                                   # (T, n, 3) in the gravity frame
    Q = go["obj_points"][j]; To = go["obj_T_world"][j][:T]
    return (np.einsum("tij,nj->tni", To[:, :3, :3], Q) + To[:, None, :3, 3]) @ Rf.T + tf

TRUE = [true_world(j) for j in range(NG)]

def _fib(n):
    i = np.arange(n) + 0.5; ph = np.arccos(1 - 2 * i / n); th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)


def round_axis(P):
    """(axis, spread): the direction about which the points are most nearly round"""
    Y = P[::max(1, len(P) // 1500)] - P.mean(0); best = (np.inf, None)
    for n in _fib(3000)[:1500]:                                     # one hemisphere
        r = np.linalg.norm(Y - np.outer(Y @ n, n), axis=1); s_ = np.std(r) / np.mean(r)
        if s_ < best[0]:
            best = (s_, n)
    return best[1], best[0]


def base_spread(Z):
    z = np.sort(Z, axis=-1)[..., :max(3, int(0.03 * Z.shape[-1]))]
    return np.percentile(z, 90, axis=-1) - z[..., 0]

def groups(j):
    Y = TRUE[j]; cen = Y.mean(1); bot = Y[..., 2].min(1)
    mv = np.full(T, np.inf); i = np.arange(T); f = np.isfinite(cen).all(1)
    a_, b_ = np.clip(i - 5, 0, T - 1), np.clip(i + 5, 0, T - 1); mv = np.linalg.norm(cen[b_] - cen[a_], axis=1)
    still = f & (mv < 0.004)
    return {"rests on table": still & (np.abs(bot) < 0.015), "rests elsewhere": still & (bot >= 0.015), "moving": f & ~still}

D = M = HM = Kh = None
if a.depth:
    dz = np.load(R + "/" + a.depth); D = dz["depth"].astype(np.float32); Kh = dz["K_half"]; _, H, W = D.shape
    m = np.load(R + "/obj_masks_meshed.npz")["masks"]; M = m[:, :, ::m.shape[2] // H, ::m.shape[3] // W][:, :, :H, :W]
    hm = np.load(R + "/hand_masks_sam2.npz")["masks"]; HM = hm[:, :, ::hm.shape[2] // H, ::hm.shape[3] // W][:, :, :H, :W].any(0)

def front(Xc, cell=4, need=3):
    """nearest point per cell on the half-size grid, where the cell has enough points; (H, W) metres or nan"""
    uv = Xc @ Kh.T; k = Xc[:, 2] > 0.05; u = (uv[k, 0] / uv[k, 2]).astype(int); v = (uv[k, 1] / uv[k, 2]).astype(int); z = Xc[k, 2]
    k2 = (u >= 0) & (u < W) & (v >= 0) & (v < H); u, v, z = u[k2], v[k2], z[k2]
    hc, wc = H // cell + 1, W // cell + 1; ci = (v // cell) * wc + u // cell
    zmin = np.full(hc * wc, np.inf); np.minimum.at(zmin, ci, z); n = np.bincount(ci, minlength=hc * wc)
    zmin[n < need] = np.nan; zmin[~np.isfinite(zmin)] = np.nan
    return np.repeat(np.repeat(zmin.reshape(hc, wc), cell, 0), cell, 1)[:H, :W]

def q(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return "%5.0f (%4.0f to %4.0f)" % (np.median(x), *np.percentile(x, [10, 90])) if len(x) else "    -"

for pf in a.poses:
    z = np.load(R + "/" + pf, allow_pickle=True); P = z["T_world_obj"].astype(float)[:, :T]; sc = z["mesh_scale"] if "mesh_scale" in z.files else np.ones(len(P))
    print("%s" % pf)
    for o in range(len(P)):
        pts = pts_all[o] * sc[o]; okf = np.isfinite(P[o]).all((1, 2))
        X = (np.einsum("tij,nj->tni", A[None, :3, :3] @ P[o][:, :3, :3], pts) + (np.einsum("ij,tj->ti", A[:3, :3], P[o][:, :3, 3]) + A[:3, 3])[:, None])
        cen = X.mean(1)
        if not okf.any():
            continue
        j = int(np.argmin([np.nanmedian(np.linalg.norm(cen[okf] - Y.mean(1)[okf], axis=1)) for Y in TRUE]))
        Y = TRUE[j]; gr = groups(j)
        print("  object %d (%s), paired with true %s; size factor %.3f; mesh %s mm, true %s mm" % (
            o, str(z["obj_ids"][o]) if "obj_ids" in z.files else o, go["obj_ids"][j], sc[o],
            np.round(1000 * np.ptp(pts, 0)).astype(int).tolist(), np.round(1000 * np.ptp(go["obj_points"][j], 0)).astype(int).tolist()))
        Rt = np.einsum("ij,tjk->tik", Rf, go["obj_T_world"][j][:T, :3, :3]); Ro_ = P[o][:, :3, :3]; k = okf & np.isfinite(Rt).all((1, 2))
        ax_line = ""
        af, sf = round_axis(pts_all[o]); at, st_ = round_axis(go["obj_points"][j])
        if sf < 0.25 and st_ < 0.25 and k.sum() >= 5:
            wf = np.einsum("ij,tjk,k->ti", A[:3, :3], Ro_[k], af); wt = np.einsum("tij,j->ti", Rt[k], at); upz = np.array([0, 0, 1.0])   # both in the gravity frame
            angd = lambda x, y: np.degrees(np.arccos(np.clip(np.abs((x * y).sum(-1)), 0, 1)))  # noqa: E731
            ax_line = "    round axis: off the true axis %s deg | from vertical %s, true %s" % (q(angd(wf, wt)), q(angd(wf, upz[None])), q(angd(wt, upz[None])))
        if k.sum() >= 5:
            U, _, Vt = np.linalg.svd(np.einsum("tji,tjk->ik", Ro_[k], Rt[k])); Cm = U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt   # R_fit C ~ R_true
            ang = lambda A, B: np.degrees(np.arccos(np.clip((np.einsum("tij,tij->t", A, B) - 1) / 2, -1, 1)))  # noqa: E731
            e = ang(Ro_[k] @ Cm, Rt[k]); kk = np.where(k)[0]; st = (np.diff(kk) == 1)
            tf_, tt_ = ang(Ro_[kk[1:]][st], Ro_[kk[:-1]][st]), ang(Rt[kk[1:]][st], Rt[kk[:-1]][st])
            from scipy.spatial.transform import Rotation as Rot
            Rg = np.einsum("ij,tjk->tik", A[:3, :3], Ro_[k]); t0 = 0
            yf = np.degrees(Rot.from_matrix(Rg @ Rg[t0].T).as_rotvec()[:, 2]); yt = np.degrees(Rot.from_matrix(Rt[k] @ Rt[k][t0].T).as_rotvec()[:, 2])
            turn_line = "    turning: spin about the vertical, ours minus true %s deg | error after one mesh alignment %s deg | turned in all %.0f deg, true %.0f" % (
                q(np.abs(yf - yt)), q(e), np.nansum(tf_), np.nansum(tt_))
        else:
            turn_line = ""
        for name, m in gr.items():
            f = np.where(m & okf)[0]
            if len(f) < 5:
                continue
            bo, to, bt, tt = X[f, :, 2].min(1), X[f, :, 2].max(1), Y[f, :, 2].min(1), Y[f, :, 2].max(1)
            ce = np.linalg.norm(cen[f] - Y[f].mean(1), axis=1)
            tl, tlt = 1000 * base_spread(X[f, :, 2]), 1000 * base_spread(Y[f, :, 2])
            s = "    %-16s %4d fr | bottom %s, true %s | top %s, true %s | base spread %s, true %s | centre %s" % (
                name, len(f), q(1000 * bo), q(1000 * bt), q(1000 * to), q(1000 * tt), q(tl), q(tlt), q(1000 * ce))
            if D is not None:
                dd, dt, dm = [], [], []
                for t in f[::4]:
                    Xc = (X[t] - Tg[t, :3, 3]) @ Tg[t, :3, :3]; Yc = (Y[t] - Tg[t, :3, 3]) @ Tg[t, :3, :3]
                    fo, ft = front(Xc), front(Yc); k = np.isfinite(fo) & M[o, t] & ~HM[t] & (D[t] > 0.05)
                    if k.sum() >= 20:
                        dd.append(np.median(fo[k] - D[t][k]))
                    k3 = np.isfinite(ft) & M[o, t] & ~HM[t] & (D[t] > 0.05)
                    if k3.sum() >= 20:
                        dm.append(np.median(D[t][k3] - ft[k3]))
                    k2 = np.isfinite(fo) & np.isfinite(ft)
                    if k2.sum() >= 20:
                        dt.append(np.median(fo[k2] - ft[k2]))
                s += " | front minus depth map %s, minus true front %s | depth map minus true front %s" % (q(1000 * np.array(dd)), q(1000 * np.array(dt)), q(1000 * np.array(dm)))
            print(s)
        if ax_line:
            print(ax_line)
        if turn_line:
            print(turn_line)
