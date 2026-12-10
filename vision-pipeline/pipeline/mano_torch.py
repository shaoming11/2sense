"""The MANO hand model in plain PyTorch, differentiable, with no chumpy or smplx.

Why not smplx: the MANO pickles hold chumpy objects, and chumpy does not install on
current Python. Here the pickles are read with a stub in place of chumpy, and the
model (shape blend, pose blend, linear blend skinning) is ~60 lines.

It has to reproduce what each candidate's own MANO call produced. `check_clip`
tests that against the joints stored in a clip; stage 6 refuses to run if it fails.

Conventions (same as smplx MANOLayer / MANO with use_pca=False):
  * global_orient (.., 3) and hand_pose (.., 45) are axis-angle.
  * The hand rotates about its wrist joint, then transl is added.
  * 21 joints in the clip order: wrist, then thumb, index, middle, ring, pinky,
    each as 3 joints + tip. Tips are mesh vertices (TIP_VERTS).
  * flat_hand_mean=False adds MANO's mean pose to hand_pose; True does not.
  * left_shape_fix flips the sign of the first shape direction on the left hand,
    as HaWoR does. It corrects a known error in MANO_LEFT.pkl.
"""
import os
import pickle

import numpy as np
import torch

TIP_VERTS = [744, 320, 443, 554, 671]                    # thumb, index, middle, ring, pinky
# MANO's 16 joints + 5 tips -> clip order
JOINT_MAP = [0, 13, 14, 15, 16, 1, 2, 3, 17, 4, 5, 6, 18, 10, 11, 12, 19, 7, 8, 9, 20]


class _Stub:
    def __init__(self, *a, **k):
        pass

    def __setstate__(self, state):
        self.__dict__.update(state)


class _Unpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module.startswith("chumpy"):
            return _Stub
        return super().find_class(module, name)


def _arr(x):
    if isinstance(x, _Stub):
        d = x.__dict__
        if "x" in d:                                  # a chumpy leaf
            return np.asarray(d["x"], dtype=np.float64)
        # a chumpy Select: the first 10 of 20 shape directions, picked by flat index
        return _arr(d["a"]).ravel()[np.asarray(d["idxs"])].reshape(d["preferred_shape"])
    if hasattr(x, "toarray"):
        x = x.toarray()
    return np.asarray(x, dtype=np.float64)


def rodrigues(aa):
    """axis-angle (.., 3) -> rotation matrices (.., 3, 3). Safe at zero."""
    theta = torch.sqrt((aa * aa).sum(-1, keepdim=True) + 1e-12)
    k = aa / theta
    kx, ky, kz = k.unbind(-1)
    zero = torch.zeros_like(kx)
    K = torch.stack([zero, -kz, ky, kz, zero, -kx, -ky, kx, zero], -1).reshape(aa.shape[:-1] + (3, 3))
    s, c = torch.sin(theta)[..., None], torch.cos(theta)[..., None]
    eye = torch.eye(3, dtype=aa.dtype, device=aa.device).expand(K.shape)
    return eye + s * K + (1 - c) * (K @ K)


