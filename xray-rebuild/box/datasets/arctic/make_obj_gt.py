"""Object ground truth for the ARCTIC sequences, in the layout of the OakInk2 one.

Run in the FoundationPose container (it has trimesh):

    python /xray/box/datasets/arctic/make_obj_gt.py --data /data/arctic/data --work /work/arctic --meshes /work/arctic_meshes

ARCTIC objects are hinged: a bottom part and a top part that turns about the object's z axis.
A rigid 6D pose applies to each part, not to the object, so each part is its own entry
("box_bottom", "box_top"). Facts read from ARCTIC's repo (commit 49f3eb4), common/object_tensors.py
and src/arctic/preprocess_dataset.py:
  * <seq>.object.npy is (frames, 7): hinge angle (rad), rotation (axis-angle), translation (mm).
  * world point = R(rotation) @ p + translation for the bottom; the top is first turned by
    `angle` about (0, 0, -1).
  * Templates are in millimetres. parts.json marks each vertex of mesh.obj: 0 is the top (the part
    that turns), 1 the bottom. ARCTIC's code adds 1 and then takes `parts_ids == 1` as the top, so
    it is the ZERO entries that turn. Reading 1 as top swings the wrong half; a box or a notebook
    still looks right that way, a microwave does not (its body swings and the door stays).
Meshes: mesh_tex.obj (textured) is split by giving each of its vertices the part of the nearest
mesh.obj vertex, and written in METRES to <meshes>/<object>_<part>/mesh.obj. Faces that straddle
the two parts are dropped.

Writes <work>/<seq>/obj_gt.npz: obj_ids (2,), obj_T_world (2,T,4,4), obj_points (2,1500,3).
"""
import argparse, glob, json, os
import numpy as np, trimesh
from PIL import Image
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

ap = argparse.ArgumentParser()
for k in ("data", "work", "meshes"):
    ap.add_argument("--" + k, required=True)
a = ap.parse_args()


def part_meshes(name):
    out = {}
    src = "%s/meta/object_vtemplates/%s" % (a.data, name)
    if not all(os.path.exists("%s/%s_%s/mesh.obj" % (a.meshes, name, p)) for p in ("bottom", "top")):
        tex = trimesh.load(src + "/mesh_tex.obj", process=False, force="mesh")
        # trimesh 4.2 does not pick the image up from material.mtl here (it leaves a 2x2 blank), so set it
        tex.visual.material.image = Image.open(src + "/material.jpg").convert("RGB")
        base = trimesh.load(src + "/mesh.obj", process=False, force="mesh")
        parts = np.array(json.load(open(src + "/parts.json")), dtype=int)
        assert len(parts) == len(base.vertices)
        lab = parts[cKDTree(np.asarray(base.vertices)).query(np.asarray(tex.vertices))[1]]
        fl = lab[tex.faces]
        for p, v in (("bottom", 1), ("top", 0)):
            m = tex.submesh([np.where((fl == v).all(1))[0]], append=True)
            m.apply_scale(0.001)
            os.makedirs("%s/%s_%s" % (a.meshes, name, p), exist_ok=True)
            m.export("%s/%s_%s/mesh.obj" % (a.meshes, name, p))
    for p in ("bottom", "top"):
        out[p] = trimesh.load("%s/%s_%s/mesh.obj" % (a.meshes, name, p), process=False, force="mesh")
    return out


for gt_path in sorted(glob.glob(os.path.join(a.work, "*", "gt.npz"))):
    d = os.path.dirname(gt_path)
    gt = np.load(gt_path)
    sid, seq = str(gt["sequence"]).split("/")
    name = seq.split("_")[0]
    o = np.load("%s/raw_seqs/%s/%s.object.npy" % (a.data, sid, seq), allow_pickle=True)[gt["frame_ids"]]
    Rg = Rotation.from_rotvec(o[:, 1:4]).as_matrix()
    Ra = Rotation.from_rotvec(o[:, :1] * np.array([[0, 0, -1.0]])).as_matrix()
    T = np.tile(np.eye(4), (2, len(o), 1, 1))
    T[0, :, :3, :3], T[1, :, :3, :3] = Rg, Rg @ Ra
    T[:, :, :3, 3] = o[None, :, 4:7] / 1000.0
    m = part_meshes(name)
    pts = np.array([np.asarray(m[p].sample(1500), dtype=np.float32) for p in ("bottom", "top")])
    np.savez_compressed(d + "/obj_gt.npz", obj_ids=np.array([name + "_bottom", name + "_top"]), obj_T_world=T, obj_points=pts)
    cam = np.einsum("tij,ntj->nti", gt["cam_T_cam_world"][:, :3, :3], T[:, :, :3, 3]) + gt["cam_T_cam_world"][None, :, :3, 3]
    print("%s: hinge %.0f to %.0f deg, part sizes %s m, depth from camera median %.2f m, textured %s" % (
        os.path.basename(d), np.degrees(o[:, 0].min()), np.degrees(o[:, 0].max()),
        [round(float(np.ptp(p, axis=0).max()), 2) for p in pts], np.median(cam[..., 2]),
        isinstance(m["top"].visual, trimesh.visual.texture.TextureVisuals)), flush=True)
