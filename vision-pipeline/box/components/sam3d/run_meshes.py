"""Stage 4.3: a mesh in metres for each handled object, from one frame of the clip. SAM 3D Objects.

    CONDA_PREFIX=~/xray/envs/sam3d PATH=~/xray/envs/sam3d/bin:$PATH ~/xray/envs/sam3d/bin/python box/components/sam3d/run_meshes.py \
        <sequence folder> --masks obj_masks_found.npz [--depth depth_metric3d.npz] [--gt]

Per object in --masks (N, T, H, W):
  * The frame: among frames where the mask is one blob, does not touch the image border and has no hand on it
    (--hand_masks), the one whose mask size is at the 75th percentile.
  * SAM 3D Objects gets that frame and mask. With --depth it also gets a pointmap built from that
    depth map and the clip's intrinsics (so its layout is in our metres); without, it uses its own depth model.
  * Its mesh comes in a unit box; its layout `scale` (one number per axis) puts it in the pointmap's
    units. The mesh is written scaled by that, as <sequence>/meshes/<id>/mesh.obj, where id is found_<n>.
Writes <sequence>/objects_found.json for the MegaPose step, obj_masks_meshed.npz (the masks of the objects that got a
mesh, in that order) and obj_points.npz (4,000 surface points per mesh) ([{id, mesh, mesh_units, frame, scale, extents_m}]).
Intrinsics: gt.npz's cam_K if present, else inputs.json's K (fx fy cx cy). --gt prints each mesh's
sorted box extents against the true mesh's, matching found objects to true ones by mask overlap with
the true first-frame prompts (obj_prompts.npz); it reads ground truth for that printout only.
"""
import argparse, json, os, sys
import cv2, numpy as np, torch

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--masks", default="obj_masks_found.npz"); ap.add_argument("--depth", default=""); ap.add_argument("--hand_masks", default="hand_masks_sam2.npz", help="(2, T, H, W); frames where a hand touches the object's mask are not used")
ap.add_argument("--classes", default="object_classes.json", help="classify_objects.py's output: tracks not classed rigid are not meshed (none skipped if absent)")
ap.add_argument("--n_views", type=int, default=1, help="mesh each object from this many frames (the usual pick, then the usable frames farthest in time from those picked); written as meshes/<id>/view_<frame>/mesh.obj, objects_found_view<k>.json and obj_points_view<k>.npz, leaving the single-frame outputs alone. PROPOSED, the user's idea (7 Dec): pick the mesh whose fit matches the masks best")
ap.add_argument("--gt", action="store_true"); ap.add_argument("--mesh_root", default=os.path.expanduser("~/xray/datasets/oakink2/_x_object_raw/object_raw/align_ds"))
a = ap.parse_args(); d = os.path.abspath(a.seq.rstrip("/"))
repo = os.path.expanduser("~/xray/src/sam-3d-objects"); os.chdir(repo); sys.path.append("notebook")
from inference import Inference  # noqa: E402
inf = Inference("checkpoints/hf/pipeline.yaml", compile=False)
M = np.load(d + "/" + a.masks)["masks"]; N, T, H, W = M.shape
if os.path.exists(d + "/gt.npz"):
    K = np.load(d + "/gt.npz")["cam_K"][0]
else:
    fx, fy, cx, cy = json.load(open(d + "/inputs.json"))["K"]; K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
