"""Does the sensor read the held object too far, or only its edge? No pose estimate is involved in
the depth comparison: the sensor's depth against the depth drawn from the mesh at the labelled pose.

Run in the FoundationPose container:

    python /xray/box/datasets/dexycb/depth_at_object.py --work /work/dexycb_obj --meshes /work/dexycb_meshes --subject 04 --pose obj_pose_fp_sensor_every.npz

For the grasped object on every frame after the lift (2 cm from where it started) with at least 300
visible labelled pixels: the median of sensor depth / drawn depth over the visible pixels within
5 px of the mask's edge, and over the pixels at least 10 px inside it. Frames are grouped by the
centre error of --pose on that frame (under 20, 20 to 50, 50 to 100, over 100 mm), so the near
misses can be compared with the hits. Also printed: the same ratios for objects on the table.
"""
import argparse, glob, os, sys
import cv2, numpy as np, torch, trimesh

sys.path.insert(0, "/xray/foundationpose"); sys.path.insert(0, "/opt/FoundationPose")
import nvdiffrast.torch as dr  # noqa: E402
from run_pose import rasterize  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True); ap.add_argument("--meshes", required=True); ap.add_argument("--pose", required=True)
ap.add_argument("--subject", default="04"); ap.add_argument("--out", default="/work/dexycb_depth_at_object.npz")
a = ap.parse_args()
glctx = dr.RasterizeCudaContext(); dev = "cuda"; meshes = {}; rows = []
for d in sorted(glob.glob(a.work + "/*subject-%s*/" % a.subject)):
    if not os.path.exists(d + a.pose):
        continue
    gt, og, po = np.load(d + "gt.npz"), np.load(d + "obj_gt.npz"), np.load(d + a.pose)
    src = open(d + "frames_dir.txt").read().strip()
    K = torch.as_tensor(gt["cam_K"][0], dtype=torch.float32, device=dev); T = po["T_cam_obj"].shape[1]
    for i, oid in enumerate(og["obj_ids"]):
        held = str(oid) == str(gt["grasped"]); Tg = og["obj_T_world"][i, :T]
        if not np.isfinite(Tg[0]).all():
            continue
        moved = np.linalg.norm(Tg[:, :3, 3] - Tg[0, :3, 3], axis=1) > 0.02
        first = int(np.argmax(moved)) if moved.any() else T
        if oid not in meshes:
            m = trimesh.load("%s/%s/textured_simple.obj" % (a.meshes, oid), process=False, force="mesh")
            meshes[oid] = (torch.as_tensor(np.asarray(m.vertices), dtype=torch.float32, device=dev), torch.as_tensor(np.asarray(m.faces), dtype=torch.int32, device=dev))
        v, f = meshes[oid]; c = og["obj_points"][i].mean(0)
        for t in (range(first, T) if held else range(0, T, 12)):      # table objects: every 12th frame is plenty
            if po["vis_px"][i, t] < 300 or not np.isfinite(Tg[t]).all():
                continue
            depth = cv2.imread("%s/aligned_depth_to_color_%06d.png" % (src, t), cv2.IMREAD_UNCHANGED).astype(np.float32) / 1000.0
            with np.load("%s/labels_%06d.npz" % (src, t)) as lab:
                vis = lab["seg"] == og["seg_ids"][i]
            Tt = torch.as_tensor(Tg[t], dtype=torch.float32, device=dev)
            dren, _ = rasterize(glctx, v @ Tt[:3, :3].T + Tt[:3, 3], f, K, depth.shape[0], depth.shape[1])
            dren = dren.cpu().numpy(); ok = vis & (dren > 0.05) & (depth > 0.05)
            dist = cv2.distanceTransform(vis.astype(np.uint8), cv2.DIST_L2, 3)
            ratio = np.where(ok, depth / np.maximum(dren, 1e-6), np.nan)
            edge, inner = ok & (dist <= 5), ok & (dist >= 10)
            Te = po["T_cam_obj"][i, t]
            err = 1000 * np.linalg.norm((Te[:3, :3] @ c + Te[:3, 3]) - (Tg[t, :3, :3] @ c + Tg[t, :3, 3])) if np.isfinite(Te).all() else np.nan
            rows.append((held, err, np.nanmedian(ratio[edge]) if edge.sum() >= 30 else np.nan, np.nanmedian(ratio[inner]) if inner.sum() >= 30 else np.nan,
                         np.nanmedian(ratio[ok]) if ok.sum() >= 30 else np.nan, inner.sum(), 1 - ok.sum() / max(vis.sum(), 1), float(np.median(dren[ok])) if ok.any() else np.nan))
R = np.array(rows, dtype=float); np.savez_compressed(a.out, rows=R)
held, err, edge, inner, allr, n_in, holes, z = R.T; held = held > 0


def line(name, k):
    f = lambda x: "%.3f (5-95%%: %.3f-%.3f)" % (*np.nanpercentile(x[k], [50, 5, 95]),) if np.isfinite(x[k]).any() else "-"  # noqa: E731
    print("  %-22s n %5d | whole mask %s | within 5 px of the edge %s | 10 px or more inside %s (frames with an inside: %d) | no sensor reading on %.2f of the mask | distance %.2f m" % (
        name, k.sum(), f(allr), f(edge), f(inner), np.isfinite(inner[k]).sum(), np.nanmedian(holes[k]), np.nanmedian(z[k])))


print("sensor depth / drawn depth, subject %s, medians over frames; frames grouped by the centre error of %s" % (a.subject, a.pose))
print("grasped object after the lift")
for name, lo, hi in (("under 20 mm", 0, 20), ("20 to 50 mm", 20, 50), ("50 to 100 mm", 50, 100), ("over 100 mm", 100, 1e9)):
    line(name, held & (err >= lo) & (err < hi))
line("all", held)
print("objects on the table (every 12th frame)")
line("all", ~held)