class Mano(torch.nn.Module):
    def __init__(self, pkl_path, flat_hand_mean=True, left_shape_fix=False, dtype=torch.float64):
        super().__init__()
        with open(pkl_path, "rb") as f:
            d = _Unpickler(f, encoding="latin1").load()
        shapedirs = _arr(d["shapedirs"]).copy()
        if left_shape_fix:
            shapedirs[:, 0, :] *= -1
        buf = lambda name, v: self.register_buffer(name, torch.as_tensor(v, dtype=dtype))  # noqa: E731
        buf("v_template", _arr(d["v_template"]))
        buf("shapedirs", shapedirs)                                   # (778, 3, 10)
        buf("posedirs", _arr(d["posedirs"]).reshape(-1, 135))         # (778*3, 135)
        buf("J_regressor", _arr(d["J_regressor"]))                    # (16, 778)
        buf("weights", _arr(d["weights"]))                            # (778, 16)
        buf("hands_mean", np.zeros(45) if flat_hand_mean else _arr(d["hands_mean"]))
        self.parents = np.asarray(d["kintree_table"])[0].astype(np.int64).tolist()
        self.faces = np.asarray(d["f"]).astype(np.int64)

    def forward(self, global_orient, hand_pose, betas, transl, joints_only=False):
        """(N,3), (N,45), (N,10), (N,3) -> vertices (N,778,3), joints (N,21,3).

        joints_only=True skins only the 5 fingertip vertices and returns (None, joints):
        the same joints, much cheaper, for use inside an optimiser.
        """
        N = global_orient.shape[0]
        pose = torch.cat([global_orient, hand_pose + self.hands_mean], dim=1).reshape(N, 16, 3)
        R = rodrigues(pose)                                           # (N,16,3,3)
        v = self.v_template + torch.einsum("vcb,nb->nvc", self.shapedirs, betas)
        J = torch.einsum("jv,nvc->njc", self.J_regressor, v)          # (N,16,3)
        eye = torch.eye(3, dtype=R.dtype, device=R.device)
        v = v + (self.posedirs @ (R[:, 1:] - eye).reshape(N, 135).T).T.reshape(N, -1, 3)
        # forward kinematics
        G_R, G_t = [R[:, 0]], [J[:, 0]]
        for j in range(1, 16):
            p = self.parents[j]
            G_R.append(G_R[p] @ R[:, j])
            G_t.append(G_t[p] + (G_R[p] @ (J[:, j] - J[:, p])[..., None])[..., 0])
        G_R, G_t = torch.stack(G_R, 1), torch.stack(G_t, 1)           # (N,16,3,3), (N,16,3)
        A_t = G_t - (G_R @ J[..., None])[..., 0]                      # remove rest joint positions
        weights = self.weights
        if joints_only:
            weights, v = weights[TIP_VERTS], v[:, TIP_VERTS]
        T_R = torch.einsum("vj,njab->nvab", weights, G_R)
        T_t = torch.einsum("vj,nja->nva", weights, A_t)
        verts = (T_R @ v[..., None])[..., 0] + T_t + transl[:, None]
        joints16 = G_t + transl[:, None]
        tips = verts if joints_only else verts[:, TIP_VERTS]
        joints = torch.cat([joints16, tips], dim=1)[:, JOINT_MAP]
        return (None if joints_only else verts), joints


def find_pkl(mano_dir, side):
    name = "MANO_%s.pkl" % side.upper()
    for sub in ("", "models", os.path.join("mano_v1_2", "models")):
        p = os.path.join(mano_dir, sub, name)
        if os.path.exists(p):
            return p
    raise FileNotFoundError("%s not found under %s" % (name, mano_dir))


def convention_for(meta):
    """Which MANO convention a clip's hand parameters use, from its metadata.

    Both candidates so far (HaWoR, MINT) pass poses with no mean added and flip the
    left hand's first shape direction; check_clip confirmed each to 0.0001 mm.
    """
    note = meta.get("mano", "")
    if "HaWoR" in note or "MINT" in note:
        return {"flat_hand_mean": True, "left_shape_fix": True}
    raise ValueError("unknown MANO convention: %r" % note)


def load_pair(mano_dir, flat_hand_mean, left_shape_fix):
    """[left, right] models."""
    return [Mano(find_pkl(mano_dir, "left"), flat_hand_mean, left_shape_fix),
            Mano(find_pkl(mano_dir, "right"), flat_hand_mean, False)]


def check_clip(models, arrays, max_frames=400):
    """Largest distance (mm) between this model's joints and the clip's stored joints."""
    worst = 0.0
    for h in (0, 1):
        ok = np.where(np.isfinite(arrays["hand_joints"][h]).all(axis=(1, 2)))[0][:max_frames]
        if len(ok) == 0:
            continue
        t = lambda k: torch.as_tensor(arrays[k][h][ok], dtype=torch.float64)  # noqa: E731
        with torch.no_grad():
            _, j = models[h](t("hand_global_orient"), t("hand_pose"), t("hand_betas"), t("hand_transl"))
        worst = max(worst, float((j.numpy() - arrays["hand_joints"][h][ok]).__abs__().max() * 1000))
    return worst
