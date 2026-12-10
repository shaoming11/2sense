"""MegaPose (through HappyPose) on any clip: one colour-only estimate per object per frame. PROPOSED.

    HAPPYPOSE_DATA_DIR=$XRAY_FS/weights/megapose ~/xray/envs/megapose/bin/python box/components/megapose/run_clip.py \
        --frames <folder of numbered .jpg frames> --K fx fy cx cy --objects objects.json \
        --masks obj_masks_sam2.npz --out obj_pose_megapose_rgb.npz [--model megapose-1.0-RGB-multi-hypothesis]

The no-ground-truth twin of run_dexycb.py: the same per-frame loop (box = the box around the object's
SAM 2 mask when it has at least 300 pixels; no box, no estimate; no tracking), but the camera, the
meshes and the object list come from the run's inputs instead of gt.npz and obj_gt.npz.
objects.json entries need "id", "mesh" (a mesh file HappyPose can read) and "mesh_units" ("m" or "mm").
Spec row 4.3 (meshes from the video) is not built, so meshes are given.

Output, in run_pose.py's layout: T_cam_obj (N, T, 4, 4) NaN where none, registered (N, T), vis_px (N, T)
mask pixels, obj_ids, seconds, model.
"""
import argparse
import json
import os
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from happypose.toolbox.datasets.object_dataset import RigidObject, RigidObjectDataset
from happypose.toolbox.datasets.scene_dataset import ObjectData
from happypose.toolbox.inference.types import ObservationTensor
from happypose.toolbox.inference.utils import make_detections_from_object_data
from happypose.toolbox.utils.load_model import NAMED_MODELS, load_named_model

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True)
ap.add_argument("--K", nargs=4, type=float, required=True, metavar=("fx", "fy", "cx", "cy"))
ap.add_argument("--objects", required=True)
ap.add_argument("--masks", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--model", default="megapose-1.0-RGB-multi-hypothesis")
ap.add_argument("--min_px", type=int, default=300)
ap.add_argument("--max_frames", type=int, default=0)
ap.add_argument("--track", type=int, default=0, help="N > 0: the full search (coarse model, 5 starts) only on every Nth estimated frame; in between each "
                "object's last pose is refined (2 refiner passes). 0: the full search on every estimated frame")
ap.add_argument("--stride", type=int, default=1, help="estimate on every Nth frame; the others hold no pose (stage 6.6 fills between them)")
a = ap.parse_args()

info = NAMED_MODELS[a.model]
if info["requires_depth"]:
    raise SystemExit("%s needs depth; the rig has no depth sensor (spec, 4 Dec)" % a.model)
objs = json.load(open(a.objects))
if not objs:                                                # a clip with nothing rigid to pose (a towel): an empty file, so the later steps run
    import numpy as _np
    _m = _np.load(a.masks)["masks"]; _T = _m.shape[1] if _m.ndim == 4 else 0
    _np.savez_compressed(a.out, T_cam_obj=_np.zeros((0, _T, 4, 4)), registered=_np.zeros((0, _T), bool), vis_px=_np.zeros((0, _T)), obj_ids=_np.array([], dtype=str), seconds=0.0, model="none: no objects")
    print("no objects: wrote an empty %s" % a.out, flush=True); os._exit(0)
objs = objs["objects"] if isinstance(objs, dict) else objs
labels = [str(o.get("id", i)) for i, o in enumerate(objs)]
ds = RigidObjectDataset([RigidObject(label=labels[i], mesh_path=Path(os.path.abspath(o["mesh"])), mesh_units=o.get("mesh_units", "m"))
                         for i, o in enumerate(objs)])
import atexit, threading


def _quit(code):
    """Leave now, taking the renderer's worker processes along. They do not stop on their own, and os._exit alone leaves
    them running with their GPU memory: on the 9 Dec full run 20 of them still held 25 GB an hour later and the action
    step's model did not fit. Every process below this one is stopped first."""
    import signal
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open("/proc/%s/stat" % d) as f:
                    kids.setdefault(int(f.read().rsplit(")", 1)[1].split()[1]), []).append(int(d))
            except (OSError, ValueError, IndexError):
                pass
    todo, below = [os.getpid()], []
    while todo:
        c = kids.get(todo.pop(), []); below += c; todo += c
    for q in below:
        try:
            os.kill(q, signal.SIGKILL)
        except OSError:
            pass
    os._exit(code)


threading.excepthook = lambda *x: _quit(1)
_orig_hook = __import__("sys").excepthook
def _die(*x):
    _orig_hook(*x); _quit(1)
__import__("sys").excepthook = _die
est = load_named_model(a.model, ds).cuda()
masks = np.load(a.masks)["masks"]
names = sorted(f for f in os.listdir(a.frames) if f.lower().endswith((".jpg", ".jpeg")))
N, T = masks.shape[:2]
T = min(T, len(names), a.max_frames or T)
fx, fy, cx, cy = a.K
K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
P = np.full((N, masks.shape[1], 4, 4), np.nan)
reg = np.zeros((N, masks.shape[1]), bool)
t0 = time.time()
n_est = 0
n_frames = 0; prev = None; prev_who = []
for t in range(0, T, a.stride):
    dets, who = [], []
    for i in range(N):
        m = masks[i, t]
        if m.sum() < a.min_px:
            continue
        ys, xs = np.where(m)
        dets.append(ObjectData(label=labels[i], bbox_modal=np.array([xs.min(), ys.min(), xs.max(), ys.max()], dtype=np.float32)))
        who.append(i)
    if not dets:
        continue
    rgb = cv2.cvtColor(cv2.imread(os.path.join(a.frames, names[t])), cv2.COLOR_BGR2RGB)
    obs = ObservationTensor.from_numpy(rgb, None, K).cuda()
    det = make_detections_from_object_data(dets).cuda()
    full = not a.track or (n_frames % a.track == 0) or prev is None or any(i not in prev_who for i in who)
    if full:
        res, _ = est.run_inference_pipeline(obs, detections=det, **info["inference_parameters"])
    else:                                              # refine each object's last pose: same objects, in the same order as last time
        import pandas as pd
        from happypose.toolbox.utils.tensor_collection import PandasTensorCollection
        sel = [prev_who.index(i) for i in who]
        init = PandasTensorCollection(infos=pd.DataFrame(dict(label=[labels[i] for i in who], batch_im_id=0, instance_id=np.arange(len(who)))), poses=prev[sel])
        res, _ = est.run_inference_pipeline(obs, detections=det, coarse_estimates=init, n_refiner_iterations=2, n_pose_hypotheses=1)
    n_frames += 1
    poses = res.poses.cpu().numpy()
    inst = list(res.infos["instance_id"]) if "instance_id" in res.infos else list(range(len(poses)))
    for k, j in enumerate(inst):
        P[who[int(j)], t] = poses[k]
        reg[who[int(j)], t] = True
        n_est += 1
    order = [int(j) for j in inst]; prev = res.poses[np.argsort(order)] if len(order) == len(who) else None; prev_who = list(who)
sec = time.time() - t0
np.savez_compressed(a.out, T_cam_obj=P, registered=reg, vis_px=masks.sum((2, 3)), obj_ids=np.array(labels), seconds=sec, model=a.model)
print("wrote %s: %d estimates over %d frames in %.0f s (%.2f s each), peak GPU %.1f GB" % (
    a.out, n_est, T, sec, sec / max(n_est, 1), torch.cuda.max_memory_allocated() / 1e9), flush=True)
import sys
sys.stdout.flush(); _quit(0)         # the panda3d renderer workers do not stop on their own: without this the script never returns
