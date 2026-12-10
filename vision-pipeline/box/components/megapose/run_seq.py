"""MegaPose (through HappyPose) on sequence folders (DexYCB or OakInk2 layout): one estimate per object per frame, no tracking.

    HAPPYPOSE_DATA_DIR=$XRAY_FS/weights/megapose ~/xray/envs/megapose/bin/python box/components/megapose/run_seq.py \
        <video folders under scratch/dexycb_obj> --meshes ~/xray/scratch/dexycb_meshes [--model megapose-1.0-RGB-multi-hypothesis]
        [--only_grasped] [--max_frames N] [--stride N] [--debug <folder>]

Frames come from frames_dir.txt (color_%06d.jpg) or, without it, video/extracted_images/%04d.jpg.
Meshes are <meshes>/<object id>/*.obj or *.ply in metres.

Each object's box is the box around its SAM 2 mask (obj_masks_sam2.npz) on that frame, when the mask
has at least 300 pixels; no box, no estimate. Models with "icp" or "RGBD" in the name read the
sensor depth. Meshes are in metres.
Writes <video folder>/obj_pose_megapose_<tag>.npz in the layout of run_pose.py's files:
T_cam_obj (N, T, 4, 4) NaN where none, vis_px (N, T) true visible pixels (copied from the
FoundationPose file so the scorer picks the same frames), registered (N, T), obj_ids, seconds.
"""
import argparse, os, time
from pathlib import Path
import cv2, numpy as np, torch

from happypose.toolbox.datasets.object_dataset import RigidObject, RigidObjectDataset
from happypose.toolbox.datasets.scene_dataset import ObjectData
from happypose.toolbox.inference.types import ObservationTensor
from happypose.toolbox.inference.utils import make_detections_from_object_data
from happypose.toolbox.utils.load_model import NAMED_MODELS, load_named_model

ap = argparse.ArgumentParser()
ap.add_argument("seqs", nargs="+"); ap.add_argument("--meshes", required=True); ap.add_argument("--data", default=os.path.expanduser("~/xray/datasets"))
ap.add_argument("--model", default="megapose-1.0-RGB-multi-hypothesis"); ap.add_argument("--tag", default="")
ap.add_argument("--only_grasped", action="store_true"); ap.add_argument("--max_frames", type=int, default=0); ap.add_argument("--debug", default=""); ap.add_argument("--stride", type=int, default=1)
a = ap.parse_args()
info = NAMED_MODELS[a.model]; tag = a.tag or ("icp" if info["requires_depth"] else "rgb")
import glob
ids = sorted({str(o) for d in a.seqs for o in np.load(d.rstrip("/") + "/obj_gt.npz", allow_pickle=True)["obj_ids"]})
def mesh_of(i):          # panda3d does not read .ply: such a mesh is rewritten once as .obj (vertex colours are lost)
    f = sorted(glob.glob("%s/%s/*" % (a.meshes, i))); o = [p for p in f if p.lower().endswith(".obj")]
    if o:
        return Path(o[0])
    out = os.path.expanduser("~/xray/scratch/megapose_meshes/%s/mesh.obj" % i.replace("@", "_"))
    if not os.path.exists(out):
        import trimesh
        os.makedirs(os.path.dirname(out), exist_ok=True); m = trimesh.load([p for p in f if p.lower().endswith(".ply")][0], process=False)
        trimesh.Trimesh(m.vertices, m.faces, process=False).export(out)
    return Path(out)
