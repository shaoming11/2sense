"""Training data for the stage 5.6 motion prior from every ARCTIC sequence with released ground truth.

    ~/xray/envs/sam2/bin/python box/datasets/arctic/make_prior_data.py --data ~/xray/datasets/arctic/data \
        --mano ~/xray/fs/licensed/mano_v1_2 --pipeline ~/xray/pipeline --out ~/xray/scratch/prior_data/arctic

No images are read. Per sequence <out>/<subject>__<sequence>.npz, every frame at 30 fps:
  cam_T_cam_world (T, 4, 4)  the head camera (world to camera)
  cam_K (3, 3), image_size (w, h)  the head camera at the scale our clips use (0.3 of the raw image)
  hand_joints_world (2, T, 21, 3)  left, right; clip joint order
  obj_T_world (2, T, 4, 4)   bottom part and top part of the object
  up_axis (3,)
Conventions are those of make_gt.py and make_obj_gt.py in this folder.
"""
import argparse, glob, json, os, sys
import numpy as np, torch
from scipy.spatial.transform import Rotation

ap = argparse.ArgumentParser()
for k in ("data", "mano", "pipeline", "out"):
    ap.add_argument("--" + k, required=True)
a = ap.parse_args(); sys.path.insert(0, os.path.expanduser(a.pipeline))
import mano_torch  # noqa: E402
D = os.path.expanduser(a.data); out = os.path.expanduser(a.out); os.makedirs(out, exist_ok=True)
hands = [mano_torch.Mano(mano_torch.find_pkl(os.path.expanduser(a.mano), s), flat_hand_mean=False, left_shape_fix=False) for s in ("left", "right")]
for f in sorted(glob.glob(D + "/raw_seqs/*/*.egocam.dist.npy")):
    sid, seq = f.split("/")[-2], os.path.basename(f).split(".")[0]; dst = "%s/%s__%s.npz" % (out, sid, seq)
    if os.path.exists(dst):
        continue
    ego = np.load(f, allow_pickle=True).item(); mano = np.load(f.replace(".egocam.dist", ".mano"), allow_pickle=True).item()
    o = np.load(f.replace(".egocam.dist", ".object"), allow_pickle=True); N = min(len(ego["R_k_cam_np"]), len(o))
    K = np.array(ego["intrinsics"], dtype=np.float64) * 0.3; K[2, 2] = 1
    T = np.tile(np.eye(4), (N, 1, 1)); T[:, :3, :3] = np.array(ego["R_k_cam_np"])[:N]; T[:, :3, 3] = np.array(ego["T_k_cam_np"])[:N].reshape(-1, 3)
    J = np.zeros((2, N, 21, 3))
    for h, side in enumerate(("left", "right")):
        m = mano[side]; t = lambda k: torch.as_tensor(np.array(m[k])[:N], dtype=torch.float64)  # noqa: E731
        with torch.no_grad():
            J[h] = hands[h](t("rot"), t("pose"), torch.as_tensor(np.array(m["shape"]), dtype=torch.float64).expand(N, 10), t("trans"), joints_only=True)[1].numpy()
    Rg = Rotation.from_rotvec(o[:N, 1:4]).as_matrix(); Ra = Rotation.from_rotvec(o[:N, :1] * np.array([[0, 0, -1.0]])).as_matrix()
    To = np.tile(np.eye(4), (2, N, 1, 1)); To[0, :, :3, :3], To[1, :, :3, :3] = Rg, Rg @ Ra; To[:, :, :3, 3] = o[None, :N, 4:7] / 1000.0
    np.savez_compressed(dst, cam_T_cam_world=T.astype(np.float32), cam_K=K, image_size=np.array([round(2 * K[0, 2]), round(2 * K[1, 2])]),
                        hand_joints_world=J.astype(np.float32), obj_T_world=To.astype(np.float32), up_axis=np.array([0, 0, 1.0]), fps=30.0)
    print("%s__%s: %d frames" % (sid, seq, N), flush=True)
