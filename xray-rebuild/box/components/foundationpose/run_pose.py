"""FoundationPose on one sequence: a 6D pose per frame for each object with a known mesh.

Run in the FoundationPose container:

    python /xray/foundationpose/run_pose.py --seq /work/oakink2/<name> \
        --mesh_root /data/oakink2/_x_object_raw/object_raw/align_ds --depth true --out obj_pose_fp_true.npz

Reads from --seq: video.mp4, gt.npz (cam_K, cam_T_cam_world, hand_joints_world), obj_gt.npz
(obj_ids, obj_T_world), and for --depth metric3d also depth_metric3d.npz.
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
    --depth none: no depth at all; see register_nodepth. Tracking then gets an all-zero depth image.
The pose itself is never initialised from the true pose.

Hands are drawn as 9 mm tubes along the true joints plus a palm sheet: enough to occlude, not a
hand mesh.

Writes --out in --seq:
    obj_ids (N,)   T_cam_obj (N,T,4,4) NaN before the first registration
    vis_px (N,T)   true visible pixels      full_px (N,T) pixels if nothing were in front
    n_register (N,)   registered (N,T) bool: frames on which register() ran
"""
import argparse, glob, json, logging, os, sys, time
import cv2, numpy as np, torch, trimesh

sys.path.insert(0, "/opt/FoundationPose")
import nvdiffrast.torch as dr  # noqa: E402

MIN_PX, MIN_FRAC, LOST_PX, LOST_FRAMES = 300, 0.6, 50, 15
MIN_BRIGHT = 40  # mean pixel value; ARCTIC's videos open on a near-black frame (about 20), which is no frame to register on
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq", required=True); ap.add_argument("--mesh_root", required=True)
    ap.add_argument("--depth", choices=["true", "metric3d", "none"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reinit", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated object ids")
    ap.add_argument("--max_frames", type=int, default=0)
    ap.add_argument("--debug_dir", default="")
    a = ap.parse_args()

    from estimater import FoundationPose, ScorePredictor, PoseRefinePredictor, set_seed
    logging.getLogger().setLevel(logging.WARNING)
    set_seed(0)
    dev = "cuda"
    gt, og = np.load(a.seq + "/gt.npz"), np.load(a.seq + "/obj_gt.npz")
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

    cap = cv2.VideoCapture(a.seq + "/video.mp4")
    H, W = int(cap.get(4)), int(cap.get(3))
    m3d = np.load(a.seq + "/depth_metric3d.npz")["depth"] if a.depth == "metric3d" else None
    glctx = dr.RasterizeCudaContext()
    scorer, refiner = ScorePredictor(), PoseRefinePredictor()
    want = [i for i, o in enumerate(ids) if not a.only or o in a.only.split(",")]
    est = {i: FoundationPose(model_pts=meshes[i].vertices, model_normals=meshes[i].vertex_normals, mesh=meshes[i],
                             scorer=scorer, refiner=refiner, glctx=glctx, debug=0, debug_dir="/tmp/fp_debug") for i in want}

    N = len(ids)
    out = np.full((N, T, 4, 4), np.nan); vis = np.zeros((N, T), int); full = np.zeros((N, T), int)
    reg = np.zeros((N, T), bool); live = {i: False for i in want}; gone = {i: 0 for i in want}
    t0 = time.time()
    for t in range(T):
        ok, bgr = cap.read()
        assert ok, "video ended at frame %d of %d" % (t, T)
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
        for i in range(N):
            vis[i, t] = int((own == i).sum())
        if a.depth == "none":
            depth = np.zeros((H, W), np.float32)
        else:
            depth = dtrue.cpu().numpy() if m3d is None else cv2.resize(m3d[t].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        depth = np.ascontiguousarray(depth, dtype=np.float32)

        def area_of(pose, free, i=None):
            Tt = torch.as_tensor(pose, dtype=torch.float32, device=dev)
            _, tr = rasterize(glctx, mv[cur] @ Tt[:3, :3].T + Tt[:3, 3], mf[cur], Kt, H, W)
            return int(((tr >= 0) & free).sum())
        for i in want:
            good = vis[i, t] >= MIN_PX and vis[i, t] >= MIN_FRAC * max(full[i, t], 1) and rgb.mean() >= MIN_BRIGHT
            gone[i] = gone[i] + 1 if vis[i, t] < LOST_PX else 0
            if live[i] and a.reinit and gone[i] >= LOST_FRAMES:
                live[i] = False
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
    np.savez_compressed(os.path.join(a.seq, a.out), obj_ids=np.array(ids), T_cam_obj=out, vis_px=vis, full_px=full,
                        registered=reg, n_register=reg.sum(1),
                        meta=json.dumps({"producer": "FoundationPose a1b694b, model-based, register + track_one",
                                         "depth": a.depth, "reinit": bool(a.reinit), "mask": "true, at registration only",
                                         "min_px": MIN_PX, "min_frac": MIN_FRAC, "min_bright": MIN_BRIGHT, "lost_px": LOST_PX, "lost_frames": LOST_FRAMES}))
    print("%s: %d objects, %d frames, %.0f s, registrations %s" % (os.path.basename(a.seq), len(want), T, time.time() - t0,
                                                                  reg.sum(1)[want].tolist()), flush=True)


if __name__ == "__main__":
    main()
