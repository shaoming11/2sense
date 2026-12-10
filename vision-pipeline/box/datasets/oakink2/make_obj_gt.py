"""Object ground truth for OakInk2 sequences: each object's pose per video frame and points on its surface.

Run in the HaWoR container:

    python /xray/box/datasets/oakink2/make_obj_gt.py --root /data/oakink2 --work /work/oakink2

For every <work>/<short name>/gt.npz it writes obj_gt.npz beside it, on the same frames:
    obj_ids            (N,)             the dataset's object ids
    obj_T_world        (N, T, 4, 4)     object-to-world, NaN where the frame has no pose
    obj_points         (N, 1500, 3)     points sampled on the scan's surface, object frame, metres

Poses are the annotation's `obj_transf[object][frame id]`, used as the dataset viewer uses them
(seg_3d.py: cam_extr @ obj_transf). Meshes are object_raw/align_ds/<id>/*.ply or *.obj.
"""
import argparse, glob, os, pickle
import numpy as np, trimesh

ap = argparse.ArgumentParser()
ap.add_argument("--root", required=True); ap.add_argument("--work", required=True)
a = ap.parse_args()
mesh_root = glob.glob(os.path.join(a.root, "*object_raw*", "**", "align_ds"), recursive=True)[0]
for gt_path in sorted(glob.glob(os.path.join(a.work, "*", "gt.npz"))):
    d = os.path.dirname(gt_path)
    if os.path.exists(d + "/obj_gt.npz"):
        continue
    gt = np.load(gt_path)
    tag = os.path.basename(d).split("_")[-1]
    pkl = [p for p in glob.glob(os.path.join(a.root, "anno_preview", "*.pkl")) if "seq__" + tag in p][0]
    with open(pkl, "rb") as f:
        anno = pickle.load(f)
    ids, Ts, pts = [], [], []
    for oid in anno["obj_list"]:
        files = [p for p in glob.glob(os.path.join(mesh_root, oid, "*")) if p.lower().endswith((".ply", ".obj"))]
        if not files:
            print("  no mesh for", oid); continue
        mesh = trimesh.load(files[0], process=False, force="mesh")
        p = mesh.sample(1500) if len(mesh.faces) else np.asarray(mesh.vertices)[np.random.default_rng(0).integers(0, len(mesh.vertices), 1500)]
        T = np.full((len(gt["frame_ids"]), 4, 4), np.nan)
        for i, fid in enumerate(gt["frame_ids"]):
            if int(fid) in anno["obj_transf"][oid]:
                T[i] = anno["obj_transf"][oid][int(fid)]
        ids.append(oid); Ts.append(T); pts.append(np.asarray(p, dtype=np.float32))
    np.savez_compressed(d + "/obj_gt.npz", obj_ids=np.array(ids), obj_T_world=np.array(Ts), obj_points=np.array(pts))
    ext = [float(np.ptp(p, axis=0).max()) for p in pts]
    print("%s: %d objects, size %.2f to %.2f m, poses on %.0f%% of frames" % (
        os.path.basename(d), len(ids), min(ext), max(ext), 100 * np.isfinite(np.array(Ts)).all(axis=(2, 3)).mean()), flush=True)
