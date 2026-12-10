"""Stage 6.6: fit each object's size and path to its SAM 2 mask over the whole clip. PROPOSED. Needs torch (CPU is enough).

    python pipeline/object_mask_fit.py --clip <clip> --poses obj_pose_megapose_rgb.npz --points obj_points.npz \
        --masks obj_masks_meshed.npz --out obj_pose_fit.npz [--hand_masks hand_masks_sam2.npz] [--depth depth_metric3d_rs.npz] [--gt <sequence folder>]

The pose estimator gives one guess per frame it ran on, each from a single colour image: the object shakes, spins
about any axis it looks alike around, and draws smaller or larger than its mask. The mask is the steady signal.
One solve per object over all frames:

  unknowns   one size factor for the mesh (the whole clip); per frame a position and a small turn, in the world.
  start      the estimator's poses with each rotation replaced by the one its neighbours agree on
             (stage6_objects.smooth_object), carried to every frame. With --one_turn (6 Dec): one rotation for the
             whole clip, so the object turns only where its outline shows a turn. Which one: rotation_candidates()
             (the estimates' favourite and, with --support, the mesh resting on each face that has area, 4 turns
             each); a short fit from each, with the visible surface's depth, and the lowest cost wins. (The
             estimates' favourite alone laid the jar on its side, 85 degrees off.) Without it, an object that looks alike from several sides (a jar) takes the estimator's jumps
             between look-alike rotations: on sweep 2 scene_01 O001 6713 the jar spun up to 170 degrees while the
             true jar turned at most 24, and only while carried.
  inside     the mesh's surface points, drawn through the camera, should land inside the mask;
  cover      the mask's outline should have drawn points near it. Outline next to a hand mask, another object's
             mask or the image border is left out (it is a cut, not the object's edge), and so is everything under
             a hand or another object;
  still      the position and the turn change as little as possible from frame to frame, counted linearly, so
             an object that is not being moved comes out exactly still and a moved one is not held back much.
             With --follow_hands (6 Dec), on frames where a hand carries the object, its turn about the vertical is
             expected to equal that hand's rather than none (carried_by_hand; the whole turn without --support);
             and the start turns with the hand there;
  smooth     no sudden change of speed;
  size       the size factor starts at, and stays near, the factor that makes the drawn mesh cover as much picture
             as its mask on the frames that show the whole object (mask_size; 5 Dec: held near 1 before, a mesh
             2.2 times too long stayed 1.8 times too long and spilled over the hand); the turn stays near the start;
  depth      with --depth, the object's centre stays near the metric depth map's reading inside the mask plus
             half the object's thickness. Without it, one camera cannot tell bigger from closer, and the size
             factor only moves as far as the camera's own motion can show.

  surface    with --depth_points (6 Dec): the drawn points that face the camera (nearest in their 8 x 8 pixel cell,
             re-read every 25 steps) lie at the depth map's reading under them, where that pixel is inside the
             mask, not under a hand, and has a reading; Huber, --sigma_surface_m. In place of the centre-only
             "depth" term, which guesses the object's thickness.
  below      with --support (6 Dec): no surface point lower than the table plane (gravity_tracks.npz's plane, less
             --support_tol), on every frame. Not used when gravity_tracks flags its own plane (flag_bad_fit: the clip's
             two halves disagree on up by more than 5 degrees) unless --support_flagged. The outline cannot tell a bigger object further away from a smaller one
             nearer; on a camera looking down, further away is also lower, so a too-big fit sinks into the table
             (sweep 2 scene_01 O001 6713: the container's bottom a median 65 mm below the table). The plane decides.
  flat       with --support: on frames where the object is still (its centre moves under --rest_m over 10 frames)
             and its lowest point is within --support_touch of the table, its lowest points (3%) all lie on the
             plane: it stands on a face, not on an edge. Which frames those are is re-read from the current fit
             every 25 steps. An object resting on another object is not touched by either term. (Tried 6 Dec:
             leaving out frames with a hand within 3 cm, so a hand could hold an object on an edge. On the jar,
             whose true turn while held is a spin about the vertical, it let the hand's tilt through: 6 to 9
             degrees of false tilt against a true 2. Not kept.)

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


def fit_object(Tw0, pts, K, Tcw, field, outl, use, cov, zmask, cfg, log, s0=1.0, Dobj=None, info=None):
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
        return uv, cc, s, R, Xw

    sup = cfg.get("support"); gate = torch.zeros(T, dtype=torch.float64); nlow = max(3, int(0.03 * len(P)))
    fol = tt(cfg["follow"]) if cfg.get("follow") is not None else None                   # (T-1, 3, 3) expected turn per step
    if sup is not None:
        upv = tt(sup[0])

    def heights(Xw):
        return torch.einsum("tni,i->tn", Xw, upv) + sup[1]

    vis = torch.zeros(T, len(P), dtype=torch.bool)
    if Dobj is not None:                                         # (T, h, w) depth where it may be used, else 0; the grid is the depth map's
        Dt = torch.as_tensor(Dobj)[:, None]; dh, dw = Dobj.shape[1:]; fy = dh / (Hf * DOWN)
        du = torch.as_tensor(np.where((Dobj > 0).any((1, 2)))[0])

    def revis():
        with torch.no_grad():
            uv, _, _, _, Xw = draw(); Xc = torch.einsum("tij,tnj->tni", Rc, Xw) + tc[:, None]; z = Xc[..., 2]
            cell = ((uv[..., 1] * fy / 8).long().clamp(0, dh // 8) * (dw // 8 + 1) + (uv[..., 0] * fy / 8).long().clamp(0, dw // 8))
            zmin = torch.full((T, (dh // 8 + 1) * (dw // 8 + 1)), float("inf"), dtype=z.dtype).scatter_reduce(1, cell, z, "amin")
            vis.copy_(z <= torch.gather(zmin, 1, cell) + 0.01)

    def regate():
        with torch.no_grad():
            _, _, _, _, Xw = draw(); low = heights(Xw).min(1).values; cen = Xw.mean(1); i = torch.arange(T)
            mv = (cen[(i + 5).clamp(max=T - 1)] - cen[(i - 5).clamp(min=0)]).norm(dim=1)
            gate.copy_(((mv < cfg["rest_m"]) & (low < cfg["support_touch"])).double())

    def terms():
        uv, cc, s, Rall, Xw = draw(); out = {}
        g = torch.stack([(uv[u][..., 0] / DOWN + 0.5) / Wf * 2 - 1, (uv[u][..., 1] / DOWN + 0.5) / Hf * 2 - 1], -1)
        d_in = torch.nn.functional.grid_sample(Fd, g[:, None], align_corners=False, padding_mode="border")[:, 0, 0]
        # a point drawn outside the image still counts: as far outside as it is
        off = (torch.relu(-uv[u][..., 0]) + torch.relu(uv[u][..., 0] - Wf * DOWN) + torch.relu(-uv[u][..., 1]) + torch.relu(uv[u][..., 1] - Hf * DOWN))
        d_cov = torch.cdist(O, uv[uc]).min(dim=2).values if len(uc) else torch.zeros(1, 1, dtype=torch.float64)
        out["inside"] = hub(d_in + off, cfg["huber_px"]).mean() / cfg["sigma_px"] ** 2
        out["cover"] = hub(d_cov, cfg["huber_px"]).mean() / cfg["sigma_px"] ** 2 * (len(uc) / max(len(u), 1))
        v = pos[1:] - pos[:-1]; w = Rall[1:] - Rall[:-1]            # the whole rotation's change, not only the correction's: the start itself shakes
        if fol is not None:                                            # carried: the expected turn is the hand's
            w = Rall[1:] - torch.einsum("tij,tjk->tik", fol, Rall[:-1])
        out["still"] = (torch.sqrt((v ** 2).sum(1) + 1e-10).mean() / cfg["sigma_step_m"] + torch.sqrt((w ** 2).sum((1, 2)) + 1e-10).mean() / cfg["sigma_turn_rad"]) * T / max(len(u), 1)
        out["smooth"] = (pos[2:] - 2 * pos[1:-1] + pos[:-2]).pow(2).sum(1).mean() / cfg["sigma_acc_m"] ** 2 * T / max(len(u), 1)
        out["size"] = (ls - ls0) ** 2 / cfg["sigma_logsize"] ** 2 + (rot ** 2).sum(1).mean() / cfg["sigma_rot_rad"] ** 2
        if zok.sum() > 0 and Dobj is None:
            out["depth"] = (zok * (cc[:, 2] - zm - 0.5 * s * thick) ** 2).sum() / zok.sum() / cfg["sigma_depth_m"] ** 2
        if Dobj is not None and len(du):
            g2 = torch.stack([(uv[du][..., 0] * fy + 0.5) / dw * 2 - 1, (uv[du][..., 1] * fy + 0.5) / dh * 2 - 1], -1).float()
            dz = torch.nn.functional.grid_sample(Dt[du], g2[:, None], mode="nearest", align_corners=False)[:, 0, 0].double()
            zc = (torch.einsum("tij,tnj->tni", Rc[du], Xw[du]) + tc[du][:, None])[..., 2]
            w = (dz > 0.05) & vis[du]
            if w.any():
                out["surface"] = hub((zc - dz)[w].abs(), 2 * cfg["sigma_surface_m"]).mean() / cfg["sigma_surface_m"] ** 2
        if sup is not None:
            low = -torch.topk(-heights(Xw), nlow, dim=1).values                # each frame's lowest points, height above the plane
            out["below"] = torch.relu(-low - cfg["support_tol"]).pow(2).mean() / cfg["sigma_support_m"] ** 2 * nlow
            if gate.sum() > 0:
                out["flat"] = (gate[:, None] * low.pow(2)).sum() / gate.sum() / nlow / cfg["sigma_support_m"] ** 2
        return out, d_in, d_cov

    if sup is not None:
        regate()
    if Dobj is not None:
        revis()
    with torch.no_grad():
        t0, din0, dcov0 = terms()
    opt = torch.optim.Adam([{"params": [pos], "lr": 0.002}, {"params": [rot], "lr": 0.004}, {"params": [ls], "lr": 0.004}])
    for it in range(cfg["iters"]):
        if sup is not None and it % 25 == 0:
            regate()
        if Dobj is not None and it % 25 == 0:
            revis()
        opt.zero_grad(); loss = sum(terms()[0].values()); loss.backward(); opt.step()
    if sup is not None:
        regate()
    with torch.no_grad():
        t1, din1, dcov1 = terms(); R = (rodrigues(rot) @ R0).numpy(); s = float(torch.exp(ls))
    Tw = np.tile(np.eye(4), (T, 1, 1)); Tw[:, :3, :3] = R
    # the mesh is scaled about its points' mean: fold that into the pose's translation so pose @ (s * p) draws the same thing
    Tw[:, :3, 3] = pos.detach().numpy() + np.einsum("tij,j->ti", R, (1 - s) * pts.mean(0))
    if sup is not None:
        log("  support: %d frames resting on the table at the end" % int(gate.sum()))
    if info is not None:
        info["cost"] = float(sum(float(v) for v in t1.values()))
    log("  size factor %.3f | inside %.1f -> %.1f px, outline to drawn points %.1f -> %.1f px | cost %s" % (
        s, float(din0.mean()), float(din1.mean()), float(dcov0.mean()), float(dcov1.mean()), "  ".join("%s %.2f->%.2f" % (k, float(t0[k]) if k in t0 else float("nan"), float(t1[k])) for k in t1)))
    fi = np.full((2, T), np.nan); fc = np.full((2, T), np.nan); fi[0, use], fi[1, use] = din0.mean(1).numpy(), din1.mean(1).numpy()
    if cov.any():
        fc[0, cov], fc[1, cov] = dcov0.mean(1).numpy(), dcov1.mean(1).numpy()
    return Tw, s, fi, fc


def _drawn(uv, ok, shape):
    """The mesh's drawn outline, filled: its surface points splatted and closed."""
    dr = np.zeros(shape, np.uint8); dr[uv[ok, 1], uv[ok, 0]] = 1
    dr = cv2.morphologyEx(cv2.dilate(dr, np.ones((5, 5), np.uint8)), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return cv2.erode(dr, np.ones((3, 3), np.uint8)) > 0


def carve_to_mask(Tw, s, pts, K, Tcw, Mo, occ, log, share=0.3, grow_px=3, max_frames=120, min_px=150, min_iou=0.5):
    """The mesh matched to its mask by cutting (the user, 8 Dec: "the method was to match the mesh to the mask"). A mesh from
    one picture guesses the sides it did not see: on OakInk2 scene_04 A005 SAM 3D's mug was 182 x 139 x 97 mm for a true
    127 x 111 x 101, and its drawn outline covered 70% more picture than the mask whatever the pose. With the fitted poses
    held, each surface point is drawn on up to --max_frames frames; a point that lands outside the mask (grown by
    --grow_px) on more than --share of the frames where it is in the picture and not under an occluder (occ: hands,
    arms, the other objects) is not the object and is dropped. The points kept are repeated to the same count, so the
    file's layout does not change.
    Only frames where the pose is already right vote: the drawn outline must overlap the mask by --min_iou. And the cut
    is kept only if the overlap on those frames goes up. (Without these two, on OakInk2 scene_03 A007 847b the black box
    lost points inside its own mask, overlap 0.70 to 0.60: on a third of the frames its mask was a strip behind a sleeve
    or the pose was off, and every point voted "outside" there.)
    (One size factor per main axis was tried first and dropped: the mask holds the toothbrush on some frames and the fit
    stretched the mug 139 to 189 mm towards it.) -> the points, same shape as pts"""
    T = len(Tw); ts = [t for t in range(T) if Mo[t].sum() >= min_px and np.isfinite(Tw[t]).all()]
    if len(ts) < 10:
        return pts
    ts = [ts[i] for i in np.linspace(0, len(ts) - 1, min(len(ts), max_frames)).astype(int)]
    H, W = Mo.shape[1:]; ker = np.ones((2 * grow_px + 1, 2 * grow_px + 1), np.uint8); P0 = np.asarray(pts, float); Kf = np.asarray(K, float)

    def draw(t, P):
        Xc = (s * P) @ (Tcw[t, :3, :3] @ Tw[t, :3, :3]).T + Tcw[t, :3, :3] @ Tw[t, :3, 3] + Tcw[t, :3, 3]
        uv = Xc @ Kf.T; z = uv[:, 2]; uv = np.round(uv[:, :2] / np.maximum(z, 1e-6)[:, None]).astype(int)
        return uv, (z > 0.05) & (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)

    def iou(t, P):
        uv, ok = draw(t, P); free = ~occ[t] if occ is not None and t < len(occ) else np.ones((H, W), bool)
        dr = _drawn(uv, ok, (H, W)); return (dr & Mo[t] & free).sum() / max(((dr | Mo[t]) & free).sum(), 1)

    good = [t for t in ts if iou(t, P0) >= min_iou]
    if len(good) < 10:
        log("  carve: the drawn mesh overlaps its mask by %.2f or more on only %d of %d frames; nothing cut (the pose is what is wrong)" % (min_iou, len(good), len(ts))); return pts
    out = np.zeros(len(P0)); cnt = np.zeros(len(P0))
    for t in good:
        uv, ok = draw(t, P0); m = cv2.dilate(Mo[t].astype(np.uint8), ker) > 0
        hid = cv2.dilate(occ[t].astype(np.uint8), ker) > 0 if occ is not None and t < len(occ) else np.zeros((H, W), bool)
        k = np.where(ok)[0]; k = k[~hid[uv[k, 1], uv[k, 0]]]
        cnt[k] += 1; out[k] += ~m[uv[k, 1], uv[k, 0]]
    keep = (out / np.maximum(cnt, 1) <= share) | (cnt < 5)
    if keep.all():
        return pts
    if keep.sum() < 0.2 * len(P0):
        log("  carve: only %d of %d points would be left; nothing cut" % (keep.sum(), len(P0))); return pts
    kept = P0[keep]; a0 = float(np.median([iou(t, P0) for t in good])); a1 = float(np.median([iou(t, kept) for t in good]))
    if a1 < a0 + 0.005:
        log("  carve: cutting %d points would take the overlap %.2f -> %.2f on %d frames; nothing cut" % ((~keep).sum(), a0, a1, len(good))); return pts
    e0 = np.sort(np.ptp(P0, 0))[::-1] * s; e1 = np.sort(np.ptp(kept, 0))[::-1] * s
    log("  carve: %d of %d surface points fall outside the mask on over %d%% of %d frames and are cut; overlap %.2f -> %.2f; box %s mm -> %s mm" % (
        (~keep).sum(), len(P0), round(100 * share), len(good), a0, a1, np.round(e0 * 1000).astype(int).tolist(), np.round(e1 * 1000).astype(int).tolist()))
    return kept[np.linspace(0, len(kept) - 1, len(P0)).astype(int)].astype(np.asarray(pts).dtype)


def object_depth(depth, Mo, HM, T):
    """(T, h, w) float32: the depth map where it reads this object (inside its mask, not under a hand), else 0."""
    dd = depth[:T].astype(np.float32); dh, dw = dd.shape[1:]; st = Mo.shape[1] // dh
    keep = Mo[:len(dd), ::st, ::st][:, :dh, :dw].copy()
    if HM is not None:
        n_h = min(len(dd), HM.shape[1]); keep[:n_h] &= ~(HM[0, :n_h] | HM[1, :n_h])[:, ::st, ::st][:, :dh, :dw]
    out = np.where(keep & (dd > 0.05), dd, 0).astype(np.float32)
    return np.concatenate([out, np.zeros((T - len(out), dh, dw), np.float32)]) if len(out) < T else out


def hand_rotations(J, half=3):
    """(T, 21, 3) joints -> (T, 3, 3) hand frames (x across the knuckles index to little, y wrist to middle knuckle),
    averaged over +-half frames (quaternions, signs aligned); nan where the hand is missing."""
    y = J[:, 9] - J[:, 0]; x = J[:, 5] - J[:, 17]
    with np.errstate(invalid="ignore", divide="ignore"):
        y = y / np.linalg.norm(y, axis=1, keepdims=True); x = x - (x * y).sum(1, keepdims=True) * y; x = x / np.linalg.norm(x, axis=1, keepdims=True)
    H = np.stack([x, y, np.cross(x, y)], 2); ok = np.isfinite(H).all((1, 2)); out = np.full_like(H, np.nan)
    if ok.sum() < 2:
        return out
    q = np.zeros((len(H), 4)); q[ok] = Rotation.from_matrix(H[ok]).as_quat()
    for t in np.where(ok)[0]:
        w = [i for i in range(max(0, t - half), min(len(H), t + half + 1)) if ok[i]]; qq = q[w] * np.sign(q[w] @ q[t])[:, None]
        out[t] = Rotation.from_quat(qq.mean(0) / np.linalg.norm(qq.mean(0))).as_matrix()
    return out


def carried_by_hand(Tw, s, pts, J, rest_m, log, near_m=0.05, min_frames=15, up=None):
    """Which steps a hand carries the object, from a fitted path: the object's centre moves more than rest_m over 10
    frames (the fit's own "held") and a hand's fingertips or wrist are within near_m of its surface, for min_frames in a
    row (shorter spans are a hand moving beside a still object); the carrier is the nearer hand. With up (the table's
    normal) only the part of the hand's turn about the vertical is kept: the outline and the table show tilt, and the
    hand's own tilt estimate is noisy; nothing but the hand shows a round object's spin. Returns follow (T-1, 3, 3):
    the carrier's turn on carried steps, identity elsewhere."""
    T = len(Tw); X = np.einsum("tij,nj->tni", Tw[:, :3, :3], s * pts[::max(1, len(pts) // 400)]) + Tw[:, None, :3, 3]
    cen = X.mean(1); i = np.arange(T); moving = np.linalg.norm(cen[np.clip(i + 5, 0, T - 1)] - cen[np.clip(i - 5, 0, T - 1)], axis=1) > rest_m
    d = np.stack([np.linalg.norm(J[h][:, [0, 4, 8, 12, 16, 20]][:, :, None] - X[:, None], axis=3).min((1, 2)) for h in (0, 1)])
    d = np.where(np.isfinite(d), d, np.inf); who = np.where(d.min(0) < near_m, d.argmin(0), -1); car = np.where(moving, who, -1)
    e = np.flatnonzero(np.diff(np.r_[0, (car >= 0).astype(int), 0]))
    for k in range(0, len(e), 2):
        if e[k + 1] - e[k] < min_frames:
            car[e[k]:e[k + 1]] = -1
    H = np.stack([hand_rotations(J[h]) for h in (0, 1)]); fol = np.tile(np.eye(3), (T - 1, 1, 1)); n = 0
    for t in range(T - 1):
        h = car[t]
        if h >= 0 and car[t + 1] == h and np.isfinite(H[h, t]).all() and np.isfinite(H[h, t + 1]).all():
            fol[t] = H[h, t + 1] @ H[h, t].T; n += 1
            if up is not None:                                 # the twist about the vertical only
                rv = Rotation.from_matrix(fol[t]).as_rotvec(); fol[t] = Rotation.from_rotvec((rv @ up) * up).as_matrix()
    e = np.flatnonzero(np.diff(np.r_[0, (car >= 0).astype(int), 0])); sp = [(e[k], e[k + 1] - 1) for k in range(0, len(e), 2) if e[k + 1] - e[k] >= 5]
    log("  carried by a hand on %d steps: %s" % (n, ", ".join("%d-%d" % x for x in sp)))
    return fol


def turn_with(Tw0, fol, mean):
    """Start poses (mesh about its mean point) turned step by step by the expected turns, each about the mean point."""
    out = Tw0.copy(); acc = np.eye(3)
    for t in range(1, len(Tw0)):
        acc = fol[t - 1] @ acc; m = Tw0[t, :3, :3] @ mean + Tw0[t, :3, 3]
        out[t, :3, :3] = acc @ Tw0[t, :3, :3]; out[t, :3, 3] = m - out[t, :3, :3] @ mean
    return out


def set_rotation(Tw0, R, mean):
    """Every frame at rotation R, turned about the mesh's mean point so that point stays where it was."""
    out = Tw0.copy(); out[:, :3, 3] = Tw0[:, :3, 3] + np.einsum("tij,j->ti", Tw0[:, :3, :3], mean) - R @ mean; out[:, :3, :3] = R
    return out


def _fib(n):
    i = np.arange(n) + 0.5; ph = np.arccos(1 - 2 * i / n); th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)


def rotation_candidates(Tw0, pts, up, log, turns=4):
    """Rotations for the whole clip to start the fit from (--one_turn); the fit's own cost decides between them.
    Always: the start rotation the per-frame estimates agree on most. With a table plane (up given): the mesh resting on
    each face that has area, at 4 turns about the vertical. A face: the surface points within 3 mm of a plane at the
    mesh's extreme along a direction (2,000 directions), at least 3% of the points, spread over an area and not a
    line (the smaller in-plane spread at least half the larger: a cylinder's side is a line contact and is left out),
    faces 30 degrees apart. "Resting on" means that face lowest: R n = up for the face found at the minimum of p.n.
    (6 Dec: an outline-shape score was tried for picking and dropped: it gave the true jar in its true pose 0.51, no
    better than wrong candidates, and moved 0.38 to 0.48 across turns of a round jar.)"""
    T = len(Tw0); q = Rotation.from_matrix(Tw0[:, :3, :3]).as_quat(); i = np.linspace(0, T - 1, min(T, 300)).astype(int); d = 1 - np.abs(q[i] @ q[i].T)
    cands = [("the rotation the estimates agree on most", Rotation.from_quat(q[i[d.sum(1).argmin()]]).as_matrix())]
    if up is None:
        return cands
    N = _fib(2000); h = pts @ N.T; on = h < h.min(0) + 0.003; cnt = on.sum(0); faces = []
    for k in np.argsort(-cnt):
        if cnt[k] < 0.03 * len(pts):
            break
        F = pts[on[:, k]]; F = F - F.mean(0); F = F - np.outer(F @ N[k], N[k]); ev = np.sort(np.linalg.eigvalsh(F.T @ F))[1:]
        if ev[0] < 0.25 * ev[1]:                           # spreads (sqrt) under 1:2: a strip, not a face
            continue
        if all(N[k] @ f < np.cos(np.radians(30)) for f in faces):
            faces.append(N[k])
    for fi, n in enumerate(faces):
        ax = np.cross(n, up); sn = np.linalg.norm(ax); Ra = Rotation.from_rotvec(ax / sn * np.arctan2(sn, n @ up)).as_matrix() if sn > 1e-9 else np.eye(3)
        cands += [("resting on face %d of %d, turned %d deg" % (fi, len(faces), round(360 * y / turns)), Rotation.from_rotvec(up * np.radians(360.0 * y / turns)).as_matrix() @ Ra) for y in range(turns)]
    log("  one rotation: %d faces with area; %d candidates" % (len(faces), len(cands)))
    return cands


def slide_to_table(Tw, s, pts, Twc, cfg, log):
    """A start for the support fit. Per frame, the fitted object scaled about the camera centre (which leaves its outline
    where it is) by the factor k that lifts its lowest point to the table plane, on frames where it is below it; k is
    1 elsewhere, then smoothed over 15 frames. The size factor takes the median k of the sunken frames. Returns the
    start pose in fit_object's convention (mesh about its mean, size applied there) and the size, or (None, s)."""
    up, d = cfg["support"]; T = len(Tw); ok = np.isfinite(Tw).all((1, 2)) & np.isfinite(Twc).all((1, 2))
    X = np.einsum("tij,nj->tni", Tw[:, :3, :3], s * pts[::4]) + Tw[:, None, :3, 3]; low = (X @ up + d).min(1); hc = Twc[:, :3, 3] @ up + d
    sunk = ok & (low < -cfg["support_tol"]) & (hc > 0.05)
    if sunk.sum() < 5:
        log("  support: the fitted object is above the table on all but %d frames; no slide" % sunk.sum()); return None, s
    k = np.ones(T); k[sunk] = hc[sunk] / (hc[sunk] - low[sunk])
    k = np.array([np.median(k[max(0, t - 7):t + 8]) for t in range(T)]); km = float(np.median(k[sunk]))
    C = Twc[:, :3, 3]; m = np.einsum("tij,j->ti", Tw[:, :3, :3], s * pts.mean(0)) + Tw[:, :3, 3]      # where the mesh's mean point is
    Tn = Tw.copy(); Tn[:, :3, 3] = C + k[:, None] * (m - C) - np.einsum("tij,j->ti", Tw[:, :3, :3], pts.mean(0))
    log("  support: %d frames below the table (lowest point median %.0f mm); slid towards the camera by a median factor %.3f, size %.3f -> %.3f" % (
        sunk.sum(), 1000 * np.median(low[sunk]), km, s, s * km))
    return Tn, s * km


def _occluders(a):
    """The hand masks, each joined with its arm's mask when --arm_masks is given (arm_masks.py --hand both): a sleeve or
    a forearm across an object hides it as a hand does, and its edge on the object is a cut, not the object's outline."""
    HM = np.load(a.hand_masks)["masks"]
    if a.arm_masks and os.path.exists(a.arm_masks):
        AM = np.load(a.arm_masks, allow_pickle=True)["masks"]
        if AM.ndim == 4 and AM.shape[2:] == HM.shape[2:]:
            n = min(HM.shape[1], AM.shape[1]); HM = HM.copy(); HM[:, :n] |= AM[:, :n]
    return HM


def run(a):
    if a.carve_rounds and not a.out_points:
        raise SystemExit("--carve_rounds changes the mesh's points: give --out_points")
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = len(Twc); K = c["cam_K"]; W, H = meta["image_size"]
    po = np.load(a.poses); N = po["T_cam_obj"].shape[0]; P = np.full((N, T, 4, 4), np.nan); n = min(T, po["T_cam_obj"].shape[1]); P[:, :n] = po["T_cam_obj"][:, :n]
    pts = np.load(a.points, allow_pickle=True)["obj_points"]; mz = np.load(a.masks, allow_pickle=True); M = mz["masks"]; see = mz["see_through"] if "see_through" in mz.files else np.zeros(0, bool); HM = _occluders(a) if a.hand_masks and os.path.exists(a.hand_masks) else None
    D = {"depth": np.load(a.depth)["depth"]} if a.depth and os.path.exists(a.depth) else None    # read once: an npz array is unpacked again on every access
    hand_J = clipdata.load(a.hands_clip)[1]["hand_joints"] if a.hands_clip else None
    cfg = dict(sigma_px=3.0, huber_px=10.0, sigma_step_m=a.sigma_step_m, sigma_turn_rad=a.sigma_turn, sigma_acc_m=0.002, sigma_logsize=a.sigma_logsize, sigma_rot_rad=1.0, sigma_depth_m=a.sigma_depth_m, iters=a.iters,
               rest_m=a.rest_m, support_tol=a.support_tol, support_touch=a.support_touch, sigma_support_m=a.sigma_support_m, sigma_surface_m=a.sigma_surface_m, support=None)
    if a.support:
        g = np.load(a.support)
        if "flag_bad_fit" in g.files and bool(g["flag_bad_fit"]) and not a.support_flagged:
            print("support: not used. gravity_tracks flags its own plane (the clip's halves disagree on up by %.1f deg); "
                  "on sweep 2 scene_01 O001 8ec658be (24.8 deg) a flagged plane made the lid's centre worse, 64 to 70 mm" % float(g["halves_spread_deg"]))
        else:
            cfg["support"] = (np.asarray(g["up_world_fused"], float), float(g["plane_d_world"]))
    Tw = np.full((N, T, 4, 4), np.nan); scale = np.ones(N); held = np.zeros((N, T), bool); FI = np.full((N, 2, T), np.nan); FC = np.full((N, 2, T), np.nan)
    Tw_start = np.full((N, T, 4, 4), np.nan)
    HM_in = HM
    for o in range(N):
        if a.objects and o not in a.objects:
            continue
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
        Dobj = object_depth(D["depth"], Mo, HM_in, T) if a.depth_points and D is not None and not glass else None
        if a.one_turn:                                         # one rotation for the clip; a short fit from each candidate, the lowest cost wins
            cand = rotation_candidates(Tw0, pts[o], cfg["support"][0] if cfg["support"] is not None else None, print, a.yaw_turns)
            Darb = Dobj
            if Darb is None and D is not None and not glass:   # the arbiter sees the visible surface's depth even when the main fit does not: the centre alone cannot see an opening
                Darb = object_depth(D["depth"], Mo, HM_in, T)
            res = []
            for nm, Rc_ in cand:
                Tc_ = set_rotation(Tw0, Rc_, pts[o].mean(0)); sc_ = 1.0 if a.no_mask_size or glass else mask_size(Tc_, pts[o], K, Tcw, Mo, HM, lambda *_: None)[0]
                inf = {}; fit_object(Tc_, pts[o], K, Tcw, field, outl, use, cov, zmask, dict(cfg, iters=max(60, cfg["iters"] // 3)), lambda *_: None, sc_, Dobj=Darb, info=inf)
                res.append((inf["cost"], nm, Tc_)); print("  candidate %s: the fit's cost %.2f" % (nm, inf["cost"]))
            _, nm, Tw0 = min(res, key=lambda r: r[0]); print("  one rotation: %s" % nm)
        s0 = 1.0 if a.no_mask_size or glass else mask_size(Tw0, pts[o], K, Tcw, Mo, HM, print)[0]
        Tw[o], scale[o], FI[o], FC[o] = fit_object(Tw0, pts[o], K, Tcw, field, outl, use, cov, zmask, dict(cfg, sigma_logsize=0.03) if glass else cfg, print, s0, Dobj=Dobj)
        cfg_o = cfg
        if a.follow_hands and hand_J is not None and not glass:   # a carried object turns with the hand that carries it: found on the fit so far, then fit again
            fol = carried_by_hand(Tw[o], scale[o], pts[o], hand_J[:, :T], a.rest_m, print, up=None if a.follow_full else (cfg["support"][0] if cfg["support"] is not None else None))
            cfg_o = dict(cfg, follow=fol); Tw0 = turn_with(Tw0, fol, pts[o].mean(0))
            Tw[o], scale[o], FI[o], FC[o] = fit_object(Tw0, pts[o], K, Tcw, field, outl, use, cov, zmask, cfg_o, print, scale[o], Dobj=Dobj)
        if cfg["support"] is not None and not glass:          # the outline fit sinks a too-big object: slide it towards the camera until it stops, then fit again from there
            Tsl, s_sl = slide_to_table(Tw[o], scale[o], pts[o], Twc, cfg, print)
            if Tsl is not None:
                Tw0 = Tsl; Tw[o], scale[o], FI[o], FC[o] = fit_object(Tw0, pts[o], K, Tcw, field, outl, use, cov, zmask, cfg_o, print, s_sl, Dobj=Dobj)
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
            Tw[o], scale[o], FI[o], FC[o] = fit_object(Tw0, pts[o], K, Tcw, field, outl, use, cov, zmask, dict(cfg_o, sigma_logsize=0.03), print, scale[o] * f, Dobj=Dobj)
        hinged = False
        if a.carve_rounds and not glass:                       # a hinged object opens: its mask on an open frame is not its shut mesh's outline,
            try:                                               # and a cut can close the gap obj_hinge.py finds the hinge by. Not cut.
                import obj_hinge
                hinged = obj_hinge.find_joint(np.asarray(pts[o], float)) is not None
            except Exception as ex:                            # noqa: BLE001
                print("  carve: hinge test failed (%s); the object is cut as a rigid one" % repr(ex)[:80])
            if hinged:
                print("  carve: a hinge is found in this mesh; not cut")
        for rnd in range(0 if glass or hinged else a.carve_rounds):       # the mesh cut to its mask, then the pose again with what is left
            occ = np.zeros_like(Mo)                             # what can hide this object: hands, arms, the other objects
            if HM_in is not None:
                n_h = min(T, HM_in.shape[1]); occ[:n_h] |= HM_in[:, :n_h].any(0)
            for j_ in range(len(M)):
                if j_ != o:
                    occ |= M[j_][:T] & ~Mo
            new_pts = carve_to_mask(Tw[o], scale[o], pts[o], K, Tcw, Mo, occ, print, a.carve_share)
            if new_pts is pts[o]:
                break
            pts[o] = new_pts
            Tst = Tw[o].copy(); Tst[:, :3, 3] -= np.einsum("tij,j->ti", Tst[:, :3, :3], (1 - scale[o]) * pts[o].mean(0))   # the fitted pose, in the fit's own convention
            Tw[o], scale[o], FI[o], FC[o] = fit_object(Tst, pts[o], K, Tcw, field, outl, use, cov, zmask, dict(cfg_o, sigma_logsize=0.03), print, scale[o], Dobj=Dobj)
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
    # One convention for every reader, the one the object tools were built on (obj_rest_pose.py, obj_see_through.py, obj_hinge.py,
    # render_chain.py, stage7_scene.py): a point is drawn as pose @ (mesh_scale * point). --out_points holds the points after the
    # cut, at the mesh's own size. (9 Dec: a first version baked the size into the points and wrote mesh_scale 1; obj_hinge.py then
    # looked for the clamp's hinge in a mesh 0.87 of its size and no longer found the gap between the jaws.)
    np.savez_compressed(a.out, T_cam_obj=Pc, T_world_obj=Tw, held=held, obj_ids=po["obj_ids"], registered=np.isfinite(P).all((2, 3)),
                        mesh_scale=scale, fit_size=scale,
                        vis_px=po["vis_px"] if "vis_px" in po.files else np.zeros((N, T)), fit_inside_px=FI, fit_cover_px=FC)
    print("wrote %s; size factors %s" % (a.out, np.round(scale, 3).tolist()))
    if a.out_points:
        pz = np.load(a.points, allow_pickle=True)
        np.savez_compressed(a.out_points, **{k: (np.asarray(pts, float) if k == "obj_points" else pz[k]) for k in pz.files})
        print("wrote %s: obj_points after the cut, at the mesh's own size (draw with %s's mesh_scale)" % (a.out_points, a.out))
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
    ap.add_argument("--hands_clip", default="", help="clip whose hand joints give a see-through object its distance (the mask-sized hands), and the hands --follow_hands follows")
    ap.add_argument("--follow_full", action="store_true", help="with --follow_hands: the carried object follows the hand's whole turn, not only its twist about the vertical (7 Dec: an object turned over in the hand, the eraser)")
    ap.add_argument("--follow_hands", action="store_true", help="with --hands_clip: where a hand carries the object (the fit moves it, the hand is within 5 cm), it turns with that hand")
    ap.add_argument("--sigma_step_m", type=float, default=0.0003, help="how freely the object moves between frames; smaller holds it stiller")
    ap.add_argument("--sigma_depth_m", type=float, default=0.05, help="how closely the centre follows the depth map's reading inside the mask")
    ap.add_argument("--sigma_turn", type=float, default=0.01, help="the same for turning (change of the rotation matrix per frame)")
    ap.add_argument("--rest_m", type=float, default=0.004, help="a fitted centre that moves less than this over 10 frames is at rest and gets one pose")
    ap.add_argument("--sigma_logsize", type=float, default=0.3, help="how far the size factor may leave the mask's size (log units)")
    ap.add_argument("--size_rounds", type=int, default=2, help="after the fit, how many times to re-measure the drawn mesh against its mask on whole-object frames, resize and fit again with the size held there")
    ap.add_argument("--depth_points", action="store_true", help="with --depth: the visible drawn points at the depth map's reading, in place of the centre-only depth term")
    ap.add_argument("--sigma_surface_m", type=float, default=0.025, help="depth map error on objects (sweep 2 scene_01 O001 6713 container: 10th to 90th pct -34 to +18 mm against the true surface)")
    ap.add_argument("--out_points", default="", help="also write the surface points as the cut left them (the mesh's own size; mesh_scale still applies)")
    ap.add_argument("--carve_rounds", type=int, default=0, help="after the fit, this many rounds of: cut the surface points that fall outside the mask (carve_to_mask), "
                    "then the pose fit again. Needs --out_points, since the points change")
    ap.add_argument("--arm_masks", default="", help="arm_masks.py --hand both: the arms hide objects as the hands do. Off in the runner: on OakInk2 scene_03 A007 "
                    "847b it left the rack 15 whole-object frames to size from instead of 37, the size went to 1.59 and the mesh's overlap with its mask "
                    "0.70 to 0.49 [bench]")
    ap.add_argument("--carve_share", type=float, default=0.3, help="a point outside the mask on more than this share of frames is cut")
    ap.add_argument("--yaw_turns", type=int, default=4, help="with --one_turn and --support: how many turns about the vertical are tried for each resting face (4: quarter turns, "
                    "enough for a box; a mug's handle needs finer)")
    ap.add_argument("--one_turn", action="store_true", help="one start rotation for the whole clip, chosen by short fits from each candidate: the object turns only where its outline shows it")
    ap.add_argument("--support", default="", help="gravity_tracks.npz: its table plane; no surface point below it, and a still object touching it stands on a face")
    ap.add_argument("--support_flagged", action="store_true", help="use the plane even when gravity_tracks flags it (flag_bad_fit)")
    ap.add_argument("--support_tol", type=float, default=0.01, help="how far below the plane a point may go before it counts (m): the plane's own error")
    ap.add_argument("--support_touch", type=float, default=0.015, help="a still object whose lowest point is this close to the plane is resting on it (m)")
    ap.add_argument("--sigma_support_m", type=float, default=0.005)
    ap.add_argument("--objects", nargs="*", type=int, default=None, help="fit only these objects (the others are left out of the file)")
    ap.add_argument("--no_mask_size", action="store_true", help="the fit as it was before 5 Dec: the size factor starts at 1 and is held near 1")
    run(ap.parse_args())
