"""Stage 6.6: fit each object's size and path to its SAM 2 mask over the whole clip. PROPOSED. Needs torch (CPU is enough).

    python pipeline/object_mask_fit.py --clip <clip> --poses obj_pose_megapose_rgb.npz --points obj_points.npz \
        --masks obj_masks_meshed.npz --out obj_pose_fit.npz [--hand_masks hand_masks_sam2.npz] [--depth depth_metric3d_rs.npz] [--gt <sequence folder>]

The pose estimator gives one guess per frame it ran on, each from a single colour image: the object shakes, spins
about any axis it looks alike around, and draws smaller or larger than its mask. The mask is the steady signal.
One solve per object over all frames:

  unknowns   one size factor for the mesh (the whole clip); per frame a position and a small turn, in the world.
  start      the estimator's poses with each rotation replaced by the one its neighbours agree on
             (stage6_objects.smooth_object), carried to every frame.
  inside     the mesh's surface points, drawn through the camera, should land inside the mask;
  cover      the mask's outline should have drawn points near it. Outline next to a hand mask, another object's
             mask or the image border is left out (it is a cut, not the object's edge), and so is everything under
             a hand or another object;
  still      the position and the turn change as little as possible from frame to frame, counted linearly, so
             an object that is not being moved comes out exactly still and a moved one is not held back much;
  smooth     no sudden change of speed;
  size       the size factor starts at, and stays near, the factor that makes the drawn mesh cover as much picture
             as its mask on the frames that show the whole object (mask_size; 5 Dec: held near 1 before, a mesh
             2.2 times too long stayed 1.8 times too long and spilled over the hand); the turn stays near the start;
  depth      with --depth, the object's centre stays near the metric depth map's reading inside the mask plus
             half the object's thickness. Without it, one camera cannot tell bigger from closer, and the size
             factor only moves as far as the camera's own motion can show.

Frames with no usable mask take their pose from the frames around them through the "still" and "smooth" terms.
Writes the layout of stage6_objects.py's poses file: T_cam_obj, T_world_obj, held (moving, by the fitted path),
mesh_scale, obj_ids, registered, vis_px, plus fit_inside_px and fit_cover_px (N, T) before/after for the table.
The surface points file is not rewritten: multiply an object's points by mesh_scale about their mean to draw it.
--gt prints centre error, size against the true mesh and frame-to-frame movement, before and after; scoring only.
"""
import argparse, os, sys
import cv2, numpy as np, torch
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import stage6_objects as s6o  # noqa: E402

DOWN, NPTS, NOUT = 4, 600, 48


def rodrigues(r):
    th = r.norm(dim=1, keepdim=True).clamp(min=1e-8); k = r / th; K = torch.zeros(len(r), 3, 3, dtype=r.dtype)
    K[:, 0, 1], K[:, 0, 2], K[:, 1, 0], K[:, 1, 2], K[:, 2, 0], K[:, 2, 1] = -k[:, 2], k[:, 1], k[:, 2], -k[:, 0], -k[:, 1], k[:, 0]
    return torch.eye(3, dtype=r.dtype) + torch.sin(th)[..., None] * K + (1 - torch.cos(th))[..., None] * (K @ K)