D = np.load(d + "/" + a.depth) if a.depth else None
HM = np.load(d + "/" + a.hand_masks)["masks"] if a.hand_masks and os.path.exists(d + "/" + a.hand_masks) else None
CLS = json.load(open(d + "/" + a.classes))["tracks"] if a.classes and os.path.exists(d + "/" + a.classes) else {}
objs = []; pts = []; views = {}
for i in range(N):
    if CLS.get("found_%d" % i, {}).get("cls", "rigid") != "rigid":       # classify_objects.py: only rigid things get a mesh
        print("object %d: %s, not meshed" % (i, CLS["found_%d" % i]["cls"])); continue
    area = M[i].sum((1, 2)).astype(float)
    edge = M[i, :, 0].any(1) | M[i, :, -1].any(1) | M[i, :, :, 0].any(1) | M[i, :, :, -1].any(1)
    # One blob, away from the border, no hand on it; then the frame at the 75th percentile of mask size. The largest
    # mask is not used: on the pilot sweep it was the frame where SAM 2's track had leaked onto the mat or a second
    # object, which gave meshes 2.6 and 4.55 times too big.
    # Only the object's longest stretch of frames with a mask (added 7 Dec: on the user's bag clip a 10-frame leak of
    # the eraser's track onto the bag was the only stretch with no hand on the mask, and the eraser got the bag's mesh).
    have = area >= 300; e_ = np.flatnonzero(np.diff(np.r_[0, have.astype(int), 0]))
    rr = max(zip(e_[::2], e_[1::2]), key=lambda r: r[1] - r[0]) if len(e_) else (0, 0)
    main = np.zeros(T, bool); main[rr[0]:rr[1]] = True
    good = have & ~edge & main; touch = np.zeros(T)
    for t in np.where(good)[0]:
        n_cc, _, st, _ = cv2.connectedComponentsWithStats(M[i, t].astype(np.uint8))
        if n_cc < 2 or st[1:, cv2.CC_STAT_AREA].max() < 0.9 * area[t]:
            good[t] = False
        elif HM is not None and t < HM.shape[1]:
            touch[t] = (cv2.dilate(M[i, t].astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool) & (HM[0, t] | HM[1, t])).sum() / max(area[t], 1)
    if good.any() and not (good & (touch == 0)).any():     # always in a hand: the frames the hand covers least
        good &= touch <= np.percentile(touch[good], 20)
    else:
        good &= touch == 0
    if not good.any():
        good = area >= 300                                 # last resort: any frame with a mask
    if not good.any():
        print("object %d: no usable frame" % i); continue
    cand = np.where(good)[0]; t0 = int(cand[np.abs(area[cand] - np.percentile(area[cand], 75)).argmin()])
    picks = [t0]
    if a.n_views > 1:                                      # views with at least half the main pick's mask: frames at the stretch's ends show a sliver
        cand = cand[area[cand] >= 0.5 * area[t0]]
    while len(picks) < min(a.n_views, len(cand)):
        picks.append(int(max(cand, key=lambda x: min(abs(int(x) - p) for p in picks))))
    for k, t in enumerate(picks):
        img = cv2.cvtColor(cv2.imread("%s/video/extracted_images/%04d.jpg" % (d, t)), cv2.COLOR_BGR2RGB)
        pm = None
        if D is not None:
            z = cv2.resize(D["depth"][t].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
            u, v = np.meshgrid(np.arange(W), np.arange(H))
            # pytorch3d camera convention: x to the left, y up, z forward
            pm = torch.from_numpy(np.stack([-(u - K[0, 2]) / K[0, 0] * z, -(v - K[1, 2]) / K[1, 1] * z, z], -1).astype(np.float32))
        out = inf(img, M[i, t], seed=42, pointmap=pm)
        s = out["scale"].flatten().float().cpu().numpy(); g = out["glb"]; V = np.asarray(g.vertices) * s
        sub = "found_%d" % i if a.n_views == 1 else "found_%d/view_%04d" % (i, t)
        os.makedirs("%s/meshes/%s" % (d, sub), exist_ok=True); import trimesh
        F = np.asarray(g.faces)
        if len(F) > 20000:                                     # MegaPose renders the mesh hundreds of times per frame: 20,000 faces is plenty
            import open3d as o3d
            om = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(V), o3d.utility.Vector3iVector(F)).simplify_quadric_decimation(20000)
            V, F = np.asarray(om.vertices), np.asarray(om.triangles)
        m = trimesh.Trimesh(V, F, process=False); m.export("%s/meshes/%s/mesh.obj" % (d, sub))        # vertex colours are dropped (panda3d reads .obj without them)
        g.export("%s/meshes/%s/sam3d.glb" % (d, sub)); pk = np.asarray(trimesh.sample.sample_surface(m, 4000, seed=0)[0])
        ext = np.sort(V.max(0) - V.min(0))[::-1]
        o_ = dict(id="found_%d" % i, index=i, mesh="meshes/%s/mesh.obj" % sub, mesh_units="m", frame=t, scale=s.tolist(), extents_m=ext.tolist(),
                  translation=out["translation"].flatten().float().cpu().numpy().tolist(), rotation_wxyz=out["rotation"].flatten().float().cpu().numpy().tolist())
        views.setdefault(k, []).append((o_, pk))
        if k == 0:
            objs.append(o_); pts.append(pk)
        print("object %d: frame %d, mask %d px, scale %.3f, extents %s m, %d vertices" % (i, t, M[i, t].sum(), s[0], np.round(ext, 3).tolist(), len(V)), flush=True)
if a.n_views > 1:                                          # one set per view, for pick_mesh.py; view 0 is also written under the usual names below
    for k, lst in sorted(views.items()):
        have = {o["id"]: (o, p) for o, p in lst}
        full = [have.get(o["id"], (o, pts[j])) for j, o in enumerate(objs)]   # an object with too few usable frames keeps its first view here: every list holds the same objects in the same order (MegaPose pairs meshes and masks by position)
        json.dump([o for o, _ in full], open(d + "/objects_found_view%d.json" % k, "w"), indent=1)
        np.savez_compressed(d + "/obj_points_view%d.npz" % k, obj_points=np.array([p for _, p in full]), obj_ids=np.array([o["id"] for o, _ in full]))
    print("peak GPU %.1f GB" % (torch.cuda.max_memory_allocated() / 1e9))
json.dump(objs, open(d + "/objects_found.json", "w"), indent=1)
keep = [o["index"] for o in objs]          # the later steps want masks and points in the order of objects_found.json
np.savez_compressed(d + "/obj_masks_meshed.npz", masks=M[keep], index=np.array(keep))
np.savez_compressed(d + "/obj_points.npz", obj_points=np.array(pts), obj_ids=np.array([o["id"] for o in objs]))
if a.gt:
    import glob, trimesh
    og = np.load(d + "/obj_gt.npz", allow_pickle=True); pr = np.load(d + "/obj_prompts.npz")
    for o in objs:
        f = pr["frame"]; iou = [(M[o["index"], f[j]] & pr["masks"][j]).sum() / max((M[o["index"], f[j]] | pr["masks"][j]).sum(), 1) if f[j] >= 0 else 0 for j in range(len(f))]
        j = int(np.argmax(iou)); p = og["obj_points"][j]; te = np.sort(p.max(0) - p.min(0))[::-1]
        print("%s -> true %s (mask overlap %.2f): extents %s against true %s m, ratio of the longest %.2f" % (o["id"], og["obj_ids"][j], iou[j], np.round(o["extents_m"], 3).tolist(), np.round(te, 3).tolist(), o["extents_m"][0] / te[0]))
print("peak GPU %.1f GB" % (torch.cuda.max_memory_allocated() / 1e9))
