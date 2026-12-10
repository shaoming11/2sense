"""FoundationPose on one sequence: a 6D pose per frame for each object with a known mesh.

Run in the FoundationPose container:

    python /xray/foundationpose/run_pose.py --seq /work/oakink2/<name> [more sequence folders] \
        --mesh_root /data/oakink2/_x_object_raw/object_raw/align_ds --depth true --out obj_pose_fp_true.npz

Several --seq folders run in one process (the networks load once); one that already has --out is skipped.
Reads from each: video.mp4, gt.npz (cam_K, cam_T_cam_world, hand_joints_world), obj_gt.npz
(obj_ids, obj_T_world), and for --depth metric3d also depth_metric3d.npz.
Without video.mp4 it reads frames_dir.txt: the path of a folder holding color_%06d.jpg and, for
--depth sensor, aligned_depth_to_color_%06d.png (16-bit, millimetres), which is DexYCB's layout.
Meshes are <mesh_root>/<object id>/*.ply or *.obj, in metres, in the frame obj_T_world uses.

What it uses the ground truth for (so every number from it is an upper bound on a real run):
  * The mask on the frame where an object is registered is the true one: the object drawn at its
    true pose, minus whatever true object or hand is in front of it.
  * WHEN to register: the first frame where the true mask has >= MIN_PX pixels and >= MIN_FRAC of
    the object's unoccluded outline is visible.
  * With --reinit: the object is registered again, the same way, each time it comes back after
    LOST_FRAMES frames with fewer than LOST_PX visible pixels. The count is saved (n_register).
  * --depth true: the depth image is the true one (objects and hands only, 0 elsewhere).
    --depth metric3d: Metric3D's estimate, from depth_metric3d.npz (half size, resized).
    --depth sensor: the dataset's own depth camera image, as recorded (holes are 0).
    --depth none: no depth at all; see register_nodepth. Tracking then gets an all-zero depth image.
The pose itself is never initialised from the true pose.

Hands are drawn as 9 mm tubes along the true joints plus a palm sheet: enough to occlude, not a
hand mesh. Where the dataset ships a per-pixel label image (DexYCB: `seg` in labels_%06d.npz, drawn
by its authors from the object models and the MANO hand) and obj_gt.npz has seg_ids, an object
keeps only the pixels that image gives it, so the hand hides what a real hand would. Forearms are
in neither, so a mask can still include arm pixels.

Writes --out in --seq:
    obj_ids (N,)   T_cam_obj (N,T,4,4) NaN before the first registration
    vis_px (N,T)   true visible pixels      full_px (N,T) pixels if nothing were in front
    n_register (N,)   registered (N,T) bool: frames on which register() ran
    sig_through (N,T) share of the object's pixels, drawn at the ESTIMATED pose, where the given depth
                      reads at least THROUGH_M farther than the drawn surface (the camera sees through it);
                      sig_cover (N,T) share of the true visible mask the drawn estimate covers. Both NaN
                      without a pose; see lost_signals(). With --lost through|cover they trigger a new
                      registration (true mask) once past --lost_thr for --lost_frames frames in a row.
    depth_ratio (N,T) median of given depth / true depth over the object's true visible pixels that
                      have a depth value; depth_hole (N,T) the fraction of those pixels with none.
                      NaN where the object is not in view or no depth is given.
"""
import argparse, glob, json, logging, os, sys, time
import cv2, numpy as np, torch, trimesh

sys.path.insert(0, "/opt/FoundationPose")
import nvdiffrast.torch as dr  # noqa: E402

MIN_PX, MIN_FRAC, LOST_PX, LOST_FRAMES = 300, 0.6, 50, 15
MIN_BRIGHT = 40  # default for --min_bright: mean pixel value below which a frame is not registered on. ARCTIC's videos open on
# a near-black frame (about 20). It is a whole-image mean, so it is wrong for a lit object on a black table: half of DexYCB's
# videos average under 40 on every frame, and that run passes --min_bright 0 (its clips have no dark lead-in).
BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
PALM = [(0, 1, 5), (0, 5, 9), (0, 9, 13), (0, 13, 17)]
SIDES, RADIUS = 8, 0.009