def mask_inputs(M, HM, W, H):
    """Per frame: distance-to-mask field (0 inside the mask and under hands), outline points (NOUT, 2) and whether the frame is usable."""
    T = len(M); field = np.zeros((T, H // DOWN, W // DOWN), np.float32); outl = np.zeros((T, NOUT, 2), np.float32); use = np.zeros(T, bool); cov = np.zeros(T, bool)
    k = np.ones((11, 11), np.uint8)
    for t in range(T):
        m = M[t]
        if m.sum() < 200:
            continue
        hand = cv2.dilate((HM[0, t] | HM[1, t]).astype(np.uint8), k).astype(bool) if HM is not None and t < HM.shape[1] else np.zeros_like(m)
        f = cv2.distanceTransform((~m).astype(np.uint8), cv2.DIST_L2, 3); f[hand] = 0
        field[t] = cv2.resize(f, (W // DOWN, H // DOWN), interpolation=cv2.INTER_AREA); use[t] = True
        cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); c = max(cs, key=len)[:, 0]
        keep = ~hand[c[:, 1], c[:, 0]] & (c[:, 0] > 3) & (c[:, 0] < W - 4) & (c[:, 1] > 3) & (c[:, 1] < H - 4); c = c[keep]
        if len(c) >= NOUT:
            outl[t] = c[np.linspace(0, len(c) - 1, NOUT).astype(int)]; cov[t] = True
    return field, outl, use, cov


def mask_size(Tw0, pts, K, Tcw, Mo, HM, log):
    """The size factor that makes the drawn mesh cover as much picture as its mask, at the start poses' distance.
    Only frames where the whole object is in view are used: a mask of 300 px or more that touches neither a hand
    mask (dilated) nor the image border. Per frame the factor is sqrt(mask area / drawn area), the drawn area being
    the surface points rasterised and closed; the median over frames is applied and the loop repeats until the
    median is within 2% of 1. Returns (factor, frames used); (1, 0) when fewer than 5 frames qualify."""
    T, H, W = Mo.shape; k = np.ones((15, 15), np.uint8); mean = pts.mean(0); fr = []
    for t in range(0, T, 3):
        m = Mo[t]
        if m.sum() < 300 or m[:3].any() or m[-3:].any() or m[:, :3].any() or m[:, -3:].any():
            continue
        if HM is not None and t < HM.shape[1] and (m & (cv2.dilate((HM[0, t] | HM[1, t]).astype(np.uint8), k) > 0)).any():
            continue
        fr.append(t)
    if len(fr) < 5:
        log("  size from the mask: only %d frames show the whole object; not applied" % len(fr)); return 1.0, len(fr)
    fr = np.array(fr)[np.linspace(0, len(fr) - 1, min(len(fr), 60)).astype(int)]; s = 1.0; area = np.array([Mo[t].sum() for t in fr], float)
    for it in range(6):
        r = []
        for t, am in zip(fr, area):
            Xc = (Tw0[t, :3, :3] @ (s * (pts - mean) + mean).T).T + Tw0[t, :3, 3]; Xc = Xc @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
            if (Xc[:, 2] < 0.05).any():
                continue
            uv = np.round((Xc @ K.T)[:, :2] / Xc[:, 2:]).astype(int); ok = (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)
            if ok.mean() < 0.8:
                continue
            im = np.zeros((H, W), np.uint8); im[uv[ok, 1], uv[ok, 0]] = 1; kk = int(max(5, 3 * np.sqrt(am / len(pts)))) | 1
            ad = cv2.morphologyEx(im, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kk, kk))).sum()
            if ad >= 50:
                r.append(np.sqrt(am / ad))
        if len(r) < 5:
            break
        m_ = float(np.median(r)); s = float(np.clip(s * m_, 0.2, 5.0))
        if abs(np.log(m_)) < 0.02:
            break
    log("  size from the mask: factor %.3f from %d frames that show the whole object" % (s, len(fr)))
    return s, len(fr)


def fit_object(Tw0, pts, K, Tcw, field, outl, use, cov, zmask, cfg, log, s0=1.0):
    T = len(Tw0); tt = lambda x: torch.as_tensor(x, dtype=torch.float64)  # noqa: E731
    P = tt(pts[np.linspace(0, len(pts) - 1, NPTS).astype(int)]); mean = tt(pts.mean(0)); thick = float(np.sort(pts.max(0) - pts.min(0))[0])
    R0, c0 = tt(Tw0[:, :3, :3]), tt(Tw0[:, :3, 3]); Rc, tc = tt(Tcw[:, :3, :3]), tt(Tcw[:, :3, 3]); Kt = tt(K)
    u = torch.as_tensor(np.where(use)[0]); uc = torch.as_tensor(np.where(cov)[0]); Fd = torch.as_tensor(field[use])[:, None].double(); O = tt(outl[cov])
    Hf, Wf = field.shape[1:]; zm = tt(np.nan_to_num(zmask)); zok = tt(np.isfinite(zmask).astype(float))
    pos = c0.clone().requires_grad_(True); rot = torch.zeros(T, 3, dtype=torch.float64).add_(1e-6).requires_grad_(True); ls0 = float(np.log(s0)); ls = torch.full((), ls0, dtype=torch.float64, requires_grad=True)
    hub = lambda d, k: torch.where(d < k, d ** 2, 2 * k * d - k * k)  # noqa: E731

    def draw():
        R = rodrigues(rot) @ R0; s = torch.exp(ls)
        Xw = torch.einsum("tij,nj->tni", R, s * (P - mean) + mean) + pos[:, None]
        Xc = torch.einsum("tij,tnj->tni", Rc, Xw) + tc[:, None]; uv = torch.einsum("ij,tnj->tni", Kt, Xc); uv = uv[..., :2] / uv[..., 2:].clamp(min=0.05)
        cc = torch.einsum("tij,tj->ti", Rc, torch.einsum("tij,j->ti", R, mean) + pos) + tc
        return uv, cc, s, R

    def terms():
        uv, cc, s, Rall = draw(); out = {}
        g = torch.stack([(uv[u][..., 0] / DOWN + 0.5) / Wf * 2 - 1, (uv[u][..., 1] / DOWN + 0.5) / Hf * 2 - 1], -1)
        d_in = torch.nn.functional.grid_sample(Fd, g[:, None], align_corners=False, padding_mode="border")[:, 0, 0]
        # a point drawn outside the image still counts: as far outside as it is
        off = (torch.relu(-uv[u][..., 0]) + torch.relu(uv[u][..., 0] - Wf * DOWN) + torch.relu(-uv[u][..., 1]) + torch.relu(uv[u][..., 1] - Hf * DOWN))
        d_cov = torch.cdist(O, uv[uc]).min(dim=2).values if len(uc) else torch.zeros(1, 1, dtype=torch.float64)
        out["inside"] = hub(d_in + off, cfg["huber_px"]).mean() / cfg["sigma_px"] ** 2
        out["cover"] = hub(d_cov, cfg["huber_px"]).mean() / cfg["sigma_px"] ** 2 * (len(uc) / max(len(u), 1))
        v = pos[1:] - pos[:-1]; w = Rall[1:] - Rall[:-1]            # the whole rotation's change, not only the correction's: the start itself shakes
        out["still"] = (torch.sqrt((v ** 2).sum(1) + 1e-10).mean() / cfg["sigma_step_m"] + torch.sqrt((w ** 2).sum((1, 2)) + 1e-10).mean() / cfg["sigma_turn_rad"]) * T / max(len(u), 1)
        out["smooth"] = (pos[2:] - 2 * pos[1:-1] + pos[:-2]).pow(2).sum(1).mean() / cfg["sigma_acc_m"] ** 2 * T / max(len(u), 1)
        out["size"] = (ls - ls0) ** 2 / cfg["sigma_logsize"] ** 2 + (rot ** 2).sum(1).mean() / cfg["sigma_rot_rad"] ** 2
        if zok.sum() > 0:
            out["depth"] = (zok * (cc[:, 2] - zm - 0.5 * s * thick) ** 2).sum() / zok.sum() / cfg["sigma_depth_m"] ** 2
        return out, d_in, d_cov

    with torch.no_grad():
        t0, din0, dcov0 = terms()
    opt = torch.optim.Adam([{"params": [pos], "lr": 0.002}, {"params": [rot], "lr": 0.004}, {"params": [ls], "lr": 0.004}])
    for it in range(cfg["iters"]):
        opt.zero_grad(); loss = sum(terms()[0].values()); loss.backward(); opt.step()
    with torch.no_grad():
        t1, din1, dcov1 = terms(); R = (rodrigues(rot) @ R0).numpy(); s = float(torch.exp(ls))
    Tw = np.tile(np.eye(4), (T, 1, 1)); Tw[:, :3, :3] = R
    # the mesh is scaled about its points' mean: fold that into the pose's translation so pose @ (s * p) draws the same thing
    Tw[:, :3, 3] = pos.detach().numpy() + np.einsum("tij,j->ti", R, (1 - s) * pts.mean(0))
    log("  size factor %.3f | inside %.1f -> %.1f px, outline to drawn points %.1f -> %.1f px | cost %s" % (
        s, float(din0.mean()), float(din1.mean()), float(dcov0.mean()), float(dcov1.mean()), "  ".join("%s %.2f->%.2f" % (k, float(t0[k]), float(t1[k])) for k in t1)))
    fi = np.full((2, T), np.nan); fc = np.full((2, T), np.nan); fi[0, use], fi[1, use] = din0.mean(1).numpy(), din1.mean(1).numpy()
    if cov.any():
        fc[0, cov], fc[1, cov] = dcov0.mean(1).numpy(), dcov1.mean(1).numpy()
    return Tw, s, fi, fc


def run(a):
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = len(Twc); K = c["cam_K"]; W, H = meta["image_size"]
    po = np.load(a.poses); N = po["T_cam_obj"].shape[0]; P = np.full((N, T, 4, 4), np.nan); n = min(T, po["T_cam_obj"].shape[1]); P[:, :n] = po["T_cam_obj"][:, :n]
    pts = np.load(a.points, allow_pickle=True)["obj_points"]; mz = np.load(a.masks, allow_pickle=True); M = mz["masks"]; see = mz["see_through"] if "see_through" in mz.files else np.zeros(0, bool); HM = np.load(a.hand_masks)["masks"] if a.hand_masks and os.path.exists(a.hand_masks) else None
    D = {"depth": np.load(a.depth)["depth"]} if a.depth and os.path.exists(a.depth) else None    # read once: an npz array is unpacked again on every access
    hand_J = clipdata.load(a.hands_clip)[1]["hand_joints"] if a.hands_clip else None
    cfg = dict(sigma_px=3.0, huber_px=10.0, sigma_step_m=a.sigma_step_m, sigma_turn_rad=a.sigma_turn, sigma_acc_m=0.002, sigma_logsize=a.sigma_logsize, sigma_rot_rad=1.0, sigma_depth_m=a.sigma_depth_m, iters=a.iters)
    Tw = np.full((N, T, 4, 4), np.nan); scale = np.ones(N); held = np.zeros((N, T), bool); FI = np.full((N, 2, T), np.nan); FC = np.full((N, 2, T), np.nan)
    Tw_start = np.full((N, T, 4, 4), np.nan)
    HM_in = HM
    for o in range(N):
        HM = HM_in
        Tw0, ok = s6o.smooth_object(np.einsum("tij,tjk->tik", Twc, P[o]), half=15)    # rotation: what the 31 estimates around agree on (about 3 s)
        if not np.isfinite(Tw0).all() or o >= len(M):
            print("object %d: no poses to start from" % o); continue
        Tw_start[o] = Tw0; Mo = M[o][:T]; HM_all = HM_in
        if a.others_occlude and len(M) > 1:            # another object lying across this one hides it, as a hand does: its mask is a cut, not this object's edge
            oth = np.zeros_like(Mo); hands = np.zeros_like(Mo)
            for j in range(len(M)):
                if j != o:
                    oth |= M[j][:T]
            if HM_all is not None:
                n_h = min(T, HM_all.shape[1]); hands[:n_h] = HM_all[0, :n_h] | HM_all[1, :n_h]
            HM = np.stack([hands, oth & ~Mo])
        field, outl, use, cov = mask_inputs(Mo, HM, W, H); zmask = np.full(T, np.nan); glass = o < len(see) and bool(see[o])
        if glass:                                              # see-through (obj_see_through.py --mode frames): the depth map reads what is behind it, so no depth map, and the mesh's own size
            n_z = 0
            if hand_J is not None:                             # its distance is the holding hand's instead (tested: 1.13 of true against 2.2 from the fit alone)
                from obj_see_through import hand_distance
                Pc = np.einsum("tij,tjk->tik", Tcw, Tw0); zh = hand_distance(o, T, M, Pc[None].repeat(o + 1, 0), pts[o].mean(0), K, Tcw, hand_J, [j for j in range(len(M)) if j != o])
                zmask[:] = zh - 0.5 * float(np.sort(pts[o].max(0) - pts[o].min(0))[0]); zmask[~use] = np.nan; n_z = int(np.isfinite(zmask).sum())      # the depth term adds half the thickness back
            print("object %d: see-through: no depth map reading used, size held at the mesh's own%s" % (o, "; distance from the holding hand on %d frames" % n_z if hand_J is not None else ""))
        if D is not None and not glass:
            for t in np.where(use)[0]:
                if t < len(D["depth"]):
                    z = D["depth"][t].astype(np.float32); z = z[cv2.resize(Mo[t].astype(np.uint8), (z.shape[1], z.shape[0]), interpolation=cv2.INTER_NEAREST).astype(bool)]
                    if len(z) > 20:
                        zmask[t] = float(np.median(z))
        print("object %d: %d frames with a mask, %d with a usable outline%s" % (o, use.sum(), cov.sum(), ", %d with depth" % np.isfinite(zmask).sum() if D is not None else ""))
        if use.sum() < 10:
            Tw[o] = Tw0; continue
        k = np.where(np.isfinite(zmask))[0]
        if len(k) >= 10:                                       # start at the depth map's distance: the pose estimator's is the worst thing it gives (148 mm off on a pilot can, the depth map 17)
            thick = float(np.sort(pts[o].max(0) - pts[o].min(0))[0]); cc = np.einsum("tij,tj->ti", Tcw[:, :3, :3], np.einsum("tij,j->ti", Tw0[:, :3, :3], pts[o].mean(0)) + Tw0[:, :3, 3]) + Tcw[:, :3, 3]
            f = (zmask[k] + 0.5 * thick) / cc[k, 2]; f = np.array([np.median(f[max(0, i - 7):i + 8]) for i in range(len(k))]); f = np.interp(np.arange(T), k, f)
            Tw0 = Tw0.copy(); Tw0[:, :3, 3] += np.einsum("tij,tj->ti", Twc[:, :3, :3], (f - 1)[:, None] * cc)
        s0 = 1.0 if a.no_mask_size or glass else mask_size(Tw0, pts[o], K, Tcw, Mo, HM, print)[0]
        Tw[o], scale[o], FI[o], FC[o] = fit_object(Tw0, pts[o], K, Tcw, field, outl, use, cov, zmask, dict(cfg, sigma_logsize=0.03) if glass else cfg, print, s0)
        best = None                                            # the loop: measure the fitted mesh against its mask, resize, fit again with the size held
        for rnd in range(0 if a.no_mask_size or glass else a.size_rounds + 1):
            f, nfr = mask_size(Tw[o], scale[o] * pts[o], K, Tcw, Mo, HM, lambda *_: None)
            print("  round %d: the fitted mesh draws %.2f of its mask's width on %d whole-object frames" % (rnd, 1 / f, nfr))
            if nfr < 5:
                break
            if best is not None and abs(np.log(f)) >= best[0]:     # resizing made the match worse (the pose is what is wrong, not the size): keep the earlier fit
                print("  no better than the round before; that fit is kept"); Tw[o], scale[o], FI[o], FC[o] = best[1]; break
            best = (abs(np.log(f)), (Tw[o].copy(), scale[o], FI[o].copy(), FC[o].copy()))
            if abs(np.log(f)) < 0.05 or rnd == a.size_rounds:
                break
            Tw[o], scale[o], FI[o], FC[o] = fit_object(Tw0, pts[o], K, Tcw, field, outl, use, cov, zmask, dict(cfg, sigma_logsize=0.03), print, scale[o] * f)
        cen = np.einsum("tij,j->ti", Tw[o][:, :3, :3], scale[o] * pts[o].mean(0)) + Tw[o][:, :3, 3]
        held[o] = np.linalg.norm(cen[np.clip(np.arange(T) + 5, 0, T - 1)] - cen[np.clip(np.arange(T) - 5, 0, T - 1)], axis=1) > a.rest_m
        t = 0
        while t < T:                                           # a stretch the fitted path barely moves in: exactly one pose
            if held[o, t]:
                t += 1; continue
            e = t
            while e < T and not held[o, e]:
                e += 1
            if e - t >= 10:
                seg = Tw[o, t:e]; q = Rotation.from_matrix(seg[:, :3, :3]).as_quat(); Tm = seg[int((1 - np.abs(q @ q.T)).sum(1).argmin())].copy()
                Tm[:3, 3] = np.median(cen[t:e], 0) - Tm[:3, :3] @ (scale[o] * pts[o].mean(0)); Tw[o, t:e] = Tm
            t = e
    Pc = np.einsum("tij,otjk->otik", Tcw, Tw)
    np.savez_compressed(a.out, T_cam_obj=Pc, T_world_obj=Tw, held=held, obj_ids=po["obj_ids"], registered=np.isfinite(P).all((2, 3)), mesh_scale=scale,
                        vis_px=po["vis_px"] if "vis_px" in po.files else np.zeros((N, T)), fit_inside_px=FI, fit_cover_px=FC)
    print("wrote %s; size factors %s" % (a.out, np.round(scale, 3).tolist()))
    if a.gt:
        import json
        gt = np.load(a.gt + "/gt.npz"); og = np.load(a.gt + "/obj_gt.npz", allow_pickle=True); pr = np.load(a.gt + "/obj_prompts.npz"); G = gt["cam_T_cam_world"]; n = min(T, len(G))
        To = np.einsum("tij,otjk->otik", G[:n], og["obj_T_world"][:, :n])
        for o in range(N):
            if not np.isfinite(Tw[o]).all():
                continue
            f = pr["frame"]; j = max(range(len(f)), key=lambda j: (M[o][f[j]] & pr["masks"][j]).sum() / max((M[o][f[j]] | pr["masks"][j]).sum(), 1) if f[j] >= 0 else 0)
            tp = og["obj_points"][j]; ct = To[j, :, :3, :3] @ tp.mean(0) + To[j, :, :3, 3]; true_len = np.sort(tp.max(0) - tp.min(0))[-1]; est_len = np.sort(pts[o].max(0) - pts[o].min(0))[-1]
            for name, X, s in (("start", np.einsum("tij,tjk->tik", Tcw, Tw_start[o]), 1.0), ("fitted", Pc[o], scale[o])):
                ce = X[:n, :3, :3] @ (s * pts[o].mean(0)) + X[:n, :3, 3]; e = 1000 * np.linalg.norm(ce - ct, axis=1)
                Xw = np.einsum("tij,tjk->tik", Twc[:n], X[:n]); S = np.einsum("tij,nj->tni", Xw[:, :3, :3], s * pts[o][::20]) + Xw[:, None, :3, 3]
                st = 1000 * np.linalg.norm(np.diff(S, axis=0), axis=2).mean(1)
                print("  object %d %-6s: centre error median %.0f mm, within 20 mm %.0f%% | longest side est/true %.2f | surface points move per frame: median %.2f mm, 95th pct %.1f" % (
                    o, name, np.median(e), 100 * (e < 20).mean(), s * est_len / true_len, np.median(st), np.percentile(st, 95)))
            Sg = np.einsum("tij,nj->tni", og["obj_T_world"][j, :n, :3, :3], tp[::20]) + og["obj_T_world"][j, :n, None, :3, 3]; sg = 1000 * np.linalg.norm(np.diff(Sg, axis=0), axis=2).mean(1)
            print("  object %d truth : surface points move per frame: median %.2f mm, 95th pct %.1f" % (o, np.median(sg), np.percentile(sg, 95)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "poses", "points", "masks", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--others_occlude", type=int, default=0, help="1: the other objects' masks count as occluders of this one, like hand masks (5 Dec; no gain shown on the one clip tried); 0: only hands do"); ap.add_argument("--hand_masks", default=""); ap.add_argument("--depth", default=""); ap.add_argument("--gt", default=""); ap.add_argument("--iters", type=int, default=250)
    ap.add_argument("--hands_clip", default="", help="clip whose hand joints give a see-through object its distance (the mask-sized hands)")
    ap.add_argument("--sigma_step_m", type=float, default=0.0003, help="how freely the object moves between frames; smaller holds it stiller")
    ap.add_argument("--sigma_depth_m", type=float, default=0.05, help="how closely the centre follows the depth map's reading inside the mask")
    ap.add_argument("--sigma_turn", type=float, default=0.01, help="the same for turning (change of the rotation matrix per frame)")
    ap.add_argument("--rest_m", type=float, default=0.004, help="a fitted centre that moves less than this over 10 frames is at rest and gets one pose")
    ap.add_argument("--sigma_logsize", type=float, default=0.3, help="how far the size factor may leave the mask's size (log units)")
    ap.add_argument("--size_rounds", type=int, default=2, help="after the fit, how many times to re-measure the drawn mesh against its mask on whole-object frames, resize and fit again with the size held there")
    ap.add_argument("--no_mask_size", action="store_true", help="the fit as it was before 5 Dec: the size factor starts at 1 and is held near 1")
    run(ap.parse_args())
