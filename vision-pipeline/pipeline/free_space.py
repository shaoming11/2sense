"""A hand nobody saw must be where the image could hide it. PROPOSED. Runs after the motion prior (5.6).

    python pipeline/free_space.py <run folder> [--clip clip_final] [--out clip_fs]

The motion prior fills unseen hands from motion alone; it sees no pixels. A filled hand drawn over open table
that the camera sees clearly is contradicted by the image: had it been there, it would have been seen. Two rules:

  camera hand  on a handheld clip (no cam_to_head in inputs.json) a hand seen on fewer than --cam_hand_max of the
               frames, while the other hand is seen at least twice as often, is the hand holding the phone. Every
               frame of it is put at the camera, out of the picture (wrist --cam_hand_offset in the camera frame,
               the hand's median filled shape), stage5 label 4. Its few "observed" frames are counted and replaced:
               with one hand in the scene they are the working hand under the other label.
  free space   for each other filled hand-frame (stage5 label 2, the prior's), joints inside the picture are
               tested against the depth map (depth_metric3d_rs.npz): a joint nearer than the surface seen at its
               pixel (by more than --margin_m, default 0), where the SAM 2 hand mask is empty, would have been visible; so would one under a surface less than
               --min_cover_m above the table (no room for a hand: a laptop's base, the table itself). The depth map's
               table height is first matched to the plane (median of near-plane surface heights).
               And, where occluder masks exist (container_mask.npz: the towel or bag; obj_masks_meshed.npz), a joint
               outside every occluder's mask (dilated 7 px) would have been visible: the depth map alone reads bare
               table and a laptop 4 to 8 cm above the plane in places, so height alone cannot tell a cover from noise.
               (A 3 cm allowance, tried first, let a hand lying on bare table pass as hidden: on bare table a hand is
               nearer than the table by about its own thickness.) If more
               than --max_visible of the hand's in-picture joints would be, the hand is slid away from the camera
               along the ray through its centre to the nearest depth where at most that share would, keeping its
               lowest joint at least --min_joint_height_m above the table plane (gravity_tracks.npz): on bare table no
               depth works, under a cloth only where it is raised. Under a towel that is just
               under the cloth's surface; in a bag, behind its near wall. If no depth up to --max_push_m works, the
               image cannot hide the hand there, so it was out of the picture: it is moved, at its depth, across the
               nearest image edge (--edge_px past it). Before a hand first enters, that is where it waits.
               The moves are smoothed over --smooth frames within each filled stretch; a frame the smoothed move
               would leave visible keeps its own move.
Writes --out: the clip with moved hands, stage5_labels.npz with label 4 on camera-hand frames, free_space.json.
"""
import argparse, json, os, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def runs(mask):
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(e[::2], e[1::2]))