def hand_mesh(joints):
    """joints (21,3) -> vertices, faces of tubes along the bones and a palm sheet."""
    a = joints[[b[0] for b in BONES]]; b = joints[[b[1] for b in BONES]]
    ax = b - a; ax /= np.linalg.norm(ax, axis=1, keepdims=True) + 1e-9
    ref = np.where(np.abs(ax[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
    u = np.cross(ax, ref); u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(ax, u)
    th = np.arange(SIDES) * 2 * np.pi / SIDES
    ring = RADIUS * (np.cos(th)[None, :, None] * u[:, None] + np.sin(th)[None, :, None] * v[:, None])  # (B,S,3)
    verts = np.concatenate([(a[:, None] + ring).reshape(-1, 3), (b[:, None] + ring).reshape(-1, 3), joints])
    nb = len(BONES); faces = []
    for i in range(nb):
        for s in range(SIDES):
            p, q = i * SIDES + s, i * SIDES + (s + 1) % SIDES
            faces += [(p, q, nb * SIDES + p), (q, nb * SIDES + q, nb * SIDES + p)]
    off = 2 * nb * SIDES
    faces += [(off + i, off + j, off + k) for i, j, k in PALM]
    return verts, np.array(faces)


def rasterize(glctx, verts, faces, K, H, W):
    """Camera-frame vertices -> (depth (H,W) metres, 0 where empty; triangle index (H,W), -1 where empty)."""
    X, Y, Z = verts.unbind(-1)
    near, far = 0.01, 20.0
    clip = torch.stack([2 * (K[0, 0] * X + (K[0, 2] + 0.5) * Z) / W - Z,
                        2 * (K[1, 1] * Y + (K[1, 2] + 0.5) * Z) / H - Z,
                        (Z * (far + near) - 2 * far * near) / (far - near), Z], -1)[None]
    rast, _ = dr.rasterize(glctx, clip.contiguous(), faces, resolution=(H, W))
    depth, _ = dr.interpolate(Z[None, :, None].contiguous(), rast, faces)
    tri = rast[0, ..., 3].long() - 1
    return torch.where(tri >= 0, depth[0, ..., 0], torch.zeros_like(depth[0, ..., 0])), tri


THROUGH_M = 0.03


def lost_signals(dren, depth, true_mask):
    """dren: the object drawn at the estimated pose (H,W, 0 where empty); depth: the depth image given
    (0 = no reading); true_mask: the object's true visible pixels. Returns (through, cover), NaN where
    there is too little to judge (under 50 pixels)."""
    r = dren > 0
    have = r & (depth > 0.001)
    through = float(((depth > dren + THROUGH_M) & have).sum() / have.sum()) if have.sum() >= 50 else float("nan")
    cover = float((r & true_mask).sum() / true_mask.sum()) if true_mask.sum() >= 50 else float("nan")
    return through, cover


def register_nodepth(est, K, rgb, mask, free, area_of, lo=0.15, hi=2.0):
    """Register with no depth image, the way RGBTrack does (tools.binary_search_depth and its
    register(rough_depth_guess=...), read at commit 23e43f8), on the stock FoundationPose networks:
    guess a depth, place the hypotheses there, refine and score with an all-zero depth image, then
    bisect the guess until the drawn outline has the mask's area. `free` marks pixels where nothing
    else is in front, so an occluded object is not judged too small. This is our copy of the scheme,
    not RGBTrack's code."""
    from Utils import depth2xyzmap
    zero = np.zeros(mask.shape, np.float32); xyz = depth2xyzmap(zero, K)
    est.H, est.W = mask.shape; est.K = K; est.ob_mask = mask
    target, last, pose = int(mask.sum()), np.inf, None
    while lo <= hi:
        mid = (lo + hi) / 2
        dg = np.full(mask.shape, mid, np.float32)
        poses = est.generate_random_pose_hypo(K=K, rgb=rgb, depth=dg, mask=mask, scene_pts=None)
        poses[:, :3, 3] = torch.as_tensor(est.guess_translation(depth=dg, mask=mask, K=K).reshape(1, 3), device="cuda")
        poses, _ = est.refiner.predict(mesh=est.mesh, mesh_tensors=est.mesh_tensors, rgb=rgb, depth=zero, K=K,
                                       ob_in_cams=poses.data.cpu().numpy(), normal_map=None, xyz_map=xyz, glctx=est.glctx,
                                       mesh_diameter=est.diameter, iteration=5, get_vis=False)
        scores, _ = est.scorer.predict(mesh=est.mesh, rgb=rgb, depth=zero, K=K, ob_in_cams=poses.data.cpu().numpy(),
                                       normal_map=None, mesh_tensors=est.mesh_tensors, glctx=est.glctx,
                                       mesh_diameter=est.diameter, get_vis=False)
        best = poses[torch.as_tensor(scores).argmax()]
        est.pose_last = best
        pose = (best @ est.get_tf_to_centered_mesh()).data.cpu().numpy()
        if abs(pose[2, 3] - last) < 1e-2 or hi - lo < 1e-3:
            break
        last = pose[2, 3]
        if area_of(pose, free) > target:
            lo = mid
        else:
            hi = mid
    return pose


class Frames:
    """Colour frames (and sensor depth) of a sequence, from video.mp4 or from the folder in frames_dir.txt."""

    def __init__(self, seq):
        self.dir = self.cap = None
        if os.path.exists(seq + "/video.mp4"):
            self.cap = cv2.VideoCapture(seq + "/video.mp4")
            self.H, self.W = int(self.cap.get(4)), int(self.cap.get(3))
        else:
            self.dir = open(seq + "/frames_dir.txt").read().strip()
            self.H, self.W = cv2.imread(self.dir + "/color_000000.jpg").shape[:2]

    def read(self, t):
        if self.cap is not None:
            ok, bgr = self.cap.read()
            assert ok, "video ended at frame %d" % t
            return bgr
        bgr = cv2.imread("%s/color_%06d.jpg" % (self.dir, t))
        assert bgr is not None, "no colour frame %d in %s" % (t, self.dir)
        return bgr

    def seg(self, t):
        f = "%s/labels_%06d.npz" % (self.dir, t) if self.dir else ""
        if not os.path.exists(f):
            return None
        with np.load(f) as lab:
            return lab["seg"].astype(np.int64)

    def sensor_depth(self, t):
        d = cv2.imread("%s/aligned_depth_to_color_%06d.png" % (self.dir, t), cv2.IMREAD_UNCHANGED)
        assert d is not None and d.dtype == np.uint16, "no 16-bit depth for frame %d in %s" % (t, self.dir)
        return d.astype(np.float32) / 1000.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq", required=True, nargs="+"); ap.add_argument("--mesh_root", required=True)
    ap.add_argument("--depth", choices=["true", "sensor", "metric3d", "none"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reinit", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated object ids")
    ap.add_argument("--max_frames", type=int, default=0)
    ap.add_argument("--min_bright", type=float, default=MIN_BRIGHT)
    ap.add_argument("--lost", choices=["none", "through", "cover", "either"], default="none",
                    help="either: see-through over --lost_thr or 1 - cover over --lost_thr2")
    ap.add_argument("--lost_thr", type=float, default=0.5); ap.add_argument("--lost_thr2", type=float, default=0.5); ap.add_argument("--lost_frames", type=int, default=3)
    ap.add_argument("--refrac", type=float, default=0.3, help="visible share of the outline needed to register again after a lost call")
    ap.add_argument("--every_frame", action="store_true", help="register afresh on every good frame, no tracking (a ceiling)")
    ap.add_argument("--only_grasped", action="store_true", help="only the object gt.npz names as grasped")
    ap.add_argument("--mask_file", default="", help="npz in the sequence folder with masks (N,T,H,W): used for the cover signal and for every "
                    "registration after the first, in place of the true visible mask")
    ap.add_argument("--prompts_only", action="store_true", help="no pose estimation: write obj_prompts.npz, each object's true visible "
                    "mask on the frame where it would first be registered (the one prompt SAM 2 is given)")
    ap.add_argument("--debug_dir", default="")
    a = ap.parse_args()

    from estimater import ScorePredictor, PoseRefinePredictor
    logging.getLogger().setLevel(logging.WARNING)
    glctx = dr.RasterizeCudaContext()
    scorer, refiner = ScorePredictor(), PoseRefinePredictor()
    for seq in a.seq:
        seq = seq.rstrip("/")
        if os.path.exists(os.path.join(seq, a.out)):
            print("have", os.path.basename(seq), flush=True)
            continue
        try:
            run_one(a, seq, glctx, scorer, refiner)
        except Exception as e:  # one bad sequence must not stop the rest
            print("Error in %s: %r" % (os.path.basename(seq), e), flush=True)
        torch.cuda.empty_cache()


def run_one(a, seq, glctx, scorer, refiner):
    from estimater import FoundationPose, set_seed
    set_seed(0)
    dev = "cuda"
    gt, og = np.load(seq + "/gt.npz"), np.load(seq + "/obj_gt.npz")
    T = len(gt["frame_ids"]) if not a.max_frames else min(a.max_frames, len(gt["frame_ids"]))
    ids = [str(x) for x in og["obj_ids"]]
    cam_obj = np.einsum("tij,ntjk->ntik", gt["cam_T_cam_world"][:T], og["obj_T_world"][:, :T])   # (N,T,4,4)
    hands_cam = np.einsum("tij,htkj->htki", gt["cam_T_cam_world"][:T, :3, :3], gt["hand_joints_world"][:, :T]) \
        + gt["cam_T_cam_world"][None, :T, None, :3, 3]

    meshes = []
    for oid in ids:
        f = [p for p in sorted(glob.glob(os.path.join(a.mesh_root, oid, "*"))) if p.lower().endswith((".ply", ".obj"))][0]
        meshes.append(trimesh.load(f, process=False, force="mesh"))
    mv = [torch.as_tensor(np.asarray(m.vertices), dtype=torch.float32, device=dev) for m in meshes]
    mf = [torch.as_tensor(np.asarray(m.faces), dtype=torch.int32, device=dev) for m in meshes]

    frames = Frames(seq)
    H, W = frames.H, frames.W
    m3d = np.load(seq + "/depth_metric3d.npz")["depth"] if a.depth == "metric3d" else None
    given = np.load(os.path.join(seq, a.mask_file))["masks"] if a.mask_file else None
    want = [i for i, o in enumerate(ids) if not a.only or o in a.only.split(",")]
    if a.only_grasped:
        want = [i for i in want if ids[i] == str(gt["grasped"])]
    pm = np.zeros((len(ids), H, W), bool); pf = np.full(len(ids), -1)
    est = {} if a.prompts_only else {i: FoundationPose(model_pts=meshes[i].vertices, model_normals=meshes[i].vertex_normals, mesh=meshes[i],
                             scorer=scorer, refiner=refiner, glctx=glctx, debug=0, debug_dir="/tmp/fp_debug") for i in want}

    N = len(ids)
    out = np.full((N, T, 4, 4), np.nan); vis = np.zeros((N, T), int); full = np.zeros((N, T), int)
    ratio = np.full((N, T), np.nan); hole = np.full((N, T), np.nan)
    thr_sig = np.full((N, T), np.nan); cov_sig = np.full((N, T), np.nan); bad = {i: 0 for i in want}; relost = np.zeros((N, T), bool)
    reg = np.zeros((N, T), bool); live = {i: False for i in want}; gone = {i: 0 for i in want}
    t0 = time.time()
    for t in range(T):
        bgr = frames.read(t)
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        K = gt["cam_K"][t]; Kt = torch.as_tensor(K, dtype=torch.float32, device=dev)
        # everything true in one z-buffer: objects, then hands
        vs, fs, owner, n = [], [], [], 0
        for i in range(N):
            Tc = cam_obj[i, t]
            if not np.isfinite(Tc).all():
                continue
            Tt = torch.as_tensor(Tc, dtype=torch.float32, device=dev)
            v = mv[i] @ Tt[:3, :3].T + Tt[:3, 3]
            d1, tri1 = rasterize(glctx, v, mf[i], Kt, H, W)
            full[i, t] = int((tri1 >= 0).sum())
            vs.append(v); fs.append(mf[i] + n); owner.append(torch.full((len(mf[i]),), i, device=dev)); n += len(v)
        for h in (0, 1):
            j = hands_cam[h, t]
            if np.isfinite(j).all() and (j[:, 2] > 0.05).all():
                hv, hf = hand_mesh(j)
                vs.append(torch.as_tensor(hv, dtype=torch.float32, device=dev))
                fs.append(torch.as_tensor(hf, dtype=torch.int32, device=dev) + n)
                owner.append(torch.full((len(hf),), -1, device=dev)); n += len(hv)
        if vs:
            dtrue, tri = rasterize(glctx, torch.cat(vs), torch.cat(fs), Kt, H, W)
            own = torch.where(tri >= 0, torch.cat(owner)[tri.clamp(min=0)], torch.full_like(tri, -2))
        else:
            dtrue = torch.zeros((H, W), device=dev); own = torch.full((H, W), -2, device=dev)
        seg = frames.seg(t) if "seg_ids" in og.files else None
        if seg is not None:
            lut = torch.as_tensor(og["seg_ids"].astype(np.int64), device=dev)
            hidden = (own >= 0) & (torch.as_tensor(seg, device=dev) != lut[own.clamp(min=0)])
            own = torch.where(hidden, torch.full_like(own, -1), own)
            dtrue = torch.where(hidden, torch.zeros_like(dtrue), dtrue)   # something real is in front; its depth is unknown
        for i in range(N):
            vis[i, t] = int((own == i).sum())
        if a.depth == "none":
            depth = np.zeros((H, W), np.float32)
        elif a.depth == "sensor":
            depth = frames.sensor_depth(t)
        else:
            depth = dtrue.cpu().numpy() if m3d is None else cv2.resize(m3d[t].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        depth = np.ascontiguousarray(depth, dtype=np.float32)
        if a.depth in ("sensor", "metric3d"):
            dt_np, own_np = dtrue.cpu().numpy(), own.cpu().numpy()
            for i in range(N):
                m = own_np == i
                if m.sum() >= LOST_PX:
                    got = depth[m] > 0.001
                    hole[i, t] = 1 - got.mean()
                    if got.any():
                        ratio[i, t] = np.median(depth[m][got] / dt_np[m][got])

        def area_of(pose, free, i=None):
            Tt = torch.as_tensor(pose, dtype=torch.float32, device=dev)
            _, tr = rasterize(glctx, mv[cur] @ Tt[:3, :3].T + Tt[:3, 3], mf[cur], Kt, H, W)
            return int(((tr >= 0) & free).sum())
        for i in want:
            good = vis[i, t] >= MIN_PX and vis[i, t] >= MIN_FRAC * max(full[i, t], 1) and rgb.mean() >= a.min_bright
            if a.prompts_only:
                if good and pf[i] < 0:
                    pm[i] = (own == i).cpu().numpy(); pf[i] = t
                continue
            gone[i] = gone[i] + 1 if vis[i, t] < LOST_PX else 0
            if live[i] and a.reinit and gone[i] >= LOST_FRAMES:
                live[i] = False
            if given is not None:       # a segmenter's mask: no true pose to say what share of the outline shows
                regood = given[i, t].sum() >= MIN_PX
            else:
                regood = vis[i, t] >= MIN_PX and vis[i, t] >= a.refrac * max(full[i, t], 1)
            if live[i] and ((a.lost != "none" and bad[i] >= a.lost_frames) or a.every_frame) and regood:
                mask = (own == i).cpu().numpy() if given is None else given[i, t]
                if a.depth == "none":       # no depth to register with: the same size-matching search as the first registration
                    cur = i
                    out[i, t] = register_nodepth(est[i], K, rgb, mask, torch.as_tensor(mask, device=dev) | (own == -2), area_of)
                else:
                    out[i, t] = est[i].register(K=K, rgb=rgb, depth=depth, ob_mask=mask, iteration=5)
                reg[i, t] = True; relost[i, t] = not a.every_frame; bad[i] = 0
                continue
            if not live[i]:
                if good and (a.reinit or reg[i].sum() == 0):
                    mask = (own == i).cpu().numpy()
                    if a.depth == "none":
                        cur = i
                        out[i, t] = register_nodepth(est[i], K, rgb, mask, (own == i) | (own == -2), area_of)
                    else:
                        out[i, t] = est[i].register(K=K, rgb=rgb, depth=depth, ob_mask=mask, iteration=5)
                    live[i] = True; reg[i, t] = True
                elif reg[i].sum():          # lost and waiting: keep reporting the tracker's last pose
                    out[i, t] = out[i, t - 1]
            else:
                out[i, t] = est[i].track_one(rgb=rgb, depth=depth, K=K, iteration=2)
        for i in want:
            if np.isfinite(out[i, t]).all():
                Tt = torch.as_tensor(out[i, t], dtype=torch.float32, device=dev)
                dren, _ = rasterize(glctx, mv[i] @ Tt[:3, :3].T + Tt[:3, 3], mf[i], Kt, H, W)
                thr_sig[i, t], cov_sig[i, t] = lost_signals(dren.cpu().numpy(), depth, (own == i).cpu().numpy() if given is None else given[i, t])
                if a.lost == "either":
                    hit = (np.isfinite(thr_sig[i, t]) and thr_sig[i, t] > a.lost_thr) or (np.isfinite(cov_sig[i, t]) and 1 - cov_sig[i, t] > a.lost_thr2)
                else:
                    s = thr_sig[i, t] if a.lost == "through" else 1 - cov_sig[i, t] if a.lost == "cover" else np.nan
                    hit = np.isfinite(s) and s > a.lost_thr
                bad[i] = bad[i] + 1 if hit else 0
        if a.debug_dir and t % 30 == 0:
            os.makedirs(a.debug_dir, exist_ok=True)
            img = bgr.copy()
            for i in want:
                if np.isfinite(out[i, t]).all():
                    p = np.asarray(meshes[i].vertices)[::max(1, len(meshes[i].vertices) // 300)] @ out[i, t][:3, :3].T + out[i, t][:3, 3]
                    uv = (p @ K.T); uv = (uv[:, :2] / uv[:, 2:]).astype(int)
                    for x, y in uv:
                        cv2.circle(img, (int(x), int(y)), 1, (0, 255, 0), -1)
            cv2.imwrite("%s/%05d.jpg" % (a.debug_dir, t), img)
        if t % 200 == 0:
            print("  frame %d/%d  %.0f s" % (t, T, time.time() - t0), flush=True)
    if a.prompts_only:
        np.savez_compressed(os.path.join(seq, "obj_prompts.npz"), masks=pm, frame=pf, obj_ids=np.array(ids))
        print("%s: prompts on frames %s" % (os.path.basename(seq), pf.tolist()), flush=True)
        return
    np.savez_compressed(os.path.join(seq, a.out), obj_ids=np.array(ids), T_cam_obj=out, vis_px=vis, full_px=full,
                        registered=reg, n_register=reg.sum(1), depth_ratio=ratio, depth_hole=hole, sig_through=thr_sig, sig_cover=cov_sig, relost=relost,
                        meta=json.dumps({"producer": "FoundationPose a1b694b, model-based, register + track_one",
                                         "depth": a.depth, "reinit": bool(a.reinit), "mask": "true, at registration only",
                                         "min_px": MIN_PX, "min_frac": MIN_FRAC, "min_bright": a.min_bright, "lost": a.lost, "lost_thr": a.lost_thr, "lost_thr2": a.lost_thr2, "lost_frames": a.lost_frames, "refrac": a.refrac, "mask_file": a.mask_file, "every_frame": bool(a.every_frame), "lost_px": LOST_PX, "gone_frames": LOST_FRAMES}))
    print("%s: %d objects, %d frames, %.0f s, registrations %s" % (os.path.basename(seq), len(want), T, time.time() - t0,
                                                                  reg.sum(1)[want].tolist()), flush=True)


if __name__ == "__main__":
    main()
