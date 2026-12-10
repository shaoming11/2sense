"""Object-pose inputs for DexYCB videos, in the layout run_pose.py and eval_obj_pose.py read.

Run in the FoundationPose container (it has trimesh and yaml):

    python /xray/box/datasets/dexycb/make_obj_gt.py --root /data/dexycb --work /work/dexycb_obj \
        --meshes /work/dexycb_meshes --subjects 3,4

One folder per video (a sequence seen by one camera): <work>/<subject>__<sequence>__<serial>/ with
    gt.npz          frame_ids, cam_K (T,3,3) that camera's colour intrinsics, cam_T_cam_world (T,4,4)
                    identity (the "world" here is the camera: the cameras do not move),
                    hand_joints_world (2,T,21,3), NaN where there is no hand label
    obj_gt.npz      obj_ids (N,) YCB model names, obj_T_world (N,T,4,4), obj_points (N,1500,3),
                    seg_ids (N,) the value each object has in the label image `seg`
    frames_dir.txt  the folder with color_*.jpg and aligned_depth_to_color_*.png

Facts read from the DexYCB toolkit (dex_ycb.py) and checked on the files:
  * labels_%06d.npz holds pose_y (objects,3,4): each object's pose in that camera's colour frame,
    in the order of meta.yml's ycb_ids; joint_3d (1,21,3) in the same frame, all -1 when unlabelled.
  * ycb id k is the k-th model folder in sorted order (1 = 002_master_chef_can).
  * The depth image is aligned to the colour image, so the colour intrinsics apply to both.
Sequences: the s0 test rule (every fifth sequence of a subject, index % 5 == 4), all 8 cameras.

Meshes: models/<name>/textured_simple.obj with its .mtl and texture, copied to <meshes>/<name>/
so that the folder holds exactly one .obj (run_pose.py takes the first).
"""
import argparse, os, shutil
import numpy as np, trimesh, yaml

SUBJECTS = ['20200709-subject-01', '20200813-subject-02', '20200820-subject-03', '20200903-subject-04',
            '20200908-subject-05', '20200918-subject-06', '20200928-subject-07', '20201002-subject-08',
            '20201015-subject-09', '20201022-subject-10']

ap = argparse.ArgumentParser()
for k in ("root", "work", "meshes", "subjects"):
    ap.add_argument("--" + k, required=True)
a = ap.parse_args()

names = sorted(os.listdir(a.root + "/models"))
assert len(names) == 21, names
points = {}
for n in names:
    dst = "%s/%s" % (a.meshes, n)
    if not os.path.exists(dst + "/textured_simple.obj"):
        os.makedirs(dst, exist_ok=True)
        for f in ("textured_simple.obj", "textured_simple.obj.mtl", "texture_map.png"):
            shutil.copy("%s/models/%s/%s" % (a.root, n, f), dst)
    m = trimesh.load(dst + "/textured_simple.obj", process=False, force="mesh")
    v = np.asarray(m.vertices)
    points[n] = v[np.random.default_rng(0).choice(len(v), 1500, replace=len(v) < 1500)].astype(np.float32)

made = 0
for si in sorted(int(x) - 1 for x in a.subjects.split(",")):
    subj = SUBJECTS[si]
    seqs = sorted(os.listdir(os.path.join(a.root, subj)))
    assert len(seqs) == 100, (subj, len(seqs))
    for q in [s for i, s in enumerate(seqs) if i % 5 == 4]:
        meta = yaml.safe_load(open(os.path.join(a.root, subj, q, "meta.yml")))
        T, ids = meta["num_frames"], [names[k - 1] for k in meta["ycb_ids"]]
        side = 1 if meta["mano_sides"][0] == "right" else 0
        for serial in meta["serials"]:
            src = os.path.join(a.root, subj, q, serial)
            text = open("%s/calibration/intrinsics/%s_640x480.yml" % (a.root, serial)).read()
            c = yaml.safe_load(text.replace("!!python/tuple", ""))["color"]
            K = np.array([[c["fx"], 0, c["ppx"]], [0, c["fy"], c["ppy"]], [0, 0, 1.0]])
            obj = np.tile(np.eye(4), (len(ids), T, 1, 1)); hands = np.full((2, T, 21, 3), np.nan)
            for t in range(T):
                with np.load("%s/labels_%06d.npz" % (src, t)) as lab:
                    py = lab["pose_y"]
                    assert py.shape == (len(ids), 3, 4), py.shape
                    obj[:, t, :3] = py
                    obj[np.abs(py).sum((1, 2)) == 0, t] = np.nan        # an all-zero pose is "no label"
                    j = lab["joint_3d"].reshape(21, 3)
                    if not np.all(j == -1):
                        hands[side, t] = j
            d = "%s/%s__%s__%s" % (a.work, subj, q, serial)
            os.makedirs(d, exist_ok=True)
            np.savez_compressed(d + "/gt.npz", frame_ids=np.arange(T), cam_K=np.tile(K, (T, 1, 1)),
                                cam_T_cam_world=np.tile(np.eye(4), (T, 1, 1)), hand_joints_world=hands,
                                grasped=ids[meta["ycb_grasp_ind"]])
            np.savez_compressed(d + "/obj_gt.npz", obj_ids=np.array(ids), obj_T_world=obj, seg_ids=np.array(meta["ycb_ids"]),
                                obj_points=np.stack([points[n] for n in ids]))
            open(d + "/frames_dir.txt", "w").write(src + "\n")
            made += 1
    print(subj, "videos so far", made, flush=True)
print("wrote", made, "video folders under", a.work)