def write_out(R, a, meta, c, J, src, lab, L, akey, rep):
    out = dict(c); out["hand_joints"] = J; out["hand_source"] = src.astype(c["hand_source"].dtype)
    if "hand_observed" in out:
        out["hand_observed"] = out["hand_source"] >= clipdata.OBSERVED_FROM
    for k in clipdata.HAND_FLOAT_FIELDS:
        if k != "hand_joints" and k in out:
            out.pop(k)
    meta = dict(meta); meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in out}
    meta["fields"]["hand_joints"] = dict(meta["fields"].get("hand_joints", {}), free_space="free_space.py: unseen hands kept where the image can hide them; camera hand at the camera (label 4)")
    clipdata.save(os.path.join(R, a.out), meta, out)
    np.savez_compressed(os.path.join(R, a.out, "stage5_labels.npz"), label=lab, object=L["object"], arm_key=akey)
    json.dump(rep, open(os.path.join(R, a.out, "free_space.json"), "w"), indent=1)
    print(json.dumps(rep))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_final"); ap.add_argument("--out", default="clip_fs")
    ap.add_argument("--cam_hand_max", type=float, default=0.15); ap.add_argument("--cam_hand_offset", type=float, nargs=3, default=[0.04, 0.08, -0.05])
    ap.add_argument("--margin_m", type=float, default=0.0); ap.add_argument("--max_visible", type=float, default=0.15)
    ap.add_argument("--min_joint_height_m", type=float, default=0.008, help="a joint's centre is at least this far above the table (half a finger)"); ap.add_argument("--max_push_m", type=float, default=0.6); ap.add_argument("--smooth", type=int, default=9)
    ap.add_argument("--min_cover_m", type=float, default=0.035, help="a joint is hidden only under a seen surface at least this high above the table: room for a flat hand, about 3 cm thick. 2 cm let a hand hide under a laptop the depth map drew 4 cm tall")
    ap.add_argument("--ckpt", default="", help="the motion prior's checkpoint: run it again through the corrected frames (every --key_every-th) as keyframes, then check once more")
    ap.add_argument("--poses", default="obj_pose_s6.npz"); ap.add_argument("--key_every", type=int, default=6)
    ap.add_argument("--edge_px", type=float, default=20, help="out of view: this far past the image edge")
    ap.add_argument("--reliable", action="store_true", help="the working hand's sightings must hold up (see 'reliable' above); the rest are filled")
    ap.add_argument("--arm", default="", help="arm_wrist.py's output: the forearm places the hidden hand (keyframes for the motion model)")
    ap.add_argument("--arm_masks", default="", help="with --reliable: arm_masks.py's track of the hand and forearm; a sighting off it is another hand (one on a screen), and a steady detection on it is kept even where the forearm's end disagrees")
    ap.add_argument("--reach_m", type=float, nargs=2, default=[0.03, 0.04], help="an unseen wrist stays within a + b*k of the nearest sighting or forearm keyframe k frames away (b: about 1.2 m/s at 30 fps)")
    ap.add_argument("--slide", type=int, default=1, help="0: only the camera hand rule; unseen hands are not tested against the depth map or moved (the runner's choice "
                                                          "on the Dyn-HaMR chain, 9 Dec: on the towel clip the slide took the working hand's acceleration from 8 to 60 mm/frame^2 at the 90th pct)")
    ap.add_argument("--blend", type=int, default=0, help="frames over which a filled stretch is eased onto the sightings at its ends (0: off)")
    a = ap.parse_args(); R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = len(Twc); K = c["cam_K"]
    W, H = meta["image_size"]; J = c["hand_joints"].copy()
    L = np.load(os.path.join(R, a.clip, "stage5_labels.npz")); lab = L["label"].copy()
    seen = (c["hand_source"] >= clipdata.OBSERVED_FROM) & np.isfinite(J).all((2, 3))
    inp = json.load(open(os.path.join(R, "inputs.json"))) if os.path.exists(os.path.join(R, "inputs.json")) else {}
    g = np.load(os.path.join(R, "gravity_tracks.npz")); up = np.asarray(g["up_world_fused"], float); up /= np.linalg.norm(up); dpl = float(g["plane_d_world"])
    rep = dict(seen_share=[round(float(seen[h].mean()), 3) for h in (0, 1)])

    cam = -1                                                              # the hand holding the phone
    if not inp.get("cam_to_head"):
        s = seen.mean(1)
        for h in (0, 1):
            if s[h] < a.cam_hand_max and s[1 - h] >= 2 * s[h]:
                cam = h
    src = c["hand_source"].copy()
    if cam >= 0:
        w = 1 - cam                                                       # its observed frames where the working hand has none are the working hand's
        moved = np.where(seen[cam] & ~seen[w])[0]
        J[w, moved] = J[cam, moved]; lab[w, moved] = 0; src[w, moved] = src[cam, moved]; seen[w, moved] = True
        rep["observed_frames_moved_to_working_hand"] = int(len(moved))
        jc = np.einsum("tij,tnj->tni", Tcw[:, :3, :3], np.nan_to_num(J[cam])) + Tcw[:, None, :3, 3]
        ok = np.isfinite(J[cam]).all((1, 2))
        shape = np.median((jc - jc[:, :1])[ok], 0) if ok.any() else np.zeros((21, 3))
        hc = shape + np.asarray(a.cam_hand_offset)
        J[cam] = np.einsum("tij,nj->tni", Twc[:, :3, :3], hc) + Twc[:, None, :3, 3]
        rep.update(camera_hand=["left", "right"][cam], camera_hand_observed_frames_replaced=int(seen[cam].sum()))
        lab[cam] = 4
    if not a.slide:                                                       # the camera hand only
        rep["free_space"] = "off (--slide 0): unseen hands not tested against the depth map, none moved"
        write_out(R, a, meta, c, J, src, lab, L, np.zeros((2, T), bool), rep)
        return

    d = np.load(os.path.join(R, "depth_metric3d_rs.npz")); D, Kh, fr = d["depth"], d["K_half"], d["frames"]
    di = {int("".join(ch for ch in str(t) if ch.isdigit())): i for i, t in enumerate(fr)}    # frames are file names, 0000.jpg
    off, hs = 0.0, []                                                       # the depth map's table vs the plane: median height of near-plane surface points
    for i in range(0, len(fr), max(1, len(fr) // 40)):
        t = int("".join(ch for ch in str(fr[i]) if ch.isdigit()))
        if t >= T:
            continue
        vv, uu = np.mgrid[0:D.shape[1]:8, 0:D.shape[2]:8]; dz = D[i][vv, uu].astype(float).ravel(); ok = np.isfinite(dz) & (dz > 0.05)
        S = np.stack([(uu.ravel() - Kh[0, 2]) / Kh[0, 0] * dz, (vv.ravel() - Kh[1, 2]) / Kh[1, 1] * dz, dz], 1)[ok]
        hh = (S @ Twc[t, :3, :3].T + Twc[t, :3, 3]) @ up + dpl; hs.append(hh[np.abs(hh) < 0.05])
    if hs and len(np.concatenate(hs)):
        off = float(np.median(np.concatenate(hs)))
    rep["depth_table_offset_m"] = round(off, 4)
    hm = np.load(os.path.join(R, "hand_masks_sam2.npz"))["masks"] if os.path.exists(os.path.join(R, "hand_masks_sam2.npz")) else None
    hmask = hm.any(0) if hm is not None else None                         # any hand's mask: those pixels show a hand
    occ = None                                                            # occluders: the container or cloth track (container_mask.py) and the objects' masks
    cf = "container_masks.npz" if os.path.exists(os.path.join(R, "container_masks.npz")) else "container_mask.npz"   # classify_objects.py's deformable tracks, else container_mask.py's
    for f, key in ((cf, "masks"), ("obj_masks_meshed.npz", "masks")):
        if os.path.exists(os.path.join(R, f)):
            m = np.load(os.path.join(R, f))[key]; m = m.any(0) if m.ndim == 4 else m
            occ = m.astype(bool) if occ is None else occ | m[:len(occ)].astype(bool)
    if occ is not None:
        k = np.ones((15, 15), np.uint8); occ = np.stack([cv2.dilate(x.astype(np.uint8), k) > 0 for x in occ])
    rep["occluder_masks"] = occ is not None
    steps = np.linspace(0, a.max_push_m, 61)

    def visible_share(jc, t):
        """Share of the in-picture joints that would be seen (nearer than the surface, no hand mask there), and the count."""
        i = di.get(t)
        if i is None:
            return None, 0
        z = jc[:, 2]; uv = jc @ Kh.T; uv = uv[:, :2] / np.maximum(uv[:, 2:], 1e-6)
        u, v = np.round(uv[:, 0]).astype(int), np.round(uv[:, 1]).astype(int)
        inn = (z > 0.05) & (u >= 0) & (u < D.shape[2]) & (v >= 0) & (v < D.shape[1])
        if inn.sum() < 3:
            return 0.0, int(inn.sum())
        dz = D[i][v[inn], u[inn]].astype(float); z = z[inn]
        S = np.stack([(u[inn] - Kh[0, 2]) / Kh[0, 0] * dz, (v[inn] - Kh[1, 2]) / Kh[1, 1] * dz, dz], 1)      # the seen surface at those pixels
        cover = (S @ Twc[t, :3, :3].T + Twc[t, :3, 3]) @ up + dpl - off                                 # its height above the table
        vis = (z < dz - a.margin_m) | (cover < a.min_cover_m)
        if occ is not None:                                               # and only behind a thing that can hide a hand: the towel, the bag, an object
            ou = np.clip((uv[inn, 0] * occ.shape[2] / D.shape[2]).astype(int), 0, occ.shape[2] - 1); ov = np.clip((uv[inn, 1] * occ.shape[1] / D.shape[1]).astype(int), 0, occ.shape[1] - 1)
            vis |= ~occ[min(t, len(occ) - 1), ov, ou]
        if hmask is not None:
            uu = np.clip((uv[inn, 0] * hmask.shape[2] / D.shape[2]).astype(int), 0, hmask.shape[2] - 1); vv = np.clip((uv[inn, 1] * hmask.shape[1] / D.shape[1]).astype(int), 0, hmask.shape[1] - 1)
            vis &= ~hmask[t, vv, uu]
        return float(vis.mean()), int(inn.sum())

    def try_hide(jc, t):
        """A move that hides the hand: along its ray behind the seen surface, else to the nearest part of an occluder in
        the picture (behind its surface), keeping every joint above the table. None if neither works."""
        def ok(jj):
            low = ((jj - Tcw[t, :3, 3]) @ Tcw[t, :3, :3] @ up).min() + dpl
            if low < a.min_joint_height_m:
                return False
            vs, nn = visible_share(jj, int(t))
            return vs is not None and vs <= a.max_visible
        ray = jc.mean(0) / np.linalg.norm(jc.mean(0))
        for s_ in steps[1:]:
            jj = jc + s_ * ray
            if ((jj - Tcw[t, :3, 3]) @ Tcw[t, :3, :3] @ up).min() + dpl < a.min_joint_height_m:
                break
            if ok(jj):
                return s_ * ray, "hidden"
        i = di.get(int(t))
        if occ is None or i is None or not occ[min(t, len(occ) - 1)].any():
            return None, None
        om = cv2.erode(occ[min(t, len(occ) - 1)].astype(np.uint8), np.ones((31, 31), np.uint8))       # well inside the occluder
        vv, uu = np.nonzero(om[::8, ::8]); vv, uu = vv * 8, uu * 8
        if not len(uu):
            return None, None
        c = jc.mean(0); cu = K @ c; cu = cu[:2] / cu[2]
        order = np.argsort((uu - cu[0]) ** 2 + (vv - cu[1]) ** 2)
        for k in order[:: max(1, len(order) // 40)][:40]:                 # the nearest candidates first
            hu, hv = int(uu[k] * D.shape[2] / W), int(vv[k] * D.shape[1] / H)
            z0 = float(D[i][min(hv, D.shape[1] - 1), min(hu, D.shape[2] - 1)])
            if not np.isfinite(z0) or z0 < 0.05:
                continue
            for back in (0.015, 0.03, 0.05):
                z = z0 + back; tgt = np.array([(uu[k] - K[0, 2]) / K[0, 0] * z, (vv[k] - K[1, 2]) / K[1, 1] * z, z])
                if ok(jc + (tgt - c)):
                    return tgt - c, "moved_under"
        return None, None

    wk = 1 - cam if cam >= 0 else int(np.argmax(seen.sum(1)))            # the working hand
    rlab_in = lab.copy()
    anchor = np.zeros((2, T), bool); anchor[:, :] = lab == 0              # where an unseen hand is measured from (--reach_m)
    akey = np.zeros((2, T), bool)
    if a.reliable:                                                        # a sighting holds up when: a run of 3 or more; and the hand mask
        hmw = hm.any(0) if hm is not None else None                       # near its wrist unless detected in a box 5 frames running; and,
        AW = np.load(os.path.join(R, a.arm)) if a.arm else None           # where the forearm ends in an occluder, the wrist near that end
        det = (lab[wk] == 0) & np.isfinite(J[wk]).all((1, 2)); rl = np.zeros(T, int)
        for s0, e0 in runs(det):
            rl[s0:e0] = e0 - s0
        why = dict(short_run=0, no_mask=0, arm_disagrees=0, off_arm=0)
        AMk = np.load(os.path.join(R, a.arm_masks))["masks"] if a.arm_masks else None
        if AMk is not None and AMk.ndim == 4:                             # arm_masks.py --both: (2, T, H, W), one track per hand
            AMk = AMk[wk]
        for t in np.where(det)[0]:
            jc = J[wk, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; uv = K @ jc[0]; uv = uv[:2] / uv[2]
            near = False
            if hmw is not None and hmw[t].any():
                vv, uu = np.nonzero(hmw[t][::4, ::4]); near = np.hypot(uu * 4 - uv[0], vv * 4 - uv[1]).min() <= 60
            on_arm = None                                                 # the SAM 2 track of this hand and its forearm (arm_masks.py)
            if AMk is not None and t < len(AMk):
                am_ = AMk[t][::4, ::4] > 0
                if am_.any():
                    vv, uu = np.nonzero(am_); on_arm = np.hypot(uu * 4 - uv[0], vv * 4 - uv[1]).min() <= 60
                else:
                    on_arm = False
            steady = src[wk, t] >= clipdata.SOURCE_IMAGE_DET and rl[t] >= 5
            bad = None
            if rl[t] < 3:
                bad = "short_run"
            elif on_arm is False:                                         # not on the wearer's hand and forearm: another hand (one on a screen)
                bad = "off_arm"
            elif not near and not steady:
                bad = "no_mask"
            elif AW is not None and not near and AW["valid"][t] and AW["ends_at"][t] == 1 and np.linalg.norm(uv - AW["end_uv"][t]) > 80 \
                    and not (steady and on_arm):                          # the forearm's end is cut by the hand mask: where that mask is
                bad = "arm_disagrees"                                     # wrong (on the bag), a steady detection on the arm track wins
            if bad:
                why[bad] += 1; lab[wk, t] = 2; src[wk, t] = clipdata.SOURCE_INFILLED; seen[wk, t] = False
        rep["unreliable_sightings_filled"] = why
        anchor = lab == 0
    rlab = lab.copy()                                                     # labels before keys: 0 = a sighting that holds up

    def hidden_ok(jw, t):
        jc = jw @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
        if ((jc - Tcw[t, :3, 3]) @ Tcw[t, :3, :3] @ up).min() + dpl < a.min_joint_height_m:
            return False
        vs, n = visible_share(jc, int(t))
        return vs is not None and (n < 3 or vs <= a.max_visible)

    if a.arm:                                                             # the forearm's line, extended: the least that hides the hand
        AW = np.load(os.path.join(R, a.arm)); ok_t = np.where(AW["valid"] & (AW["ends_at"] >= 1))[0]
        sig = np.where(anchor[wk])[0]; nk = 0
        for t in ok_t:
            if t >= T or lab[wk, t] != 2 or not len(sig) or np.abs(sig - t).min() < 3:   # beside a sighting, the sighting says more
                continue
            ref = sig[np.argmin(np.abs(sig - t))]; Jr = J[wk, ref]
            v0 = Jr[9] - Jr[0]; v0 /= np.linalg.norm(v0); v1 = AW["dir_w"][t]
            ax_ = np.cross(v0, v1); sn = np.linalg.norm(ax_); cs_ = float(v0 @ v1)
            Kx = np.array([[0, -ax_[2], ax_[1]], [ax_[2], 0, -ax_[0]], [-ax_[1], ax_[0], 0]])
            Rr = np.eye(3) + Kx + Kx @ Kx * ((1 - cs_) / (sn ** 2)) if sn > 1e-6 else np.eye(3)
            shape = (Jr - Jr[0]) @ Rr.T
            for s_ in np.arange(0, 0.151, 0.01):
                jw = shape + AW["end_w"][t] + s_ * v1
                if np.linalg.norm(jw[0] - Jr[0]) > a.reach_m[0] + a.reach_m[1] * abs(int(t) - int(ref)):   # farther than a hand moves
                    break
                if hidden_ok(jw, t):
                    J[wk, t] = jw; akey[wk, t] = True; nk += 1; break
        rep["arm_keyframes"] = nk; anchor |= akey

    def reach(J):                                                         # an unseen wrist no farther from the nearest anchor than a + b*k
        n = 0
        for h in (0, 1):
            if h == cam:
                continue
            idx = np.where(anchor[h])[0]
            if not len(idx):
                continue
            for t in np.where((lab[h] == 2) & ~akey[h])[0]:
                k_ = idx[np.argmin(np.abs(idx - t))]; r = a.reach_m[0] + a.reach_m[1] * abs(int(t) - int(k_))
                d = J[h, t, 0] - J[h, k_, 0]; dn = np.linalg.norm(d)
                if np.isfinite(dn) and dn > r:
                    J[h, t] = J[h, t] - d * (1 - r / dn); n += 1
        return J, n

    def speed(J, rounds=10):                                              # no faster than --reach_m b per frame between frames that are not anchors
        n = 0
        for h in (0, 1):
            if h == cam:
                continue
            for _ in range(rounds):
                ch = 0
                for order in (range(1, T), range(T - 2, -1, -1)):
                    for t in order:
                        p_ = t - 1 if order.step == 1 else t + 1
                        if anchor[h, t] or not np.isfinite(J[h, t]).all() or not np.isfinite(J[h, p_]).all():
                            continue
                        d = J[h, t, 0] - J[h, p_, 0]; dn = np.linalg.norm(d)
                        if dn > a.reach_m[1] * 1.001:
                            J[h, t] = J[h, t] - d * (1 - a.reach_m[1] / dn); ch += 1
                n += ch
                if not ch:
                    break
        return J, n

    if a.reliable or a.arm:                                               # the motion model through the sightings that hold up and the forearm keys
        import prior_fill
        lk = lab.copy(); lk[akey] = 0; tmp = os.path.join(R, a.out + "_pre"); o2 = dict(c); o2["hand_joints"] = J
        for k in clipdata.HAND_FLOAT_FIELDS:
            if k != "hand_joints" and k in o2:
                o2.pop(k)
        m2 = dict(meta); m2["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in o2}
        clipdata.save(tmp, m2, o2); np.savez_compressed(os.path.join(tmp, "stage5_labels.npz"), label=lk, object=L["object"])
        prior_fill.run(argparse.Namespace(clip=tmp, gravity=os.path.join(R, "gravity_tracks.npz"), poses=a.poses and os.path.join(R, a.poses), ckpt=a.ckpt, out=tmp + "_prior", gt=""))
        _, cp = clipdata.load(tmp + "_prior"); J = np.where(((lab == 2) & ~akey)[..., None, None], cp["hand_joints"], J)
        J, n = reach(J); rep["reach_capped_before"] = n

    def correct(J):
        push = np.zeros((2, T, 3)); stats = dict(tested=0, hidden=0, moved_under=0, out_of_view=0, no_depth=0)
        for h in (0, 1):
            if h == cam:
                continue
            for t in np.where((lab[h] == 2) & ~akey[h])[0]:
                if not np.isfinite(J[h, t]).all():
                    continue
                jc = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
                sh, n = visible_share(jc, int(t))
                if sh is None:
                    stats["no_depth"] += 1; continue
                if n < 3 or sh <= a.max_visible:
                    continue
                stats["tested"] += 1
                best, how = try_hide(jc, int(t))
                if best is None:                                              # no occluder in the picture can hide it: out of the picture, across the nearest edge
                    uv = jc @ K.T; uv = uv[:, :2] / np.maximum(uv[:, 2:], 1e-6); z = np.maximum(jc[:, 2], 0.05)
                    need = [((uv[:, 0].max() + a.edge_px) * z).max() / K[0, 0] * np.array([-1, 0, 0]), (((W + a.edge_px) - uv[:, 0].min()) * z).max() / K[0, 0] * np.array([1, 0, 0]),
                            ((uv[:, 1].max() + a.edge_px) * z).max() / K[1, 1] * np.array([0, -1, 0]), (((H + a.edge_px) - uv[:, 1].min()) * z).max() / K[1, 1] * np.array([0, 1, 0])]
                    best = min(need, key=np.linalg.norm); how = "out_of_view"
                stats[how] = stats.get(how, 0) + 1
                push[h, t] = best
        for h in (0, 1):                                                      # smooth within each filled stretch; a frame whose smoothed move no longer hides it keeps its own
            for s0, e0 in runs(lab[h] == 2):
                p = push[h, s0:e0]
                if not np.abs(p).any():
                    continue
                k = min(a.smooth, len(p)) | 1
                pp = np.stack([np.convolve(np.pad(p[:, i], k // 2, mode="edge"), np.ones(k) / k, mode="valid") for i in range(3)], 1)
                for i, t in enumerate(range(s0, e0)):
                    if not np.abs(p[i]).any() and not np.abs(pp[i]).any():
                        continue
                    jc = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]
                    vs, n = visible_share(jc + pp[i], int(t))                  # every smoothed frame is checked: smoothing must not reveal a hand
                    if vs is not None and n >= 3 and vs > a.max_visible:
                        pp[i] = p[i]
                push[h, s0:e0] = pp
            for t in np.where(np.abs(push[h]).sum(1) > 0)[0]:
                jc = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3] + push[h, t]; J[h, t] = jc @ Twc[t, :3, :3].T + Twc[t, :3, 3]
        m = np.linalg.norm(push, axis=2); stats["median_move_m"] = round(float(np.median(m[m > 0])), 3) if (m > 0).any() else 0.0
        if a.reliable or a.arm:
            J, stats["reach_capped"] = reach(J); J, stats["speed_capped"] = speed(J)
        return J, push, stats

    J, push, stats = correct(J); rep["free_space"] = stats
    if a.ckpt:                                                            # the motion model again, through the corrected frames as keyframes,
        import prior_fill                                                 # so the hidden hand moves as a hand moves, then the check once more
        moved = (np.abs(push).sum(2) > 0) & (lab == 2); key = np.zeros_like(moved)
        for h in (0, 1):
            for s0, e0 in runs(moved[h]):
                key[h, s0:e0:a.key_every] = True; key[h, e0 - 1] = True
        lk = lab.copy(); lk[key] = 0; lk[akey] = 0
        tmp = os.path.join(R, a.out + "_keys"); o2 = dict(c); o2["hand_joints"] = J
        for k in clipdata.HAND_FLOAT_FIELDS:
            if k != "hand_joints" and k in o2:
                o2.pop(k)
        m2 = dict(meta); m2["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in o2}
        clipdata.save(tmp, m2, o2); np.savez_compressed(os.path.join(tmp, "stage5_labels.npz"), label=lk, object=L["object"])
        prior_fill.run(argparse.Namespace(clip=tmp, gravity=os.path.join(R, "gravity_tracks.npz"), poses=a.poses and os.path.join(R, a.poses), ckpt=a.ckpt, out=tmp + "_prior", gt=""))
        _, cp = clipdata.load(tmp + "_prior"); J = np.where(((lab == 2) & ~key & ~akey)[..., None, None], cp["hand_joints"], J)
        J, push2, stats2 = correct(J); rep["free_space_after_prior"] = stats2; rep["keyframes"] = int(key.sum())
    if a.blend:                                                           # ease each filled stretch onto the sightings at its ends: no jump
        nb = 0
        for h in (0, 1):
            if h == cam:
                continue
            for s0, e0 in runs(lab[h] == 2):
                n_ = e0 - s0; wlen = max(1, min(a.blend, n_))
                for side, tb, tn, sgn in (("l", s0 - 1, s0, 1), ("r", e0, e0 - 1, -1)):
                    if tb < 0 or tb >= T or not anchor[h, tb] or akey[h, tb] or not np.isfinite(J[h, tb]).all():
                        continue
                    tp = tb - sgn                                         # the seen hand's own motion, carried one frame on
                    vel = J[h, tb] - J[h, tp] if 0 <= tp < T and anchor[h, tp] and np.isfinite(J[h, tp]).all() else 0
                    vel = vel * min(1.0, 0.03 / max(1e-6, np.linalg.norm(np.mean(vel, 0)))) if np.ndim(vel) else 0
                    d0 = J[h, tb] + vel - J[h, tn]
                    for i in range(wlen):
                        t = tn + sgn * i
                        if akey[h, t]:
                            break
                        w = 0.5 * (1 + np.cos(np.pi * i / wlen)); J[h, t] = J[h, t] + w * d0
                    nb += 1
        rep["blended_ends"] = nb
        if a.reliable or a.arm:
            J, rep["speed_capped_after_blend"] = speed(J)
    if a.reliable or a.arm:                                               # filled frames the image would show a hand on: the price of no jumps
        vk = [(h, t) for h in (0, 1) if h != cam for t in np.where((lab[h] == 2) & np.isfinite(J[h]).all((1, 2)))[0]]
        bad = [(h, t) for h, t in vk if not hidden_ok(J[h, t], t)]
        rep["filled_frames_visible_after"] = len(bad); rep["filled_frames"] = len(vk)
        if bad:
            dd = np.array([np.abs(np.where(anchor[h])[0] - t).min() if anchor[h].any() else 999 for h, t in bad])
            rep["visible_after_by_frames_to_anchor"] = {"1-3": int((dd <= 3).sum()), "4-8": int(((dd > 3) & (dd <= 8)).sum()), "9-20": int(((dd > 8) & (dd <= 20)).sum()), ">20": int((dd > 20).sum())}
            rep["visible_after_was_sighting"] = int(sum(1 for h, t in bad if c["hand_source"][h, t] >= clipdata.OBSERVED_FROM and rlab_in[h, t] == 0))
    jump = []                                                             # the wrist's step where a sighting meets a filled frame
    for h in (0, 1):
        if h == cam:
            continue
        sg = anchor[h] & ~akey[h]
        for t in np.where(sg[1:] != sg[:-1])[0]:
            jump.append(1000 * float(np.linalg.norm(J[h, t + 1, 0] - J[h, t, 0])))
    if jump:
        rep["edge_jump_mm"] = dict(n=len(jump), median=round(float(np.median(jump)), 1), p90=round(float(np.percentile(jump, 90)), 1), max=round(float(np.max(jump)), 1))
    write_out(R, a, meta, c, J, src, lab, L, akey, rep)


if __name__ == "__main__":
    main()