ds = RigidObjectDataset([RigidObject(label=i, mesh_path=mesh_of(i), mesh_units="m") for i in ids])
est = load_named_model(a.model, ds).cuda()
for d in a.seqs:
    d = d.rstrip("/"); out = "%s/obj_pose_megapose_%s.npz" % (d, tag)
    if os.path.exists(out) and not a.debug:
        continue
    gt, og = np.load(d + "/gt.npz"), np.load(d + "/obj_gt.npz", allow_pickle=True); masks = np.load(d + "/obj_masks_sam2.npz")["masks"]
    ref = [f for f in ("obj_pose_fp_sensor.npz", "obj_pose_fp_true.npz") if os.path.exists(d + "/" + f)]; vis_px = np.load(d + "/" + ref[0])["vis_px"] if ref else masks.sum((2, 3))
    dex = os.path.exists(d + "/frames_dir.txt")
    src = open(d + "/frames_dir.txt").read().strip().replace("/data/", a.data.rstrip("/") + "/", 1) if dex else d + "/video/extracted_images"
    N, T = masks.shape[:2]; T = min(T, a.max_frames) if a.max_frames else T; K = gt["cam_K"][0].astype(np.float64)
    P = np.full((N, masks.shape[1], 4, 4), np.nan); reg = np.zeros((N, masks.shape[1]), bool); t0 = time.time(); n_est = 0
    Tgt = og["obj_T_world"] if dex else np.einsum("tij,otjk->otik", gt["cam_T_cam_world"], og["obj_T_world"])   # truth in the camera, for the printout only
    want = [i for i, o in enumerate(og["obj_ids"]) if not a.only_grasped or str(o) == str(gt["grasped"])]
    for t in range(0, T, a.stride):
        rgb = cv2.cvtColor(cv2.imread(("%s/color_%06d.jpg" if dex else "%s/%04d.jpg") % (src, t)), cv2.COLOR_BGR2RGB)
        K = gt["cam_K"][min(t, len(gt["cam_K"]) - 1)].astype(np.float64)
        depth = cv2.imread("%s/aligned_depth_to_color_%06d.png" % (src, t), cv2.IMREAD_UNCHANGED).astype(np.float32) / 1000.0 if info["requires_depth"] else None
        dets, who = [], []
        for i in want:
            m = masks[i, t]
            if m.sum() < 300:
                continue
            ys, xs = np.where(m); dets.append(ObjectData(label=str(og["obj_ids"][i]), bbox_modal=np.array([xs.min(), ys.min(), xs.max(), ys.max()], dtype=np.float32))); who.append(i)
        if not dets:
            continue
        obs = ObservationTensor.from_numpy(rgb, depth, K).cuda()
        res, _ = est.run_inference_pipeline(obs, detections=make_detections_from_object_data(dets).cuda(), **info["inference_parameters"])
        poses = res.poses.cpu().numpy(); labels = list(res.infos["label"]); inst = list(res.infos["instance_id"]) if "instance_id" in res.infos else list(range(len(labels)))
        for k, j in enumerate(inst):
            P[who[int(j)], t] = poses[k]; reg[who[int(j)], t] = True; n_est += 1
        if a.debug:
            print("frame %d: %d objects, %.1f s so far" % (t, len(who), time.time() - t0), flush=True)
        if a.debug and (t // a.stride) % 3 == 0:          # the estimate's mesh points drawn over the frame, to check units and the camera convention
            os.makedirs(a.debug, exist_ok=True); img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            for i in who:
                if np.isfinite(P[i, t]).all():
                    for Tm, col in ((P[i, t], (0, 255, 0)), (og["obj_T_world"][i, t], (0, 0, 255))):
                        if np.isfinite(Tm).all():
                            pc = og["obj_points"][i][::10] @ Tm[:3, :3].T + Tm[:3, 3]; uv = (pc @ K.T); uv = (uv[:, :2] / uv[:, 2:]).astype(int)
                            for u, v in uv:
                                cv2.circle(img, (int(u), int(v)), 1, col, -1)
            cv2.imwrite("%s/%s_%03d.jpg" % (a.debug, os.path.basename(d)[-30:], t), img)
    sec = time.time() - t0
    c = [np.nanmedian(1000 * np.linalg.norm(P[i, :T, :3, 3] - Tgt[i, :T, :3, 3], axis=1)) for i in want]
    if not a.debug:
        np.savez_compressed(out, T_cam_obj=P, vis_px=vis_px, registered=reg, obj_ids=og["obj_ids"], seconds=sec, model=a.model)
    print("%s: %d estimates in %.0f s (%.2f s each), origin error median per object mm %s, peak GPU %.1f GB" % (
        os.path.basename(d), n_est, sec, sec / max(n_est, 1), [int(x) if np.isfinite(x) else -1 for x in c], torch.cuda.max_memory_allocated() / 1e9), flush=True)
