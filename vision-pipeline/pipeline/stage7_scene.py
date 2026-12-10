"""Stage 7: retarget a clip onto a MuJoCo human with fingers, and build its scene. PROPOSED, version 0.

    python pipeline/stage7_scene.py <run folder> --mano <MANO dir> --smplx <SMPLX_NEUTRAL.npz> [--out <run>/sim] [--video]

In (all from the run folder): clip_final_mano (cameras, MANO hands), gravity_tracks.npz (up and the table
plane), body_tied.npz (22 SMPL-order body joints), obj_points.npz with obj_pose_fit.npz (object surface
points and poses). Out, in <out>:
    scene.xml        MuJoCo model: table, floor, the human, two hands, the objects, a head camera
    assets/          object meshes (visual, and convex pieces for collision)
    reference.npz    qpos per frame (kinematic playback), head camera pose per frame, names
    report.json      the checks below
    playback.mp4     with --video: source frame | the sim through the head camera | the sim from outside

World: the clip's gravity frame (regravity_clip.frame_from_plane, the same one render_scene3d.py uses):
z up, the table top at z = 0.

Hands come first; the human follows them.
  * Each hand is its own body tree with a 6-DoF root at the MANO wrist and a ball joint at each of
    MANO's 15 joints, placed at MANO's rest joints for the clip's hand shape. Every MANO joint frame is
    aligned with the hand's own axes at rest, so the clip's axis-angle finger rotations go straight into
    the ball joints: playback reproduces MANO's joints exactly. Tips are sites at MANO's tip vertices.
    The hand is drawn as a MuJoCo skin with MANO's own skinning weights (no pose correctives).
    Collision: one capsule per finger bone, four across the palm.
  * The human is SMPL-X neutral with its 10 shape values fitted to the clip's own bone lengths, then
    each bone scaled to the clip's median length exactly. Body ball joints, a free root. Its hands are
    removed from the skin: the MANO hands are drawn instead.
  * Inverse kinematics over the whole clip at once (PyTorch): wrists onto the hand wrists (weight 1000),
    each wrist turned to carry its hand (the rest offset between SMPL-X's and MANO's hand found by
    Kabsch), head and neck onto the body solve (10, 5), the other joints onto it (1), smooth over time.
    A hand is never moved to meet an arm: where the arm cannot reach, the gap is written per frame.
Smoothing over time (Proposed, --smooth, --ik_smooth): hands (wrist, hand turn, each finger turn), body
targets and object poses go through a Whittaker smoother (penalty on second differences) with a Huber
reweighting, so a frame that jumps from its neighbours' trend is bridged instead of followed; frames seen in
the image count 10 times an infilled one. Strength 200, picked against OakInk2 truth on 3 clips: seen-hand
error falls slightly at every strength up to 500 and rises at 1,500. The IK also penalises joint and turn
accelerations (30): solving each frame alone flipped the head and elbows between equal answers.
Stance (--stance still, default; the user's rule, 7 and 9 Dec): the person stands straight and still. One pelvis
place and heading for the clip, legs, spine, neck and head at rest, no bone learnt; only the arms move:
collarbones (--collarbones move, the user, 9 Dec), shoulders, elbows, wrists. The build stops if any other joint
moves. Height: feet on the floor where stage 1.6 found one, else the head just under the head camera's highest
point. Of the body solve's joints only the elbows are targets (--body_targets elbows): its head and spine are a
leaning person's. Where the arms cannot reach a hand from there, the gap is written, the body does not lean.
The head camera still follows the real head, so its view leaves the human's own head and hair out.
Arm limits (--joint_limits on, the user, 9 Dec), built into the solve as bounded parameters and written into the
model: collarbone at most 30 deg from rest (ball joint with a range), elbow a hinge 0 to 150 deg plus a forearm
turn of at most 90 deg each way (two hinge joints with ranges), upper arm turn about itself at most 90 deg each
way; the upper arm's direction against the chest is held by a weight (45 deg across, 40 deg behind). The build
stops if a built-in limit is passed. All ranges [est].
Body boxes (body_boxes, the user, 9 Dec): one box per body part from the skin's own bounds, written into the
model (geom group 4) and used in the solve (--arm_clear): the arm's centre line and the hand stay out of them.
Playback is kinematic, so the boxes act through the solve, not through contact. The paragraphs below on the head, neck and torso
describe --stance loose and free.
The head turns with the head camera (a constant mount turn learnt per clip) and the neck turns at most
about 70 degrees against the upper spine; past that the torso turns.
Posture priors from OakInk2's body truth (Proposed): the torso faces where the head camera points (within 30 deg after
one learnt offset), the hips follow the upper spine (20 deg), each wrist stays in front of its own shoulder (true on
all 37,338 hand-frames of 24 sequences), and the person stands (knees at least 160 deg, head within 0.12 m of the
pelvis horizontally), with the body solve's legs trusted at 0.1: it guesses legs from a head camera and crouched.
The human wears plain clothes (stage7_scene.human_regions): looks only, not estimated from the video.
Objects: stage7_objects.py (box when the points lie on one, else a mesh built from the points).
Table: a slab whose top is the plane, as wide as the plane's tracked points. Floor: from
floor_below_plane_m when stage 1.6 found it, else from the feet [est].

Checks (project doc, stage 7): playback joints and fingertips against the clip's hand_joints; the human's
wrist gap to each hand; no object starting inside the table or a hand (and penetration over the clip).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np
import torch
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
import mano_torch  # noqa: E402
import stage7_objects  # noqa: E402
from regravity_clip import apply as regravity, frame_from_plane  # noqa: E402

SMPL_NAMES = ["Pelvis", "L_Hip", "R_Hip", "Spine1", "L_Knee", "R_Knee", "Spine2", "L_Ankle", "R_Ankle", "Spine3",
              "L_Foot", "R_Foot", "Neck", "L_Collar", "R_Collar", "Head", "L_Shoulder", "R_Shoulder", "L_Elbow",
              "R_Elbow", "L_Wrist", "R_Wrist"]
SMPL_PARENTS = [-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14, 16, 17, 18, 19]
WRIST = (20, 21)
ARM_JOINTS = (16, 17, 18, 19, 20, 21)                       # shoulders, elbows, wrists: all that moves when the person stands still
# capsule radius per bone, named by its child joint [est: rough adult proportions]
BONE_RADIUS = {"L_Hip": 0.07, "R_Hip": 0.07, "Spine1": 0.09, "L_Knee": 0.065, "R_Knee": 0.065, "Spine2": 0.1,
               "L_Ankle": 0.045, "R_Ankle": 0.045, "Spine3": 0.1, "L_Foot": 0.035, "R_Foot": 0.035, "Neck": 0.06,
               "L_Collar": 0.05, "R_Collar": 0.05, "Head": 0.05, "L_Shoulder": 0.05, "R_Shoulder": 0.05,
               "L_Elbow": 0.042, "R_Elbow": 0.042, "L_Wrist": 0.033, "R_Wrist": 0.033}
MANO_NAMES = ["wrist", "index1", "index2", "index3", "middle1", "middle2", "middle3", "pinky1", "pinky2", "pinky3",
              "ring1", "ring2", "ring3", "thumb1", "thumb2", "thumb3"]
TIP_PARENT = {"thumb": 15, "index": 3, "middle": 6, "ring": 12, "pinky": 9}      # MANO joint carrying each tip
TIP_ORDER = ["thumb", "index", "middle", "ring", "pinky"]                        # same order as mano_torch.TIP_VERTS
# clip HAND_JOINTS order -> (MANO joint index) or ("tip", finger)
CLIP_FROM_MANO = [0, 13, 14, 15, ("tip", "thumb"), 1, 2, 3, ("tip", "index"), 4, 5, 6, ("tip", "middle"),
                  10, 11, 12, ("tip", "ring"), 7, 8, 9, ("tip", "pinky")]
SIDES = ("L", "R")
SKIN_RGBA = "0.87 0.72 0.62 1"
# collision bits: environment 1, human body 2, hands 4, objects 8
BITS = {"env": (1, 2 | 4 | 8), "body": (2, 1), "hand": (4, 1 | 8), "obj": (8, 1 | 4 | 8)}
DENSITY = 500.0   # kg/m3, objects [est]


def f(x, n=5):
    return " ".join(("%.*g" % (n, v)) for v in np.ravel(x))


def quat_wxyz(R):
    q = Rotation.from_matrix(R).as_quat()          # xyzw
    return np.concatenate([q[..., 3:], q[..., :3]], -1)


def kabsch(Pa, Pb):
    """R with R @ a ~ b for centred-at-origin point sets a, b (N, 3)."""
    U, _, Vt = np.linalg.svd(Pa.T @ Pb)
    D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))])
    return Vt.T @ D @ U.T


def contact_attr(kind):
    t, a = BITS[kind]
    return 'contype="%d" conaffinity="%d"' % (t, a)


# ---------------------------------------------------------------- hands
def hand_rest(model, betas, scale):
    """MANO rest geometry for one shape: vertices, 16 joints, weights, faces, tip vertices."""
    with torch.no_grad():
        b = torch.as_tensor(betas, dtype=model.v_template.dtype)
        v = model.v_template + torch.einsum("vcb,b->vc", model.shapedirs, b)
        J = model.J_regressor @ v
    v, J = v.numpy() * scale, J.numpy() * scale
    return dict(v=v, J=J, W=model.weights.numpy(), F=model.faces, parents=model.parents,
                tips={k: v[i] for k, i in zip(TIP_ORDER, mano_torch.TIP_VERTS)})


def _seg_dist(p, a, b):
    ab = b - a
    t = np.clip(((p - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)


def hand_xml(side, H):
    """Body tree for one hand (root with a free joint), and its skin."""
    J, v, W, par = H["J"], H["v"], H["W"], H["parents"]
    pre = side.lower() + "h_"
    own = W.argmax(1)
    children = {j: [c for c in range(16) if par[c] == j] for j in range(16)}

    def end_of(j):                                           # where finger bone j ends
        if children[j]:
            return J[children[j][0]]
        fing = [k for k, p in TIP_PARENT.items() if p == j][0]
        return H["tips"][fing]

    out = []

    def body(j, depth):
        ind = "  " * depth
        pos = J[j] if j == 0 else J[j] - J[par[j]]
        name = pre + MANO_NAMES[j]
        if j == 0:
            out.append('%s<body name="%s" pos="%s">' % (ind, name, f(pos)))
            out.append('%s  <freejoint name="%sroot"/>' % (ind, pre))
            mcps = [1, 4, 7, 10]
            pts = v[own == 0]
            r = np.median(np.min([_seg_dist(pts, J[0], J[m]) for m in mcps], 0))
            r = float(np.clip(r, 0.006, 0.015))
            for m in mcps:
                out.append('%s  <geom name="%spalm_%s" type="capsule" fromto="0 0 0 %s" size="%.4f" %s group="3" rgba="0.8 0.6 0.5 0.4"/>'
                           % (ind, pre, MANO_NAMES[m], f(J[m] - J[0]), r * 0.85, contact_attr("hand")))
        else:
            out.append('%s<body name="%s" pos="%s">' % (ind, name, f(pos)))
            out.append('%s  <joint name="%s" type="ball"/>' % (ind, name))
            e = end_of(j)
            pts = v[own == j]
            r = float(np.clip(np.median(_seg_dist(pts, J[j], e)) if len(pts) else 0.008, 0.004, 0.012))
            out.append('%s  <geom name="%sg" type="capsule" fromto="0 0 0 %s" size="%.4f" %s group="3" rgba="0.8 0.6 0.5 0.4"/>'
                       % (ind, name, f(e - J[j]), r, contact_attr("hand")))
            for k, p in TIP_PARENT.items():
                if p == j:
                    out.append('%s  <site name="%s%s_tip" pos="%s" size="0.003"/>' % (ind, pre, k, f(H["tips"][k] - J[j])))
        for c in children[j]:
            body(c, depth + 1)
        out.append("%s</body>" % ind)

    body(0, 2)
    skin = ['<skin name="%shand" material="skin" vertex="%s" face="%s">' % (pre, f(v, 6), " ".join(map(str, H["F"].ravel())))]
    for j in range(16):
        ids = np.where(W[:, j] > 1e-4)[0]
        skin.append('  <bone body="%s" bindpos="%s" bindquat="1 0 0 0" vertid="%s" vertweight="%s"/>'
                    % (pre + MANO_NAMES[j], f(J[j], 6), " ".join(map(str, ids)), f(W[ids, j], 5)))
    skin.append("</skin>")
    return out, skin


# ---------------------------------------------------------------- human
def load_smplx(path):
    z = np.load(path, allow_pickle=True)
    return dict(vt=z["v_template"].astype(np.float64), sd=z["shapedirs"][:, :, :10].astype(np.float64),
                Jr=z["J_regressor"].astype(np.float64), W=z["weights"].astype(np.float64), F=z["f"].astype(np.int64),
                parents=z["kintree_table"][0].astype(np.int64))


def fit_shape(S, L_clip):
    """SMPL-X shape values whose rest bone lengths best match the clip's (metres).

    Only the first two (overall size and build) are fitted, held within +-2 standard deviations and pulled
    towards the average body. Fitting all ten with a weak prior drove them to 4 to 9 deviations (a pointed
    head, a sagging belly, wide hips) on all three clips. The skeleton takes the clip's bone lengths
    exactly anyway, so the shape only sets how the skin looks."""
    vt, sd, Jr = (torch.as_tensor(S[k]) for k in ("vt", "sd", "Jr"))
    Jb = lambda b: Jr[:22] @ (vt + torch.einsum("vcb,b->vc", sd, b))       # noqa: E731
    Lc = torch.as_tensor(L_clip)
    b2 = torch.zeros(2, dtype=torch.float64, requires_grad=True)
    opt = torch.optim.Adam([b2], lr=0.05)
    pad = torch.zeros(8, dtype=torch.float64)
    for _ in range(400):
        b = torch.cat([b2, pad])
        J = Jb(b)
        L = torch.stack([(J[i] - J[SMPL_PARENTS[i]]).norm() for i in range(1, 22)])
        loss = ((L - Lc) ** 2).sum() + 2e-3 * (b2 ** 2).sum()
        opt.zero_grad(); loss.backward(); opt.step()
        with torch.no_grad():
            b2.clamp_(-2.0, 2.0)
    with torch.no_grad():
        b = torch.cat([b2, pad])
        v = vt + torch.einsum("vcb,b->vc", sd, b)
        return b.detach().numpy(), v.numpy(), (Jr @ v).numpy()


def human_rest(S, L_clip, offsets=None, fitted=None):
    """Rest skeleton and skin. Bones point the way SMPL-X's do, at the clip's lengths, unless offsets
    (22, 3) are given (from solve_ik, which also learns the fixed offsets out of the pelvis and upper spine)."""
    betas, v, Jx = fitted if fitted is not None else fit_shape(S, L_clip)
    J = Jx[:22]
    Jm = np.zeros((22, 3)); Jm[0] = J[0]
    for i in range(1, 22):
        o = J[i] - J[SMPL_PARENTS[i]]
        Jm[i] = Jm[SMPL_PARENTS[i]] + (offsets[i] if offsets is not None else o / np.linalg.norm(o) * L_clip[i - 1])
    W = S["W"].copy()
    W[:, 15] += W[:, 22:25].sum(1)                                           # jaw, eyes -> head
    W[:, 20] += W[:, 25:40].sum(1); W[:, 21] += W[:, 40:55].sum(1)           # fingers -> wrists
    W = W[:, :22]
    v2 = v + W @ (Jm - J)                                                     # skin follows the rescaled bones
    keep = np.ones(len(v), bool)
    for w, e, fing in ((20, 18, slice(25, 40)), (21, 19, slice(40, 55))):     # cut the hands off at the wrist
        d = (J[w] - J[e]) / np.linalg.norm(J[w] - J[e])
        hand_w = S["W"][:, w] + S["W"][:, fing].sum(1)
        keep &= ~(((v - J[w]) @ d > 0.01) & (np.linalg.norm(v - J[w], axis=1) < 0.3) & (hand_w > 0.3))
    F = S["F"][keep[S["F"]].all(1)]
    remap = -np.ones(len(v), int); remap[keep] = np.arange(keep.sum())
    return dict(betas=betas, J=Jm, J_smplx=Jx, v=v2[keep], W=W[keep], F=remap[F], sole=float(v2[:, 1].min()),
                fitted=(betas, v, Jx), offsets=np.array([Jm[i] - Jm[SMPL_PARENTS[i]] if i else np.zeros(3) for i in range(22)]))


def human_xml(Hm, elbow_axes=None, boxes=()):
    """elbow_axes (left, right: hinge axis, forearm axis): the elbow is a hinge pair with ranges instead of a ball, and the
    collarbone's ball gets its range. boxes (body_boxes): drawn in group 4, off by default."""
    J = Hm["J"]
    kids = {j: [c for c in range(22) if SMPL_PARENTS[c] == j] for j in range(22)}
    out = []

    def body(j, depth):
        ind = "  " * depth
        pos = J[j] if j == 0 else J[j] - J[SMPL_PARENTS[j]]
        out.append('%s<body name="%s" pos="%s">' % (ind, SMPL_NAMES[j], f(pos)))
        if j == 0:
            out.append('%s  <freejoint name="human_root"/>' % ind)
        elif elbow_axes is not None and j in (18, 19):         # bend first, then the forearm's turn about itself
            kx, ax = elbow_axes[j - 18]
            out.append('%s  <joint name="%s_flex" type="hinge" axis="%s" range="0 %.4f"/>' % (ind, SMPL_NAMES[j], f(kx), ELBOW_FLEX_MAX))
            out.append('%s  <joint name="%s_twist" type="hinge" axis="%s" range="%.4f %.4f"/>' % (ind, SMPL_NAMES[j], f(ax), -ELBOW_TWIST_MAX, ELBOW_TWIST_MAX))
        elif elbow_axes is not None and j in (13, 14):
            out.append('%s  <joint name="%s" type="ball" range="0 %.4f"/>' % (ind, SMPL_NAMES[j], COLLAR_MAX))
        else:
            out.append('%s  <joint name="%s" type="ball"/>' % (ind, SMPL_NAMES[j]))
        for name, bj, c, h in boxes:
            if bj == j:
                out.append('%s  <geom name="box_%s" type="box" pos="%s" size="%s" %s group="4" rgba="0.9 0.35 0.2 0.45" density="0"/>'
                           % (ind, name, f(c - J[j]), f(h), contact_attr("body")))
        for c in kids[j]:
            out.append('%s  <geom name="%s_bone" type="capsule" fromto="0 0 0 %s" size="%.3f" %s group="3" rgba="0.5 0.6 0.8 0.4" density="1000"/>'
                       % (ind, SMPL_NAMES[c], f(J[c] - J[j]), BONE_RADIUS[SMPL_NAMES[c]], contact_attr("body")))
        if j == 15:
            out.append('%s  <geom name="head_ball" type="sphere" pos="0 0.08 0.02" size="0.095" %s group="3" rgba="0.5 0.6 0.8 0.4" density="1000"/>' % (ind, contact_attr("body")))
        if j in WRIST:                                         # the hand is its own body; a stub keeps the wrist's mass
            out.append('%s  <site name="%s_site" size="0.004"/>' % (ind, SMPL_NAMES[j]))
            out.append('%s  <geom name="%s_stub" type="sphere" size="0.03" %s group="3" rgba="0.5 0.6 0.8 0.4" density="1000"/>'
                       % (ind, SMPL_NAMES[j], contact_attr("body")))
        if j in (10, 11):                                      # toes, forward (+z) from the foot joint at rest
            out.append('%s  <geom name="%s_toes" type="box" pos="0 -0.02 0.04" size="0.045 0.02 0.05" %s group="3" rgba="0.5 0.6 0.8 0.4" density="1000"/>'
                       % (ind, SMPL_NAMES[j], contact_attr("body")))
        for c in kids[j]:
            body(c, depth + 1)
        out.append("%s</body>" % ind)

    body(0, 2)
    return out, human_skins(Hm)


# The human drawn as clothes and skin, cut by straight lines in the rest pose (a T-pose; SMPL axes x = the
# person's left, y up, z forward), so the edges run straight: trousers below the waist, shoes below the
# ankles, skin past the mid upper arm and above the collar, hair on the top and back of the head. Each face
# goes by its centre. Colours are a plain look, not estimated from the video.
REGION_MATERIAL = {"skin": "skin", "head": "skin", "shirt": "shirt", "trousers": "trousers", "shoes": "shoes", "hair": "hair"}
# skin group of each region. The head and hair are group 1: the head camera's view leaves them out (render), because
# the camera follows the real head and the human's own head is held still, so the camera would look at it from outside.
REGION_GROUP = {"head": 1, "hair": 1}
# Each region drawn a few mm out along its normals (MuJoCo skin inflate), clothes over skin and trousers over the shirt's
# hem, so that where skinning without corrective shapes folds one surface through another (hip crease, shoulders),
# the outer layer shows.
REGION_INFLATE = {"skin": 0.0, "head": 0.0, "hair": 0.002, "shirt": 0.003, "trousers": 0.005, "shoes": 0.005}


def human_regions(Hm):
    v, J, F = Hm["v"], Hm["J"], Hm["F"]
    c = v[F].mean(1)                                            # face centres
    x, y, z = c[:, 0], c[:, 1], c[:, 2]
    lab = np.full(len(F), "shirt", object)
    sh = (abs(J[16, 0]) + abs(J[17, 0])) / 2
    el = (abs(J[18, 0]) + abs(J[19, 0])) / 2
    arm = (np.abs(x) > sh + 0.02) & (y > J[0, 1] + 0.2)          # out past the shoulder, and above the waist (not wide hips)
    lab[(y < J[0, 1] + 0.07) & ~arm] = "trousers"
    lab[y < (J[7, 1] + J[8, 1]) / 2 + 0.02] = "shoes"
    lab[arm & (np.abs(x) > sh + 0.55 * (el - sh))] = "skin"     # short sleeves
    neck = J[12]
    collar = (((y > neck[1] - 0.035 + 0.25 * np.maximum(z - neck[2], 0)) & (np.abs(x - neck[0]) < 0.075) & (z > neck[2] - 0.01))
              | (y > neck[1] + 0.05)) & ~arm                    # a front scoop and the neck above it; the back stays shirt
    lab[collar] = "head"
    d = c - J[15]
    hair = (y > J[15, 1] - 0.02) & (((d[:, 1] > 0.09) & (d[:, 2] < 0.04)) | (d[:, 1] > 0.155) | ((d[:, 2] < -0.035) & (d[:, 1] > 0.0)))
    lab[hair & ~arm] = "hair"
    return lab


def human_skins(Hm):
    v, W, J, F = Hm["v"], Hm["W"], Hm["J"], Hm["F"]
    face_lab = human_regions(Hm)
    skins = []
    for r, mat in REGION_MATERIAL.items():
        Fr = F[face_lab == r]
        if not len(Fr):
            continue
        ids = np.unique(Fr)
        remap = -np.ones(len(v), int); remap[ids] = np.arange(len(ids))
        Wr = W[ids]
        sk = ['<skin name="human_%s" material="%s" group="%d" inflate="%g" vertex="%s" face="%s">'
              % (r, mat, REGION_GROUP.get(r, 0), REGION_INFLATE[r], f(v[ids], 6), " ".join(map(str, remap[Fr].ravel())))]
        for j in range(22):
            k = np.where(Wr[:, j] > 1e-4)[0]
            if len(k):
                sk.append('  <bone body="%s" bindpos="%s" bindquat="1 0 0 0" vertid="%s" vertweight="%s"/>'
                          % (SMPL_NAMES[j], f(J[j], 6), " ".join(map(str, k)), f(Wr[k, j], 5)))
        sk.append("</skin>")
        skins += sk
    return skins


def rot6d(x):
    a, b = x[..., :3], x[..., 3:]
    a = a / a.norm(dim=-1, keepdim=True)
    b = b - (a * b).sum(-1, keepdim=True) * a
    b = b / b.norm(dim=-1, keepdim=True)
    return torch.stack([a, b, torch.cross(a, b, dim=-1)], -1)


def _min_rot(a, b):
    """Smallest rotations taking directions a to b, (T, 3) each -> (T, 3, 3)."""
    a = a / np.linalg.norm(a, axis=1, keepdims=True); b = b / np.linalg.norm(b, axis=1, keepdims=True)
    ax = np.cross(a, b); sn = np.linalg.norm(ax, axis=1, keepdims=True)
    ang = np.arctan2(sn[:, 0], (a * b).sum(1))
    return Rotation.from_rotvec(ax / np.maximum(sn, 1e-12) * ang[:, None]).as_matrix()


def swing_start(off, tg, R_wrist_want, R_head_want=None):
    """A start close to the answer, as 6D local rotations (T, 22, 6): the pelvis and upper spine turned
    by Kabsch onto their children, every other bone swung from its parent's turn to point at its target,
    each wrist at the turn its hand wants."""
    T = len(tg)
    GR = np.zeros((T, 22, 3, 3))
    kids = {j: [c for c in range(22) if SMPL_PARENTS[c] == j] for j in range(22)}
    for i in range(22):
        p = SMPL_PARENTS[i]
        Rp = GR[:, p] if p >= 0 else np.broadcast_to(np.eye(3), (T, 3, 3))
        if i in WRIST:
            GR[:, i] = R_wrist_want[:, WRIST.index(i)]
        elif i == 15 and R_head_want is not None:
            GR[:, i] = R_head_want
        elif len(kids[i]) > 1:
            for t in range(T):
                A_ = np.array([off[c] for c in kids[i]]); B_ = np.array([tg[t, c] - tg[t, i] for c in kids[i]])
                GR[t, i] = kabsch(A_, B_)
        elif len(kids[i]) == 1:
            c = kids[i][0]
            GR[:, i] = _min_rot(np.einsum("tij,j->ti", Rp, off[c]), tg[:, c] - tg[:, i]) @ Rp
        else:
            GR[:, i] = Rp
    loc = GR.copy()
    for i in range(1, 22):
        loc[:, i] = np.swapaxes(GR[:, SMPL_PARENTS[i]], 1, 2) @ GR[:, i]
    return np.concatenate([loc[..., :, 0], loc[..., :, 1]], -1)


LEARN_OFFSETS = (1, 2, 3, 12, 13, 14)
# the learnt bones keep their length and turn at most this far from SMPL-X's direction (Proposed, 8 Dec). Uncapped, the IK
# moved the left collarbone 315 mm to reach a hand placed 0.8 m too deep (ARCTIC s01 box): the shoulder left the torso and
# the skin tore. OakInk2 sweep 2 clip: these offsets moved 18 to 34 mm, about 7 to 13 deg on 0.11 to 0.16 m bones.
OFFSET_MAX_TURN = np.radians(20)
SYMMETRIC_BONES = ((1, 2), (4, 5), (7, 8), (10, 11), (13, 14), (16, 17), (18, 19), (20, 21))   # (left, right) SMPL joint index of each bone's child
NECK_LIMIT = np.radians(70)   # head against upper spine [est: typical adult range]
# torso facing, about the vertical: the upper spine within 30 deg of where the head camera points (after one learnt offset per clip), the hips within 20 deg of
# the upper spine. OakInk2 truth on the 3 tuning clips: camera minus torso -8 to +42 deg (1st to 99th pct), shoulders against
# hips within 12. The body solve swung the torso 40 to 65 deg away at clip ends and dragged the arms behind the back.
YAW_CAM_TORSO = np.radians(30)
YAW_TORSO_HIPS = np.radians(20)
# hands in front of the chest: each wrist at least this far in front of its own shoulder, along the upper spine's forward axis.
# OakInk2 truth, all 24 pilot sequences with body truth (37,338 hand-frames): never more than 5 cm behind, 0.5th pct 0.00 m.
HAND_FRONT = 0.0
# standing (on by default for tabletop clips, --standing): OakInk2 truth, 24 sequences: knees 165 to 169 deg (never below 165),
# head within 0.20 m (99th pct) of the pelvis horizontally. The body solve guesses legs from a head camera and crouched
# (knees 116 to 153 deg).
KNEE_MIN = np.radians(160)
HEAD_OVER_PELVIS = 0.12
# soft joint limits [est: typical adult ranges], radians: (joints, limit on the whole turn, limit on twist about the bone)
JOINT_LIMITS = [((18, 19), np.radians(150), np.radians(90)),   # elbows: bend, and forearm twist
                ((20, 21), np.radians(90), None),               # wrists against the forearm
                ((13, 14), np.radians(30), None)]               # collarbones


# Arm limits, hard (9 Dec, the user: "there should be elbow and shoulder joint limits that prevent unrealistic movements").
# Each is a bounded parameter in the IK, not a weighted term, so no weight can trade it against reach. [est: typical adult ranges]
HEAD_CAM_ABOVE_JOINT = 0.10          # a head-worn camera above SMPL's head joint (about ear height), m [est]
COLLAR_MAX = np.radians(30)          # collarbone, whole turn from rest
ELBOW_FLEX_MAX = np.radians(150)     # elbow: a hinge, 0 (straight) to 150 deg, bending towards the front of the body
ELBOW_TWIST_MAX = np.radians(90)     # forearm turn about its own length, each way
SHOULDER_TWIST_MAX = np.radians(90)  # upper arm turn about its own length, each way
# upper arm direction against the chest (weighted, 1000: a region, not a single angle): at most 45 deg across the body's
# midline side and 40 deg behind the shoulders' plane. [est]
ARM_ACROSS = float(np.sin(np.radians(45)))
ARM_BEHIND = float(np.sin(np.radians(40)))
# how far the arm's centre line stays from each body box, m: points at 50 and 75% of the upper arm, the elbow, 33 and 67% of
# the forearm, the wrist. Less than the arm's own radius, because the boxes are the skin's outer bounds. [est]
ARM_POINTS = ((0.5, 0.0, 0.03), (0.75, 0.0, 0.03), (1.0, 0.0, 0.03), (1.0, 0.33, 0.03), (1.0, 0.67, 0.03), (1.0, 1.0, 0.025))


def body_boxes(Hm):
    """Boxes around the body's parts in the rest pose (the user, 9 Dec: "there should be clear bounding boxes on the body cuz
    the arm is intersecting with the body"): each is the 2nd to 98th percentile bounds of the skin vertices one bone group
    owns. Returned as (name, joint the box rides on, centre in rest coordinates, half sizes)."""
    v, W, J = Hm["v"], Hm["W"], Hm["J"]
    own = W.argmax(1)
    sh = min(abs(J[16, 0] - J[9, 0]), abs(J[17, 0] - J[9, 0]))
    groups = [("hips", 0, own == 0), ("belly", 3, (own == 3) | (own == 6)),
              ("chest", 9, ((own == 9) | (own == 13) | (own == 14)) & (np.abs(v[:, 0] - J[9, 0]) < sh - 0.02)),
              ("head", 15, (own == 12) | (own == 15)), ("L_thigh", 1, own == 1), ("R_thigh", 2, own == 2),
              ("L_shin", 4, own == 4), ("R_shin", 5, own == 5)]
    out = []
    for name, j, m_ in groups:
        if m_.sum() < 20:
            continue
        lo, hi = np.percentile(v[m_], [2, 98], 0)
        out.append((name, j, (lo + hi) / 2, (hi - lo) / 2))
    return out


def _skew(k):
    z = torch.zeros_like(k[..., 0])
    return torch.stack([torch.stack([z, -k[..., 2], k[..., 1]], -1), torch.stack([k[..., 2], z, -k[..., 0]], -1),
                        torch.stack([-k[..., 1], k[..., 0], z], -1)], -2)


def _about(axis, ang):
    """Turns by angles ang (...,) about one unit axis (3,) -> (..., 3, 3)."""
    K = _skew(axis)
    return torch.eye(3, dtype=ang.dtype) + torch.sin(ang)[..., None, None] * K + (1 - torch.cos(ang))[..., None, None] * (K @ K)


def _bounded_turn(v, max_ang):
    """Any turn of at most max_ang: axis v / |v|, angle max_ang * tanh(|v|). (..., 3) -> (..., 3, 3)."""
    n = torch.sqrt((v ** 2).sum(-1) + 1e-12)
    K = _skew(v / n[..., None])
    ang = max_ang * torch.tanh(n)
    return torch.eye(3, dtype=v.dtype) + torch.sin(ang)[..., None, None] * K + (1 - torch.cos(ang))[..., None, None] * (K @ K)


def _swing(a, d):
    """Smallest turns taking the unit axis a (3,) to unit directions d (..., 3)."""
    K = _skew(torch.linalg.cross(a.expand_as(d), d))
    c = (a * d).sum(-1).clamp_min(-1 + 1e-6)
    return torch.eye(3, dtype=d.dtype) + K + (K @ K) / (1 + c)[..., None, None]


def _box_sdf(p, c, h):
    """Signed distance of points p (..., 3) to a box (centre c, half sizes h): negative inside."""
    q = (p - c).abs() - h
    return torch.sqrt((torch.relu(q) ** 2).sum(-1) + 1e-12) + torch.clamp(q.max(dim=-1).values, max=0.0)


def _angle(R):
    return torch.acos(torch.clamp((R.diagonal(dim1=-2, dim2=-1).sum(-1) - 1) / 2, -1 + 1e-6, 1 - 1e-6))


def _twist(R, a):
    """Twist of rotations R (T, 3, 3) about the unit axis a (3,): the turn left once the swing that takes a
    to R a is taken out."""
    p = torch.linalg.cross(a, torch.tensor([0.0, 0.0, 1.0], dtype=a.dtype) if abs(float(a[2])) < 0.9 else torch.tensor([1.0, 0.0, 0.0], dtype=a.dtype))
    p = p / p.norm()
    b = R @ a
    Rp = R @ p
    k = torch.linalg.cross(a.expand_as(b), b)
    c = (b * a).sum(-1, keepdim=True)
    s2 = (k * k).sum(-1, keepdim=True).clamp_min(1e-12)
    ps = p * c + torch.linalg.cross(k, p.expand_as(k)) + k * (k * p).sum(-1, keepdim=True) * (1 - c) / s2
    return torch.atan2((torch.linalg.cross(ps, Rp) * b).sum(-1), (ps * Rp).sum(-1))   # bones out of the pelvis and the upper spine: fixed angles between them in SMPL-X


def solve_ik(Jm, targets, valid, hand_wrist, R_wrist_want, iters=2000, log=print, w_wrist=1000.0, w_turn=10.0, w_smooth=0.0,
             lr=0.01, learn=LEARN_OFFSETS, w_off=1.0, method="adam", R_cam=None, w_head=10.0, w_neck=100.0, w_limits=100.0, w_yaw=0.0, w_front=1000.0, w_stand=0.0, leg_trust=1.0, still=False, wrist_w=None, move=None, bend=True, pelvis_z=None,
             limits=True, boxes=(), hand_pts=None, w_clear=0.0, elbows_only=False, hand_share=1.0):
    """All frames at once. Returns root position (T,3), joint rotations (T,22,3,3) (0 = root, world),
    world joint positions (T,22,3), world joint rotations, and the bone offsets (22,3) after learning.

    The bones in `learn` are one constant vector each for the whole clip, learnt here, pulled weakly
    (w_off) towards their start: the body solve's skeleton spreads the shoulders and hips at other
    angles than SMPL-X's, and with those offsets fixed no joint rotation can reach it.

    still=True: the person stands still. One pelvis position and one heading for the whole clip, the pelvis
    upright, the legs straight (rest pose). Only the joints in `move` turn from frame to frame; every other
    joint stays at rest for the whole clip (bend=True: the three spine joints take one bend each for the clip
    instead). pelvis_z: the pelvis height, fixed (feet on a known floor); None = found here.

    limits=True: collarbones, shoulders and elbows are bounded parameters (see COLLAR_MAX and on): the collarbone any turn up
    to its cap, the shoulder a free direction for the upper arm plus a capped turn about it, the elbow a hinge angle plus a
    capped forearm turn. boxes (from body_boxes) with w_clear > 0: the arm's centre line and the hand points hand_pts
    (T, n, 3; fixed, so they push the body's place and heading) stay out of the body's boxes.
    elbows_only=True: of the body solve's joints only the elbows are targets.
    Also returns a dict of what the arms ended up doing (angles in radians, clearances in m)."""
    T = len(targets)
    tg = targets.copy()
    good = np.where(valid)[0]
    for t in range(T):                                     # invalid body frames take the nearest valid one
        if not valid[t]:
            tg[t] = targets[good[np.argmin(np.abs(good - t))]]
    dt = torch.float64
    tg_t, hw, Rw = (torch.as_tensor(x, dtype=dt) for x in (tg, hand_wrist, R_wrist_want))
    off0 = torch.as_tensor(np.array([Jm[i] - Jm[SMPL_PARENTS[i]] if i else np.zeros(3) for i in range(22)]), dtype=dt)
    lmask = torch.zeros(22, 1, dtype=dt); lmask[list(learn)] = 1
    doff = torch.zeros(22, 3, dtype=dt, requires_grad=True)
    # the head turns with the head camera: SMPL head axes (x left, y up, z forward) from OpenCV camera axes
    # (x right, y down, z forward), times one constant turn learnt for the clip (how the camera sits on the head)
    C0 = np.diag([-1.0, -1.0, 1.0])
    Rhw = R_cam @ C0 if R_cam is not None else None
    x6 = swing_start(off0.numpy(), tg, R_wrist_want, Rhw)
    hoff6 = torch.tensor([[1.0, 0, 0, 0, 1.0, 0]], dtype=dt, requires_grad=True)
    Rhw_t = torch.as_tensor(Rhw, dtype=dt) if Rhw is not None else None
    Rc_t = torch.as_tensor(R_cam, dtype=dt) if R_cam is not None else None
    yaw_off = torch.zeros((), dtype=dt, requires_grad=True)
    loc_s = np.stack([x6[..., :3], x6[..., 3:], np.cross(x6[..., :3], x6[..., 3:])], -1)
    Gs = [loc_s[:, 0]]                                             # the swing start's turns in the world
    for i in range(1, 22):
        Gs.append(Gs[SMPL_PARENTS[i]] @ loc_s[:, i])
    torso0 = Gs[9]
    if still:
        # SMPL axes (x left, y up, z forward) to world (z up) for a body facing +x, then turned by `yaw` about z
        Rbase = torch.tensor([[0.0, 0, 1], [1, 0, 0], [0, 1, 0]], dtype=dt)
        hc = Rc_t[:, :, 2] if Rc_t is not None else torch.as_tensor(tg[:, 12] - tg[:, 0], dtype=dt)
        y0 = float(torch.atan2(hc[:, 1].mean(), hc[:, 0].mean()))           # where the camera points on average
        yaw = torch.tensor(y0, dtype=dt, requires_grad=True)
        move = tuple(range(12, 22)) if move is None else tuple(move)
        sp6 = torch.tensor([[1.0, 0, 0, 0, 1.0, 0]] * 3, dtype=dt, requires_grad=bend)   # spine1, 2, 3: one bend each
        # the first moving joint of each chain starts at the turn the swing start gave it in the world, under the still body
        R0 = Rotation.from_rotvec([0, 0, y0]).as_matrix() @ Rbase.numpy()
        G = Gs
        torso0 = np.broadcast_to(R0, (T, 3, 3))
        for i in move:
            if SMPL_PARENTS[i] not in move:
                li = R0.T @ G[i]
                x6[:, i] = np.concatenate([li[..., :, 0], li[..., :, 1]], -1)
        pr = torch.tensor(np.median(tg[valid, 0] if valid.any() else tg[:, 0], 0)[None], dtype=dt, requires_grad=True)
        extra = [yaw] + ([sp6] if bend else [])
    else:
        pr = torch.tensor(tg[:, 0], dtype=dt, requires_grad=True)
        extra = []
    p6 = torch.tensor(x6, dtype=dt, requires_grad=True)
    ARMS = ((13, 16, 18, 20), (14, 17, 19, 21))                    # collarbone, shoulder, elbow, wrist; left then right
    zf = torch.tensor([0.0, 0.0, 1.0], dtype=dt)                   # SMPL forward
    a_up = [off0[e] / off0[e].norm() for _, _, e, _ in ARMS]       # the upper arm at rest, in the shoulder's own axes
    a_fo = [off0[w_] / off0[w_].norm() for _, _, _, w_ in ARMS]    # the forearm at rest, in the elbow's own axes
    k_el = [torch.linalg.cross(a_, zf) / torch.linalg.cross(a_, zf).norm() for a_ in a_fo]   # hinge: a positive turn bends the forearm forward
    d0, f0 = [], []
    for k, (_, s_j, e_j, _) in enumerate(ARMS):
        up_w = Gs[s_j] @ a_up[k].numpy(); fo_w = Gs[e_j] @ a_fo[k].numpy()
        d0.append(np.einsum("tji,tj->ti", torso0, up_w))                                  # upper arm, in the torso's axes
        f0.append(np.clip(np.arccos(np.clip((up_w * fo_w).sum(-1), -1, 1)), np.radians(5), ELBOW_FLEX_MAX - np.radians(5)))
    col_v = torch.zeros(T, 2, 3, dtype=dt, requires_grad=limits)
    sh_d = torch.tensor(np.stack(d0, 1), dtype=dt, requires_grad=limits)
    sh_tw = torch.zeros(T, 2, dtype=dt, requires_grad=limits)
    f0 = np.stack(f0, 1) / ELBOW_FLEX_MAX
    el_u = torch.tensor(np.log(f0 / (1 - f0)), dtype=dt, requires_grad=limits)
    el_tw = torch.zeros(T, 2, dtype=dt, requires_grad=limits)
    arm_params = [col_v, sh_d, sh_tw, el_u, el_tw] if limits else []
    box_t = [(j, torch.as_tensor(c, dtype=dt), torch.as_tensor(h, dtype=dt)) for _, j, c, h in boxes]
    Jm_t = torch.as_tensor(Jm, dtype=dt)
    hp_t = torch.as_tensor(hand_pts, dtype=dt) if hand_pts is not None else None
    LEGS = [1, 2, 4, 5, 7, 8, 10, 11]
    w = torch.ones(22, dtype=dt); w[15] = 10; w[12] = 5; w[18] = w[19] = 2; w[20] = w[21] = 0
    w[[4, 5, 7, 8, 10, 11]] = leg_trust                      # knees, ankles, feet: the body solve guesses legs from a head camera
    if elbows_only:                                          # a straight, still body: the body solve's head, spine and hips are a leaning
        w[:] = 0; w[18] = w[19] = 2                          # person's and would pull it over the table, into its own hands. Elbows only.
    vm = torch.as_tensor(valid, dtype=dt)[:, None]
    ww = torch.as_tensor(np.ones((T, 2)) if wrist_w is None else wrist_w, dtype=dt)   # per frame, per hand
    eye = torch.eye(3, dtype=dt)

    len0 = off0.norm(dim=-1, keepdim=True)

    def offsets():
        raw = off0 + lmask * doff                                  # learnt bones: direction only, length kept
        return torch.where(lmask > 0, raw / raw.norm(dim=-1, keepdim=True).clamp_min(1e-9) * len0, off0)

    def arm_angles():
        return ELBOW_FLEX_MAX * torch.sigmoid(el_u), ELBOW_TWIST_MAX * torch.tanh(el_tw), SHOULDER_TWIST_MAX * torch.tanh(sh_tw)

    def fk():
        off = offsets()
        R = rot6d(p6)
        if limits:
            flex, etw, stw = arm_angles()
            over = {}
            for k, (c_j, s_j, e_j, _) in enumerate(ARMS):
                over[c_j] = _bounded_turn(col_v[:, k], COLLAR_MAX)
                dn = sh_d[:, k] / torch.sqrt((sh_d[:, k] ** 2).sum(-1, keepdim=True) + 1e-12)
                over[s_j] = _swing(a_up[k], dn) @ _about(a_up[k], stw[:, k])
                over[e_j] = _about(k_el[k], flex[:, k]) @ _about(a_fo[k], etw[:, k])
            R = torch.stack([over[i] if i in over else R[:, i] for i in range(22)], 1)
        if still:
            c, s_ = torch.cos(yaw), torch.sin(yaw)
            z, o = torch.zeros((), dtype=dt), torch.ones((), dtype=dt)
            Rz = torch.stack([torch.stack([c, -s_, z]), torch.stack([s_, c, z]), torch.stack([z, z, o])])
            Rs = rot6d(sp6)
            parts = [(Rz @ Rbase).expand(T, 3, 3)[:, None]]
            for i in range(1, 22):
                if i in move:
                    parts.append(R[:, i:i + 1])
                elif bend and i in (3, 6, 9):
                    parts.append(Rs[(3, 6, 9).index(i)].expand(T, 1, 3, 3))
                else:                                               # at rest for the whole clip
                    parts.append(eye.expand(T, 1, 3, 3))
            R = torch.cat(parts, 1)
        root = pr.expand(T, 3)
        if still and pelvis_z is not None:
            root = torch.cat([root[:, :2], torch.full((T, 1), float(pelvis_z), dtype=dt)], 1)
        GR, Gt = [R[:, 0]], [root]
        for i in range(1, 22):
            p = SMPL_PARENTS[i]
            GR.append(GR[p] @ R[:, i]); Gt.append(Gt[p] + (GR[p] @ off[i][:, None])[..., 0])
        return R, torch.stack(GR, 1), torch.stack(Gt, 1)

    def in_box(P, GR, Gt, j, c, h):
        """Signed distance of world points P (T, n, 3) to the box riding on joint j."""
        return _box_sdf(torch.einsum("tji,tnj->tni", GR[:, j], P - Gt[:, j][:, None]) + Jm_t[j], c, h)

    def arm_points(Gt):
        P = []
        for _, s_j, e_j, w_j in ARMS:
            for u, f_, _ in ARM_POINTS:
                P.append(Gt[:, s_j] + u * (Gt[:, e_j] - Gt[:, s_j]) + f_ * (Gt[:, w_j] - Gt[:, e_j]))
        return torch.stack(P, 1)                                   # (T, 12, 3): left arm's six, then the right's

    arm_r = torch.tensor([r_ for _ in ARMS for _, _, r_ in ARM_POINTS], dtype=dt)

    def clearance(GR, Gt):
        """Least signed distance to any body box: arm points (T, 12), hand points (T, n) or None."""
        if not box_t:
            return None, None
        P = arm_points(Gt)
        ca = torch.stack([in_box(P, GR, Gt, j, c, h) for j, c, h in box_t], -1).min(-1).values
        ch = torch.stack([in_box(hp_t, GR, Gt, j, c, h) for j, c, h in box_t], -1).min(-1).values if hp_t is not None else None
        return ca, ch

    def arm_dir(GR):
        """Upper arm direction in the chest's axes, (T, 2, 2): how far out to its own side, how far forward."""
        o = []
        for k, (_, s_j, _, _) in enumerate(ARMS):
            d = torch.einsum("tji,tj->ti", GR[:, 9], GR[:, s_j] @ a_up[k])
            o.append(torch.stack([d[:, 0] * (1.0 if k == 0 else -1.0), d[:, 2]], -1))
        return torch.stack(o, 1)

    def objective():
        R, GR, Gt = fk()
        e_body = (w * ((Gt - tg_t) ** 2).sum(-1) * vm).sum() / max(valid.sum(), 1)
        e_wr = w_wrist * (ww * ((Gt[:, list(WRIST)] - hw) ** 2).sum(-1)).sum() / T
        e_rot = w_turn * (ww * ((GR[:, list(WRIST)] - Rw) ** 2).sum((-1, -2))).sum() / T
        acc = Gt[2:] - 2 * Gt[1:-1] + Gt[:-2]
        racc = GR[2:] - 2 * GR[1:-1] + GR[:-2]                  # turns too: a twist flip moves no joint
        e_smooth = w_smooth * ((acc ** 2).sum() + 0.01 * (racc ** 2).sum()) / T
        e_reg = 1e-3 * ((R[:, 1:] - eye) ** 2).sum() / T
        e_off = w_off * (doff ** 2).sum()
        cos_off = ((offsets() * off0).sum(-1) / (len0[:, 0] ** 2).clamp_min(1e-12))[list(learn)]
        e_off = e_off + w_limits * (torch.relu(torch.acos(torch.clamp(cos_off, -1 + 1e-6, 1 - 1e-6)) - OFFSET_MAX_TURN) ** 2).sum()
        head_turns = Rhw_t is not None and (not still or 15 in move)   # a head held still does not follow the camera
        e_head = w_head * ((GR[:, 15] - Rhw_t @ rot6d(hoff6)[0]) ** 2).sum() / T if head_turns else 0.0
        # a neck turns about 70 degrees at most: past that the upper spine must turn instead
        rel = GR[:, 9].transpose(1, 2) @ GR[:, 15]
        ang = torch.acos(torch.clamp((rel.diagonal(dim1=1, dim2=2).sum(-1) - 1) / 2, -1 + 1e-6, 1 - 1e-6))
        e_neck = w_neck * (torch.relu(ang - NECK_LIMIT) ** 2).sum() / T
        e_lim = 0.0
        for js, lim, tlim in JOINT_LIMITS:
            for jj in js:
                e_lim = e_lim + (torch.relu(_angle(R[:, jj]) - lim) ** 2).sum()
                if tlim is not None:
                    kid = WRIST[js.index(jj)] if jj in (18, 19) else None
                    ax = off0[kid] / off0[kid].norm()
                    e_lim = e_lim + (torch.relu(_twist(R[:, jj], ax).abs() - tlim) ** 2).sum()
        e_lim = w_limits * e_lim / T
        if Rhw_t is not None:
            def heading(v):
                return torch.atan2(v[:, 1], v[:, 0])
            def wrapd(x):
                return torch.atan2(torch.sin(x), torch.cos(x))
            h_cam = heading(Rc_t[:, :, 2])                         # camera looks along its +z
            h_up = heading(GR[:, 9][:, :, 2])                       # SMPL body looks along +z
            h_hip = heading(GR[:, 0][:, :, 2])
            dy = wrapd(h_cam - h_up - yaw_off)                          # yaw_off: one constant per clip, learnt
            e_lim = e_lim + w_limits * ((torch.relu(dy.abs() - YAW_CAM_TORSO) ** 2).sum()
                                        + (torch.relu(wrapd(h_up - h_hip).abs() - YAW_TORSO_HIPS) ** 2).sum()) / T
            e_lim = e_lim + w_yaw * (dy ** 2).sum() / T                 # and a gentle pull to face where the head points
        if w_stand > 0:
            for hp, kn, an in ((1, 4, 7), (2, 5, 8)):
                v1 = Gt[:, hp] - Gt[:, kn]; v2 = Gt[:, an] - Gt[:, kn]
                cosk = (v1 * v2).sum(-1) / (v1.norm(dim=-1) * v2.norm(dim=-1))
                kang = torch.acos(torch.clamp(cosk, -1 + 1e-6, 1 - 1e-6))
                e_lim = e_lim + w_stand * (torch.relu(KNEE_MIN - kang) ** 2).sum() / T
            dhp = (Gt[:, 15] - Gt[:, 0])[:, :2]
            e_lim = e_lim + w_stand * (torch.relu(dhp.norm(dim=-1) - HEAD_OVER_PELVIS) ** 2).sum() / T
        fwd = GR[:, 9][:, :, 2]                                         # upper spine's forward axis
        for k, (sh_j, wr_j) in enumerate(((16, 20), (17, 21))):
            ahead = ((hw[:, k] - Gt[:, sh_j]) * fwd).sum(-1)
            e_lim = e_lim + w_front * (torch.relu(HAND_FRONT - ahead) ** 2).sum() / T
        if limits:
            ad = arm_dir(GR)
            e_lim = e_lim + 1000.0 * ((torch.relu(-ARM_ACROSS - ad[..., 0]) ** 2).sum() + (torch.relu(-ARM_BEHIND - ad[..., 1]) ** 2).sum()) / T
        if w_clear > 0 and box_t:
            ca, ch = clearance(GR, Gt)
            e_lim = e_lim + w_clear * (torch.relu(arm_r - ca) ** 2).sum() / T
            if ch is not None:
                e_lim = e_lim + hand_share * w_clear * (torch.relu(-ch) ** 2).sum() / T
        return e_body + e_wr + e_rot + e_smooth + e_reg + e_off + e_head + e_neck + e_lim, (e_body, e_wr, e_rot)

    def show(it):
        with torch.no_grad():
            loss, (eb, ew, er) = objective()
        log("  ik %4d  loss %.6f  body %.6f  wrist %.6f  wrist turn %.6f" % (it, loss.item(), eb.item(), ew.item(), er.item()))

    if method == "lbfgs":
        opt = torch.optim.LBFGS([p6, pr, doff, hoff6, yaw_off] + extra + arm_params, lr=1, max_iter=iters, history_size=50, tolerance_grad=1e-10,
                                tolerance_change=1e-14, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad()
            loss, _ = objective()
            loss.backward()
            return loss
        show(0)
        opt.step(closure)
        show(opt.state[opt._params[0]]["n_iter"])
    else:
        opt = torch.optim.Adam([p6, pr, doff, hoff6, yaw_off] + extra + arm_params, lr=lr)
        sched = torch.optim.lr_scheduler.MultiStepLR(opt, [int(iters * 0.6), int(iters * 0.85)], 0.3)
        for it in range(iters):
            loss, _ = objective()
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
            if it % 500 == 0 or it == iters - 1:
                show(it)
    with torch.no_grad():
        R, GR, Gt = fk()
        off = offsets().numpy()
        info = {}
        for k, (c_j, s_j, e_j, _) in enumerate(ARMS):               # read back off the turns themselves, whatever made them
            b = R[:, e_j] @ a_fo[k]
            side = torch.linalg.cross(k_el[k], a_fo[k])
            info.setdefault("elbow_flex", []).append(torch.atan2((b * side).sum(-1), (b * a_fo[k]).sum(-1)))
            info.setdefault("elbow_off_hinge", []).append(torch.asin(torch.clamp((b * k_el[k]).sum(-1), -1, 1)))
            info.setdefault("elbow_twist", []).append(_twist(R[:, e_j], a_fo[k]))
            info.setdefault("shoulder_twist", []).append(_twist(R[:, s_j], a_up[k]))
            info.setdefault("collar", []).append(_angle(R[:, c_j]))
        info = {k_: torch.stack(v_, 1).numpy() for k_, v_ in info.items()}
        info["arm_dir"] = arm_dir(GR).numpy()
        ca, ch = clearance(GR, Gt)
        info["arm_clear"] = ca.numpy() if ca is not None else None
        info["hand_clear"] = ch.numpy() if ch is not None else None
        if limits:
            flex, etw, _ = arm_angles()
            info["elbow_flex"], info["elbow_twist"] = flex.numpy(), etw.numpy()     # the hinge angles, exactly as solved
        info["elbow_axes"] = [(k_el[k].numpy(), a_fo[k].numpy()) for k in range(2)]
    return Gt[:, 0].numpy().copy(), R.numpy(), Gt.numpy(), GR.numpy(), off, info


# ---------------------------------------------------------------- smoothing over time
def robust_smooth(Y, w, lam, huber, iters=6):
    """Whittaker smoother with a robust weight: minimise sum_t w_t |x_t - y_t|^2 + lam sum_t |x_{t+1} - 2 x_t + x_{t-1}|^2,
    reweighting each frame by min(1, huber / |x_t - y_t|) (Huber), so a frame far from its neighbours' trend
    (a jump) is bridged, not followed. Y (T, D), w (T,) >= 0. lam <= 0 returns Y."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import splu
    T = len(Y)
    if lam <= 0 or T < 3:
        return Y.copy(), np.ones(T)
    D = sp.diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(T - 2, T))
    P = (lam * (D.T @ D)).tocsc()
    ww = w.astype(float).copy()
    X = Y.copy()
    for _ in range(iters):
        A = (sp.diags(ww + 1e-9) + P).tocsc()
        X = splu(A).solve(ww[:, None] * Y)
        r = np.linalg.norm(X - Y, axis=1)
        ww = w * np.minimum(1.0, huber / np.maximum(r, 1e-12))
    return X, ww / np.maximum(w, 1e-12)


def _quat_series(R):
    """Rotations (T, 3, 3) -> wxyz quaternions with one sign over time."""
    q = quat_wxyz(R)
    sgn = np.cumprod(np.r_[1.0, np.where((q[1:] * q[:-1]).sum(1) < 0, -1.0, 1.0)])
    return q * sgn[:, None]


def _smooth_rot(R, w, lam, huber):
    q, kept = robust_smooth(_quat_series(R), w, lam, huber)
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return Rotation.from_quat(np.c_[q[:, 1:], q[:, :1]]).as_matrix(), kept


SOURCE_WEIGHT = {0: 0.01, 1: 0.1, 2: 1.0, 3: 1.0}   # missing, infilled, image (interpolated box), image (detected box)


def smooth_hands(cg, models, hscale, src, lam, pos_huber=0.02, rot_huber=0.1):
    """Smooth each hand over time: wrist position, hand turn, each finger joint's turn. Frames seen in the
    image count 10 times an infilled one. Writes back hand_global_orient, hand_pose and hand_joints (the
    joints recomputed from MANO, so playback still reproduces them exactly). Proposed."""
    out = {k: v.copy() for k, v in cg.items()}
    rep = {}
    T = cg["hand_joints"].shape[1]
    for h, side in enumerate(SIDES):
        w = np.vectorize(SOURCE_WEIGHT.get)(src[h]).astype(float)
        wr0 = cg["hand_joints"][h][:, 0]
        wr, kept = robust_smooth(wr0, w, lam, pos_huber)
        RG, _ = _smooth_rot(Rotation.from_rotvec(cg["hand_global_orient"][h]).as_matrix(), w, lam, rot_huber)
        pose = cg["hand_pose"][h].reshape(T, 15, 3).copy()
        for j in range(15):
            Rj, _ = _smooth_rot(Rotation.from_rotvec(pose[:, j]).as_matrix(), w, lam, rot_huber)
            pose[:, j] = Rotation.from_matrix(Rj).as_rotvec()
        go = Rotation.from_matrix(RG).as_rotvec()
        with torch.no_grad():
            tt = lambda x: torch.as_tensor(x, dtype=torch.float64)       # noqa: E731
            _, j = models[h](tt(go), tt(pose.reshape(T, 45)), tt(cg["hand_betas"][h]), tt(np.zeros((T, 3))), joints_only=True)
        j = j.numpy()
        out["hand_joints"][h] = wr[:, None] + float(hscale[h]) * (j - j[:, :1])
        out["hand_global_orient"][h] = go
        out["hand_pose"][h] = pose.reshape(T, 45)
        moved = np.linalg.norm(wr - wr0, axis=1) * 1000
        obs = src[h] >= 2
        rep[side] = {"wrist_moved_mm_observed_p50_p90_max": np.round(np.percentile(moved[obs], [50, 90, 100]), 1).tolist() if obs.any() else None,
                     "wrist_moved_mm_infilled_p50_p90_max": np.round(np.percentile(moved[~obs], [50, 90, 100]), 1).tolist() if (~obs).any() else None,
                     "frames_treated_as_jumps": int((kept < 0.5).sum())}
    return out, rep


def smooth_body(J, valid, lam, huber=0.03):
    w = valid.astype(float) + 0.01
    X, _ = robust_smooth(J.reshape(len(J), -1), w, lam, huber * np.sqrt(J.shape[1]))
    return X.reshape(J.shape)


def smooth_object(Tw, lam, pos_huber=0.02, rot_huber=0.1):
    w = np.ones(len(Tw))
    out = Tw.copy()
    out[:, :3, 3], _ = robust_smooth(Tw[:, :3, 3], w, lam, pos_huber)
    out[:, :3, :3], _ = _smooth_rot(Tw[:, :3, :3], w, lam, rot_huber)
    return out


def accel(X, fps):
    """Per-frame acceleration magnitude (m/s^2) of points X (T, ..., 3)."""
    a = (X[2:] - 2 * X[1:-1] + X[:-2]) * fps ** 2
    return np.linalg.norm(a, axis=-1)


# ---------------------------------------------------------------- hands the camera does not see
def _spans(mask):
    """(start, end) inclusive index pairs of the True runs of a 1D bool array."""
    d = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))


def _slerp(R0, R1, w):
    """Rotations (3, 3) blended by weights w (N,) -> (N, 3, 3)."""
    from scipy.spatial.transform import Slerp
    return Slerp([0, 1], Rotation.from_matrix(np.stack([R0, R1])))(np.clip(w, 0, 1)).as_matrix()


def _project(P, T_world_cam, K):
    """World points (N, 3) -> pixels (N, 2), depth (N,)."""
    Pc = (P - T_world_cam[:3, 3]) @ T_world_cam[:3, :3]
    z = Pc[:, 2]
    return np.c_[K[0, 0] * Pc[:, 0] / z + K[0, 2], K[1, 1] * Pc[:, 1] / z + K[1, 2]], z


def _in_view(P, T_world_cam, K, size, margin=0.0):
    uv, z = _project(P, T_world_cam, K)
    W, H_ = size
    return (z > 0.05) & (uv[:, 0] > -margin * W) & (uv[:, 0] < (1 + margin) * W) & (uv[:, 1] > -margin * H_) & (uv[:, 1] < (1 + margin) * H_)


def _push_out(P, T_world_cam, K, size, margin=0.08):
    """Smallest sideways move (in the camera's image plane) that takes every point of the hand P (moved
    together) just outside the picture. Points behind the camera are left as they are."""
    W, H_ = size
    R, c = T_world_cam[:3, :3], T_world_cam[:3, 3]
    Q = (P - c) @ R                                             # camera frame
    z = np.maximum(Q[:, 2], 1e-3)
    best = None
    for axis, f, cpix, lo, hi in ((0, K[0, 0], K[0, 2], -margin * W, (1 + margin) * W), (1, K[1, 1], K[1, 2], -margin * H_, (1 + margin) * H_)):
        lim_lo = (lo - cpix) / f * z                            # each point must reach past this edge
        lim_hi = (hi - cpix) / f * z
        for shift in (min(0.0, float((lim_lo - Q[:, axis]).min())), max(0.0, float((lim_hi - Q[:, axis]).max()))):
            if best is None or abs(shift) < abs(best[1]):
                best = (axis, shift)
    d = np.zeros(3); d[best[0]] = best[1]
    return P + d @ R.T


def unseen_hands(cg, src, models, hscale, Jb, L_clip, R_off, K, size, mode, relaxed, fps, ramp=0.5, min_seen=3):
    """Hands the camera does not see (hand_source < 2): what a person does with them (Proposed).

    Scored against OakInk2 truth on 3 clips (notebook, 7 Dec): on 94 to 100% of unseen frames the true hand
    is fully outside the picture, mostly beside it at table height, near full reach. The clip's infilled
    position is close to that on median frames, so it is kept. What it gets wrong is the hand's turn and
    fingers, which twisted the human's arm into shapes no one makes. So, per unseen frame:
      * position: the clip's infilled guess; where that would show in the picture, moved by the least
        sideways distance to just outside it (mode "on"; costs at most 12 mm against truth on these clips);
      * turn and fingers: from the last (and next) seen pose, eased over `ramp` s into a resting hand, palm
        down as on a table, fingers pointing away from the shoulder, MANO's relaxed finger curl;
      * a "seen" run shorter than `min_seen` frames inside unseen ones is a ghost detection: unseen too.
    Default "place" keeps the infilled turn and fingers too: the resting turn and relaxed fingers ("on") cost 3 to
    33 mm against truth, because on these clips the unseen hands are in the dataset's calibration T-pose
    (arms straight out, hands flat) at the start and end of every recording. "place" costs 0 to 12 mm.
    Tested and not used: the arm hanging by the hip (690 to 910 mm from truth, against 120 to 360 for
    the guess), a straight line between seen poses (worse than the guess), and a clamp to the body
    solve's reach (pulled hands in, up to 2 times the error). Returns new arrays, the per-frame weight of
    the resting turn, and a report; src is updated in place for ghosts."""
    out = {k: v.copy() for k, v in cg.items()}
    T = cg["hand_joints"].shape[1]
    rest_w = np.zeros((2, T))
    if mode == "off":
        return out, rest_w, {"note": "off"}
    Tcam = cg["cam_T_world_cam"]
    up = np.array([0, 0, 1.0])
    rep = {}
    for h, side in enumerate(SIDES):
        sh = 16 if side == "L" else 17
        seen = src[h] >= 2
        for a0, b0 in _spans(seen):                              # a seen run of 1 or 2 frames between unseen ones: a ghost
            if b0 - a0 + 1 < min_seen and a0 > 0 and b0 < T - 1:
                seen[a0:b0 + 1] = False
        ghosts = int(((src[h] >= 2) & ~seen).sum())
        src[h][(src[h] >= 2) & ~seen] = 1
        pos = cg["hand_joints"][h][:, 0].copy()
        RG = Rotation.from_rotvec(cg["hand_global_orient"][h]).as_matrix()
        pose = cg["hand_pose"][h].reshape(T, 15, 3)
        new_RG, new_pose = RG.copy(), pose.copy()
        r = max(1, int(ramp * fps))
        for s0, e0 in _spans(~seen):
            t = np.arange(s0, e0 + 1)
            n = len(t)
            a_, b_ = s0 - 1, e0 + 1
            has_a, has_b = a_ >= 0, b_ < T
            # resting turn: fingers along the shoulder-to-hand direction flattened, back of the hand up
            d = pos[t] - Jb[t, sh]
            d[:, 2] *= 0.3
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            xh = d if side == "L" else -d                            # SMPL rest hand: fingers +x (left) / -x (right), back of hand +y
            yh = np.repeat(up[None], n, 0) - (xh @ up)[:, None] * xh
            yh /= np.linalg.norm(yh, axis=1, keepdims=True)
            Rw = np.stack([xh, yh, np.cross(xh, yh)], -1)
            R_rest = Rw @ R_off[side]
            wa = np.clip((t - a_) / r, 0, 1) if has_a else np.ones(n)
            wb = np.clip((b_ - t) / r, 0, 1) if has_b else np.ones(n)
            wgt = 0.5 - 0.5 * np.cos(np.pi * np.minimum(wa, wb))
            if mode == "place":                                      # keep the clip's own turn and fingers
                continue
            rest_w[h, t] = wgt
            for i, ti in enumerate(t):
                ka = a_ if has_a and (not has_b or ti - a_ <= b_ - ti) else b_   # the nearer seen frame
                new_RG[ti] = _slerp(RG[ka], R_rest[i], np.array([wgt[i]]))[0]
                for j in range(15):
                    new_pose[ti, j] = Rotation.from_matrix(_slerp(Rotation.from_rotvec(pose[ka, j]).as_matrix(),
                                                                  Rotation.from_rotvec(relaxed[h][j]).as_matrix(), np.array([wgt[i]]))[0]).as_rotvec()
        with torch.no_grad():
            tt = lambda x: torch.as_tensor(x, dtype=torch.float64)       # noqa: E731
            _, j = models[h](tt(Rotation.from_matrix(new_RG).as_rotvec()), tt(new_pose.reshape(T, 45)),
                             tt(cg["hand_betas"][h]), tt(np.zeros((T, 3))), joints_only=True)
        j = j.numpy()
        J = pos[:, None] + float(hscale[h]) * (j - j[:, :1])
        pushed = 0
        if mode in ("on", "place"):
            for t in np.where(~seen)[0]:
                if _in_view(J[t], Tcam[t], K, size).any():
                    J[t] = _push_out(J[t], Tcam[t], K, size)
                    pushed += 1
        out["hand_joints"][h] = np.where(seen[:, None, None], cg["hand_joints"][h], J)
        out["hand_global_orient"][h] = np.where(seen[:, None], cg["hand_global_orient"][h], Rotation.from_matrix(new_RG).as_rotvec())
        out["hand_pose"][h] = np.where(seen[:, None], cg["hand_pose"][h], new_pose.reshape(T, 45))
        rep[side] = {"unseen_frames": int((~seen).sum()), "ghost_seen_frames": ghosts, "pushed_out_of_picture": pushed}
    return out, rest_w, rep


# ---------------------------------------------------------------- scene
def hands_above_table(HJ, cam_centres, plane_flagged, mode, margin=0.01, cap=0.3, min_rise=0.2):
    """Slide a hand that is under the table plane along its wrist's viewing ray, towards the camera, until
    its lowest joint is on the plane (in place, HJ (2, T, 21, 3)). The wrist stays on its ray, so the
    picture barely changes. The slide is the depth under the plane, so it is continuous over time: a hand
    just under moves just as little. Capped at `cap` m; no slide where the ray rises less than `min_rise`
    (near horizontal). Proposed. Off where gravity_tracks flags the plane: there truth was found under the
    plane too, and the slide made hands worse (analysis/hands_below_table.py, 3 clips)."""
    under = int(sum(((HJ[h][..., 2].min(1) < -margin) & np.isfinite(HJ[h]).all((1, 2))).sum() for h in range(2)))
    if mode == "off" or (mode == "auto" and plane_flagged):
        return {"slid": 0, "under_margin": under, "note": "%d hand-frames more than %d mm under the plane, not moved (%s)"
                % (under, 1000 * margin, "plane flagged as a bad fit" if plane_flagged else "--hands_above_table off")}
    lam_all, capped, flat = [], 0, 0
    for h in range(2):
        low = HJ[h][..., 2].min(1)
        u = cam_centres - HJ[h][:, 0]
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        m = np.isfinite(low) & (low < 0)
        flat += int((m & (u[:, 2] < min_rise)).sum())
        m &= u[:, 2] >= min_rise
        lam = np.where(m, -low / np.maximum(u[:, 2], min_rise), 0.0)
        capped += int((lam > cap).sum())
        lam = np.minimum(lam, cap)
        HJ[h] += lam[:, None, None] * u[:, None, :]
        lam_all.append(lam[m])
    lam = np.concatenate(lam_all)
    big = lam[lam > margin]
    return {"slid": int(len(lam)), "slid_over_margin": int(len(big)), "median_mm_over_margin": round(1000 * float(np.median(big)), 1) if len(big) else 0.0,
            "max_mm": round(1000 * float(lam.max()), 1) if len(lam) else 0.0, "capped": capped, "skipped_flat_ray": flat,
            "note": "%d hand-frames slid along their rays onto the plane, %d of them by more than %d mm (median %.0f, max %.0f mm); %d capped at %d mm, %d skipped (ray near horizontal)"
                    % (len(lam), len(big), 1000 * margin, 1000 * np.median(big) if len(big) else 0, 1000 * lam.max() if len(lam) else 0, capped, 1000 * cap, flat)}


def table_from_points(pts, hands_xy):
    near = pts[np.abs(pts[:, 2]) < 0.015]
    if len(near) >= 50:
        lo, hi = np.percentile(near[:, :2], 2, 0) - 0.05, np.percentile(near[:, :2], 98, 0) + 0.05
    else:
        c = np.nanmedian(hands_xy, 0); lo, hi = c - [0.6, 0.4], c + [0.6, 0.4]
    return lo, hi, len(near)


def write_scene(path, *, hands, human, objs, table, floor_z, cam_fovy, first):
    L = ['<mujoco model="xray_stage7">',
         '  <compiler angle="radian" meshdir="assets" autolimits="true"/>',
         '  <option timestep="0.002" integrator="implicitfast"/>',
         '  <visual><global offwidth="1920" offheight="1080"/><quality shadowsize="4096"/>'
         '<headlight ambient="0.25 0.25 0.27" diffuse="0.25 0.25 0.25" specular="0.05 0.05 0.05"/></visual>',
         '  <asset>',
         '    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.75 0.82 0.92" rgb2="0.98 0.98 1" width="256" height="256"/>',
         '    <texture name="grid" type="2d" builtin="checker" rgb1="0.82 0.82 0.80" rgb2="0.72 0.72 0.70" width="512" height="512"/>',
         '    <material name="floor" texture="grid" texrepeat="8 8" reflectance="0.15"/>',
         '    <material name="table" rgba="0.62 0.48 0.34 1"/>',
         '    <material name="skin" rgba="0.89 0.72 0.6 1" specular="0.25" shininess="0.35"/>',
         '    <material name="shirt" rgba="0.2 0.34 0.52 1" specular="0.05" shininess="0.1"/>',
         '    <material name="trousers" rgba="0.18 0.18 0.22 1" specular="0.05" shininess="0.1"/>',
         '    <material name="shoes" rgba="0.92 0.92 0.9 1" specular="0.2" shininess="0.3"/>',
         '    <material name="hair" rgba="0.16 0.11 0.08 1" specular="0.15" shininess="0.4"/>']
    for o in objs:
        r = o["shape"]
        if r["kind"] == "mesh":
            L.append('    <mesh name="%s_vis" file="%s" inertia="shell"/>' % (o["id"], os.path.basename(r["visual"])))
            for i, c in enumerate(r["collision"]):
                L.append('    <mesh name="%s_col%d" file="%s"/>' % (o["id"], i, os.path.basename(c)))
    L.append('  </asset>')
    L.append('  <worldbody>')
    L.append('    <light name="key" pos="1.5 -1.5 3" dir="-0.45 0.45 -0.77" directional="true" castshadow="true" diffuse="0.6 0.58 0.55" specular="0.25 0.25 0.25"/>')
    L.append('    <light name="fill" pos="-2 1 2" dir="0.6 -0.3 -0.74" directional="true" castshadow="false" diffuse="0.3 0.32 0.36" specular="0 0 0"/>')
    L.append('    <light name="rim" pos="0 2.5 2" dir="0 -0.75 -0.66" directional="true" castshadow="false" diffuse="0.2 0.2 0.22" specular="0.1 0.1 0.1"/>')
    L.append('    <geom name="floor" type="plane" pos="0 0 %.4f" size="5 5 0.1" material="floor" %s/>' % (floor_z, contact_attr("env")))
    lo, hi = table
    c, h = (lo + hi) / 2, (hi - lo) / 2
    L.append('    <body name="table" pos="%s 0">' % f(c))
    L.append('      <geom name="table_top" type="box" pos="0 0 -0.015" size="%s 0.015" material="table" %s/>' % (f(h), contact_attr("env")))
    leg = -0.03 - floor_z
    if leg > 0.1:
        for sx in (-1, 1):
            for sy in (-1, 1):
                L.append('      <geom type="box" pos="%s %.4f" size="0.025 0.025 %.4f" material="table" contype="0" conaffinity="0"/>'
                         % (f([sx * (h[0] - 0.05), sy * (h[1] - 0.05)]), -0.03 - leg / 2, leg / 2))
    L.append('    </body>')
    hb, hs = human
    L += hb
    skins = list(hs)
    for side in SIDES:
        b, s = hands[side]
        L += b
        skins += s
    for o in objs:
        r = o["shape"]
        T0 = o["T"][first]
        L.append('    <body name="%s" pos="%s" quat="%s">' % (o["id"], f(T0[:3, 3]), f(quat_wxyz(T0[:3, :3]))))
        L.append('      <freejoint name="%s_root"/>' % o["id"])
        if r["kind"] == "box":
            Tg = np.array(r["T_obj_geom"])
            L.append('      <geom name="%s_box" type="box" pos="%s" quat="%s" size="%s" density="%g" %s rgba="0.35 0.55 0.8 1"/>'
                     % (o["id"], f(Tg[:3, 3]), f(quat_wxyz(Tg[:3, :3])), f(np.array(r["size"]) / 2), DENSITY, contact_attr("obj")))
        else:
            L.append('      <geom name="%s_vis" type="mesh" mesh="%s_vis" contype="0" conaffinity="0" density="0" group="1" rgba="0.35 0.55 0.8 1"/>' % (o["id"], o["id"]))
            for i in range(len(r["collision"])):
                L.append('      <geom name="%s_col%d" type="mesh" mesh="%s_col%d" density="%g" %s group="3" rgba="0.9 0.4 0.3 0.5"/>'
                         % (o["id"], i, o["id"], i, DENSITY, contact_attr("obj")))
        L.append('    </body>')
    L.append('    <body name="head_cam" mocap="true">')
    L.append('      <camera name="head_cam" quat="0 1 0 0" fovy="%.3f"/>' % cam_fovy)
    L.append('    </body>')
    L.append('  </worldbody>')
    L.append('  <deformable>')
    L += ["    " + s for s in skins]
    L.append('  </deformable>')
    L.append('</mujoco>')
    with open(path, "w") as fh:
        fh.write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--mano", required=True, help="folder with MANO_LEFT.pkl and MANO_RIGHT.pkl")
    ap.add_argument("--smplx", required=True, help="SMPLX_NEUTRAL.npz")
    ap.add_argument("--clip", default="clip_final_mano")
    ap.add_argument("--poses", default="obj_pose_fit.npz")
    ap.add_argument("--out", default="")
    ap.add_argument("--iters", type=int, default=1500)
    ap.add_argument("--smooth", type=float, default=200.0,
                    help="smoothing over time (Whittaker lambda on 2nd differences, robust to jumps) for hands, body and objects; 0 = off (Proposed)")
    ap.add_argument("--ik_smooth", type=float, default=30.0, help="weight on joint and turn accelerations inside the IK (Proposed)")
    ap.add_argument("--stance", choices=["still", "loose", "free"], default="still",
                    help="still (the user's rule: whole-body motion cannot be told from a head camera): the person stands straight and still, one "
                         "pelvis place and heading for the clip, legs, spine, neck and head at rest; only the arms move: collarbones "
                         "(--collarbones), shoulders, elbows and wrists. loose: as it was before 9 Dec, one spine bend for the clip, neck, head and collarbones move every frame, "
                         "six bones learnt. free: every joint every frame")
    ap.add_argument("--lean", choices=["none", "clip"], default="none",
                    help="with --stance still: none = the spine at rest (straight); clip = one spine bend held for the whole clip")
    ap.add_argument("--collarbones", choices=["rest", "move"], default="move",
                    help="with --stance still: whether the collarbones move with the arms (move: the user, 9 Dec; at most 30 deg from rest)")
    ap.add_argument("--joint_limits", choices=["on", "off"], default="on",
                    help="on: collarbone, shoulder and elbow limits built into the solve and written into the model (the user, 9 Dec). off: as before, to compare")
    ap.add_argument("--hand_clear", type=float, default=1.0,
                    help="share of --arm_clear given to keeping the hands themselves out of the body's boxes. The hands cannot move, so this "
                         "only moves where the body stands, and it trades against the arms reaching the hands (rack clip: at 0.1 the right "
                         "arm's shortfall goes 130 to 114 mm at the 90th percentile and the left hand is inside the belly box on 205 seen frames, not 85)")
    ap.add_argument("--body_targets", choices=["elbows", "all"], default="elbows",
                    help="with --stance still: which of the body solve's joints the still body is pulled to. elbows: only the elbows, so the body "
                         "stands where its hands are in front of it; all: head, spine and hips too (a leaning person's), as before 9 Dec")
    ap.add_argument("--arm_clear", type=float, default=5000.0,
                    help="weight keeping the arms and hands out of the body's boxes (the user, 9 Dec: the arm was intersecting the body); 0 = off, still measured")
    ap.add_argument("--leave_out", default="", help="object ids left out of the scene, comma separated")
    ap.add_argument("--orbit", type=float, default=0.0, help="degrees the outside camera circles over the clip; 0 = it stays put, so a still body shows as still")
    ap.add_argument("--leg_trust", type=float, default=0.1, help="weight of the body solve's knees, ankles and feet in the IK")
    ap.add_argument("--standing", type=float, default=300.0, help="weight of the standing prior: knees near straight, head over the pelvis (Proposed)")
    ap.add_argument("--yaw_prior", type=float, default=3.0, help="pull of the torso to face where the head camera points (Proposed)")
    ap.add_argument("--unseen_hands", choices=["place", "on", "turn", "off"], default="place",
                    help="hands not seen: place = the clip's infilled hand, moved just outside the picture where it would show, "
                         "1-2 frame 'seen' blips treated as unseen; on = also a resting turn and relaxed fingers; turn = the turn "
                         "without the move; off = the clip as it is (Proposed; see unseen_hands)")
    ap.add_argument("--hands_above_table", choices=["auto", "on", "off"], default="auto",
                    help="slide hands under the table plane up their viewing rays; auto = unless the plane is flagged (Proposed)")
    ap.add_argument("--infilled_wrist_weight", type=float, default=1.0,
                    help="pull of a hand the camera did not see on the human's wrist, against 1 for a seen hand. Below 1 the "
                         "arm stops short of a hand it cannot reach instead of bending the torso to it; with hand_reach.py "
                         "upstream no hand is out of reach and 1 passes (ARCTIC s01 box: 0 frames with a wrist gap over "
                         "20 mm; 0.01 left 4). Tried 8 Dec, kept at 1")
    ap.add_argument("--video", action="store_true")
    ap.add_argument("--video_size", nargs=2, type=int, default=[640, 362])
    a = ap.parse_args()
    torch.set_num_threads(min(8, torch.get_num_threads()))       # small tensors: more threads only fight each other (and anyone else on the box)
    R_ = a.run.rstrip("/")
    out = a.out or R_ + "/sim"
    os.makedirs(out + "/assets", exist_ok=True)
    t_start = time.time()
    report = {"run": R_, "clip": a.clip, "poses": a.poses}

    # ---- load, into the gravity frame
    meta, c = clipdata.load(R_ + "/" + a.clip)
    conv = mano_torch.convention_for(meta)
    models = mano_torch.load_pair(a.mano, **conv)
    worst = mano_torch.check_clip(models, c)
    if worst > 0.1:
        sys.exit("MANO does not reproduce the clip's joints (%.3f mm): refusing to build" % worst)
    g = np.load(R_ + "/gravity_tracks.npz")
    A = frame_from_plane(g["up_world_fused"], float(g["plane_d_world"]), c["cam_T_world_cam"][0])
    RA, tA = A[:3, :3], A[:3, 3]
    cg = regravity(c, A)
    worst_g = mano_torch.check_clip(models, cg)
    if worst_g > 0.1:
        sys.exit("hands moved into the gravity frame no longer match their joints (%.3f mm)" % worst_g)
    T = meta["n_frames"]; fps = meta["fps"]
    Tcam = cg["cam_T_world_cam"]
    src = c["hand_source"]
    hscale = c["hand_scale"] if "hand_scale" in c else np.ones(2)
    print("clip %s: %d frames at %d fps; hands match MANO to %.4f mm; flags %s" % (os.path.basename(R_), T, fps, worst_g, conv))
    if g["flag_bad_fit"]:
        print("  warning: gravity_tracks flags the plane fit as bad")
    bz = np.load(R_ + "/body_tied.npz")
    Jb = bz["joints"] @ RA.T + tA
    bvalid = bz["frame_valid"] & np.isfinite(Jb).all((1, 2))
    b0 = accel(Jb, fps)
    Jb = smooth_body(np.where(np.isfinite(Jb), Jb, 0.0), bvalid, a.smooth)
    print("body targets: joint acceleration p99/max %.1f/%.1f -> %.1f/%.1f m/s2" % (np.percentile(b0[np.isfinite(b0)], 99), np.nanmax(b0),
                                                                                     np.percentile(accel(Jb, fps), 99), accel(Jb, fps).max()))

    # ---- hands
    hands, H = {}, {}
    for h, side in enumerate(SIDES):
        bet = np.nanmedian(c["hand_betas"][h], 0)
        if np.nanmax(np.abs(c["hand_betas"][h] - bet)) > 1e-6:
            print("  warning: %s hand shape varies over the clip; the median is used" % side)
        H[side] = hand_rest(models[h], bet, float(hscale[h]))
        hands[side] = hand_xml(side, H[side])

    # ---- human
    S = load_smplx(a.smplx)
    L_clip = np.array([np.median(np.linalg.norm(Jb[bvalid, i] - Jb[bvalid, SMPL_PARENTS[i]], axis=1)) for i in range(1, 22)])
    for a_, b_ in SYMMETRIC_BONES:                             # one person: left and right bones the same length (Proposed)
        L_clip[[a_ - 1, b_ - 1]] = L_clip[[a_ - 1, b_ - 1]].mean()
    Hm = human_rest(S, L_clip)
    R_off = {}
    for h, side in enumerate(SIDES):
        fj = slice(25, 40) if side == "L" else slice(40, 55)
        a_ = H[side]["J"][1:] - H[side]["J"][0]
        b_ = Hm["J_smplx"][fj] - Hm["J_smplx"][WRIST[h]]
        R_off[side] = kabsch(a_, b_)
        res = np.linalg.norm(a_ @ R_off[side].T - b_, axis=1)
        print("  %s hand: MANO to SMPL-X rest hand turn found, finger joints %.1f mm apart after it (median)" % (side, 1000 * np.median(res)))
    report["human"] = {"betas": np.round(Hm["betas"], 3).tolist(), "bone_lengths_m": np.round(L_clip, 4).tolist(),
                       "skin_vertices": int(len(Hm["v"]))}

    relaxed_for = [mano_torch.Mano(mano_torch.find_pkl(a.mano, sd), flat_hand_mean=False).hands_mean.numpy().reshape(15, 3)
                   for sd in ("left", "right")]                 # MANO's mean pose: relaxed, slightly curled fingers
    src = src.copy()
    cg, rest_w, report["unseen_hands"] = unseen_hands(cg, src, models, hscale, Jb, L_clip, R_off, cg["cam_K"], meta["image_size"],
                                                      a.unseen_hands, relaxed_for, fps)
    print("unseen hands: %s" % report["unseen_hands"])
    acc0 = [accel(cg["hand_joints"][h][:, 0], fps) for h in range(2)]
    cg, report["smoothing_hands"] = smooth_hands(cg, models, hscale, src, a.smooth)
    acc1 = [accel(cg["hand_joints"][h][:, 0], fps) for h in range(2)]
    report["smoothing_lambda"] = a.smooth
    for h, side in enumerate(SIDES):
        report["smoothing_hands"][side]["wrist_accel_m_s2_p50_p99_max_before"] = np.round(np.percentile(acc0[h], [50, 99, 100]), 1).tolist()
        report["smoothing_hands"][side]["wrist_accel_m_s2_p50_p99_max_after"] = np.round(np.percentile(acc1[h], [50, 99, 100]), 1).tolist()
        print("%s wrist acceleration p50/p99/max %s -> %s m/s2; moved %s mm on observed frames, %s infilled (p50/p90/max)"
              % (side, report["smoothing_hands"][side]["wrist_accel_m_s2_p50_p99_max_before"], report["smoothing_hands"][side]["wrist_accel_m_s2_p50_p99_max_after"],
                 report["smoothing_hands"][side]["wrist_moved_mm_observed_p50_p90_max"], report["smoothing_hands"][side]["wrist_moved_mm_infilled_p50_p90_max"]))
    HJ = cg["hand_joints"].copy()                              # (2, T, 21, 3)
    report["hands_slid_above_table"] = slide = hands_above_table(HJ, Tcam[:, :3, 3], bool(g["flag_bad_fit"]), a.hands_above_table)
    print("hands under the table: %s" % slide["note"])
    RH = np.stack([Rotation.from_rotvec(cg["hand_global_orient"][h]).as_matrix() for h in range(2)])   # (2, T, 3, 3)
    R_want = np.stack([RH[h] @ R_off[s].T for h, s in enumerate(SIDES)], 1)                          # (T, 2, 3, 3)
    hand_wrist = np.stack([HJ[0][:, 0], HJ[1][:, 0]], 1)                                              # (T, 2, 3)
    print("inverse kinematics, %d frames, stance %s" % (T, a.stance))
    t0 = time.time()
    fb = float(g["floor_below_plane_m"]) if "floor_below_plane_m" in g.files else np.nan
    strict = a.stance == "still"
    MOVE = (((13, 14) if a.collarbones == "move" else ()) + ARM_JOINTS) if strict else tuple(range(12, 22))
    # a still person stands on the floor where stage 1.6 found it: the pelvis as high above it as in the rest pose
    # No floor found: a person standing straight has the head as high as the head camera ever gets (leaning only lowers
    # it), so the head joint goes HEAD_CAM_ABOVE_JOINT under the camera's 95th percentile height. Left to the solver, the
    # body sank until the table was at chest height, because low shoulders reach further across it.
    pelvis_z, pelvis_how = None, "found by the IK"
    if strict and np.isfinite(fb):
        pelvis_z, pelvis_how = -abs(fb) + float(Hm["J"][0, 1] - Hm["sole"]), "feet on the stage 1.6 floor"
    elif strict:
        cam_top = float(np.percentile(Tcam[:, 2, 3], 95))
        pelvis_z = cam_top - HEAD_CAM_ABOVE_JOINT - float(Hm["J"][15, 1] - Hm["J"][0, 1])
        pelvis_how = "head joint %.2f m under the head camera's 95th percentile height (%.2f m above the table)" % (HEAD_CAM_ABOVE_JOINT, cam_top)
    print("  pelvis height: %s" % pelvis_how)
    boxes = body_boxes(Hm)
    hand_pts = np.concatenate([HJ[h][:, [0, 9, 12]] for h in range(2)], 1)     # each hand's wrist, middle knuckle and middle tip: where it is drawn
    root_p, Rloc, Gt, GR, off, arms = solve_ik(Hm["J"], Jb, bvalid, hand_wrist, R_want, iters=a.iters, w_smooth=a.ik_smooth, R_cam=Tcam[:, :3, :3],
                                         w_yaw=a.yaw_prior, w_stand=a.standing, leg_trust=a.leg_trust,
                                         still=a.stance != "free", move=MOVE, bend=not strict or a.lean == "clip", pelvis_z=pelvis_z,
                                         learn=() if strict else LEARN_OFFSETS,
                                         wrist_w=np.where(src.T >= 2, 1.0, a.infilled_wrist_weight),
                                         limits=a.joint_limits == "on", boxes=boxes, hand_pts=hand_pts, w_clear=a.arm_clear,
                                         elbows_only=strict and a.body_targets == "elbows", hand_share=a.hand_clear)
    head_cam = np.linalg.norm(Gt[:, 15, :2] - Tcam[:, :3, 3][:, :2], axis=1)   # how far the still head stands from the real one, seen from above
    report["head_to_camera_horizontal_mm_p50_max"] = [round(1000 * float(np.median(head_cam)), 0), round(1000 * float(head_cam.max()), 0)]
    print("  the human's head stands %.0f mm (median), %.0f mm (most) from the head camera, seen from above" % tuple(report["head_to_camera_horizontal_mm_p50_max"]))
    if a.stance != "free":                                         # the rule, checked: nothing outside `move` turns or shifts over the clip
        held = [i for i in range(1, 22) if i not in MOVE]
        drift = max(float(np.abs(Rloc[:, held] - Rloc[:1, held]).max()), float(np.abs(root_p - root_p[:1]).max()), float(np.abs(Rloc[:, 0] - Rloc[:1, 0]).max()))
        if drift > 1e-9:
            sys.exit("stance %s: a joint that must stay still moved (%.2e)" % (a.stance, drift))
        rest = [SMPL_NAMES[i] for i in held if np.abs(Rloc[0, i] - np.eye(3)).max() < 1e-9]
        lean = float(np.degrees(np.arccos(np.clip(GR[0, 9][2, 1], -1, 1))))        # upper spine's up axis against the vertical
        print("  stance %s: only %s move; %d other joints held for the clip, %d of them at rest" % (a.stance, ", ".join(SMPL_NAMES[i] for i in MOVE), len(held), len(rest)))
        report["stance"] = {"mode": a.stance, "moving_joints": [SMPL_NAMES[i] for i in MOVE], "held_at_rest": rest,
                            "upper_spine_lean_deg": round(lean, 1), "pelvis_height": pelvis_how}
    # ---- what the arms did, against the limits and the body's boxes
    deg = lambda x: np.round(np.degrees(x), 1).tolist()                              # noqa: E731
    lim = {"mode": a.joint_limits,
           "collarbone_deg_max_LR": deg(arms["collar"].max(0)), "collarbone_cap_deg": float(np.degrees(COLLAR_MAX)),
           "elbow_bend_deg_min_max_LR": [deg(arms["elbow_flex"].min(0)), deg(arms["elbow_flex"].max(0))], "elbow_bend_range_deg": [0.0, float(np.degrees(ELBOW_FLEX_MAX))],
           "elbow_off_its_hinge_deg_max_LR": deg(np.abs(arms["elbow_off_hinge"]).max(0)),
           "forearm_twist_deg_max_LR": deg(np.abs(arms["elbow_twist"]).max(0)), "upper_arm_twist_deg_max_LR": deg(np.abs(arms["shoulder_twist"]).max(0)),
           "twist_cap_deg": 90.0,
           "frames_within_2deg_of_a_cap_LR": {"collarbone": (arms["collar"] > COLLAR_MAX - np.radians(2)).sum(0).tolist(),
                                              "elbow_straight": (arms["elbow_flex"] < np.radians(2)).sum(0).tolist(),
                                              "elbow_full_bend": (arms["elbow_flex"] > ELBOW_FLEX_MAX - np.radians(2)).sum(0).tolist(),
                                              "forearm_twist": (np.abs(arms["elbow_twist"]) > ELBOW_TWIST_MAX - np.radians(2)).sum(0).tolist(),
                                              "upper_arm_twist": (np.abs(arms["shoulder_twist"]) > SHOULDER_TWIST_MAX - np.radians(2)).sum(0).tolist()},
           "upper_arm_frames_too_far_across_LR": (arms["arm_dir"][..., 0] < -ARM_ACROSS - 0.02).sum(0).tolist(),
           "upper_arm_frames_too_far_behind_LR": (arms["arm_dir"][..., 1] < -ARM_BEHIND - 0.02).sum(0).tolist()}
    report["joint_limits"] = lim
    print("arm limits (%s): collarbones up to %s deg (cap %.0f); elbows bend %s to %s deg (0 to %.0f), off the hinge by up to %s deg; forearm twist up to %s, "
          "upper arm twist up to %s deg (cap 90); upper arm too far across the body on %s frames, too far behind on %s (L, R)"
          % (a.joint_limits, lim["collarbone_deg_max_LR"], np.degrees(COLLAR_MAX), lim["elbow_bend_deg_min_max_LR"][0], lim["elbow_bend_deg_min_max_LR"][1],
             np.degrees(ELBOW_FLEX_MAX), lim["elbow_off_its_hinge_deg_max_LR"], lim["forearm_twist_deg_max_LR"], lim["upper_arm_twist_deg_max_LR"],
             lim["upper_arm_frames_too_far_across_LR"], lim["upper_arm_frames_too_far_behind_LR"]))
    print("  frames within 2 deg of a cap (L, R): %s" % lim["frames_within_2deg_of_a_cap_LR"])
    if a.joint_limits == "on":                                   # built in, so any breach is a bug: stop
        worst = max(float(arms["collar"].max() - COLLAR_MAX), float(-arms["elbow_flex"].min()), float(arms["elbow_flex"].max() - ELBOW_FLEX_MAX),
                    float(np.abs(arms["elbow_off_hinge"]).max()), float(np.abs(arms["elbow_twist"]).max() - ELBOW_TWIST_MAX),
                    float(np.abs(arms["shoulder_twist"]).max() - SHOULDER_TWIST_MAX))
        if worst > np.radians(0.1):
            sys.exit("joint limits: an arm joint is %.2f deg past a built-in limit" % np.degrees(worst))
    ca, ch = arms["arm_clear"], arms["hand_clear"]
    seg = ["upper arm", "upper arm", "elbow", "forearm", "forearm", "wrist"]
    inside = ca < 0                                              # the arm's centre line inside a body box
    clr = {"weight": a.arm_clear, "boxes": [{"name": n, "on": SMPL_NAMES[j], "size_m": np.round(2 * h, 3).tolist()} for n, j, _, h in boxes],
           "frames_arm_centre_line_inside_body_LR": [int(inside[:, :6].any(1).sum()), int(inside[:, 6:].any(1).sum())],
           "deepest_mm_LR": [round(-1000 * float(min(ca[:, :6].min(), 0)), 1), round(-1000 * float(min(ca[:, 6:].min(), 0)), 1)],
           "worst_frame_LR": [int(ca[:, :6].min(1).argmin()), int(ca[:, 6:].min(1).argmin())],
           "deepest_part_LR": [seg[int(ca[:, :6].min(0).argmin())], seg[int(ca[:, 6:].min(0).argmin())]],
           "frames_hand_inside_body_LR": [int((ch[:, :3] < 0).any(1).sum()), int((ch[:, 3:] < 0).any(1).sum())],
           "hand_deepest_mm_LR": [round(-1000 * float(min(ch[:, :3].min(), 0)), 1), round(-1000 * float(min(ch[:, 3:].min(), 0)), 1)]}
    report["arm_clearance"] = clr
    print("arms against the body's boxes (weight %g): centre line inside the body on %s frames (L, R), deepest %s mm at frames %s (%s); "
          "hand inside the body on %s frames, deepest %s mm"
          % (a.arm_clear, clr["frames_arm_centre_line_inside_body_LR"], clr["deepest_mm_LR"], clr["worst_frame_LR"], clr["deepest_part_LR"],
             clr["frames_hand_inside_body_LR"], clr["hand_deepest_mm_LR"]))
    elbow_axes = arms["elbow_axes"] if a.joint_limits == "on" else None
    moved = {SMPL_NAMES[i]: round(1000 * float(np.linalg.norm(off[i] - Hm["offsets"][i])), 1) for i in LEARN_OFFSETS}
    print("  %.0f s; fixed offsets moved from SMPL-X's (mm): %s" % (time.time() - t0, moved))
    Hm = human_rest(S, L_clip, offsets=off, fitted=Hm["fitted"])
    report["human"]["offsets_moved_mm"] = moved

    # ---- floor and table
    if np.isfinite(fb):
        floor_z, floor_src = -abs(fb), "stage 1.6 floor"
    else:
        feet = np.minimum(Gt[:, 10, 2], Gt[:, 11, 2])
        sole = Hm["sole"] - min(Hm["J"][10, 1], Hm["J"][11, 1])                  # sole below the foot joint at rest
        floor_z, floor_src = float(np.percentile(feet, 5) + sole), "from the feet [est]"
    tp = g["points"] @ RA.T + tA
    tlo, thi, n_near = table_from_points(tp, hand_wrist.reshape(-1, 3)[:, :2])
    print("table %s to %s m (%d tracked points on the plane); floor at z = %.3f (%s)" % (np.round(tlo, 2), np.round(thi, 2), n_near, floor_z, floor_src))
    report["scene"] = {"floor_z": floor_z, "floor_source": floor_src, "table_xy_lo": tlo.tolist(), "table_xy_hi": thi.tolist(),
                       "table_points": int(n_near)}

    # ---- objects
    objs = []
    if os.path.exists(R_ + "/" + a.poses):
        zp = np.load(R_ + "/" + a.poses)
        zpts = np.load(R_ + ("/obj_points_fit.npz" if a.poses in ("obj_pose_fit.npz", "obj_pose_final.npz") and os.path.exists(R_ + "/obj_points_fit.npz") else "/obj_points.npz"))   # the mask fit's own points
        sc = zp["mesh_scale"] if "mesh_scale" in zp.files else np.ones(len(zp["obj_ids"]))
        left_out = {x for x in a.leave_out.split(",") if x}
        for i, oid in enumerate(zp["obj_ids"]):
            if str(oid) in left_out:
                print("object %s: left out of the scene (--leave_out)" % oid); continue
            if not np.isfinite(zp["T_world_obj"][i]).all((1, 2)).any():   # a track dropped upstream (obj_drop_arms.py: a duplicate, an arm): no object
                print("object %s: no pose on any frame (dropped upstream); left out of the scene" % oid); continue
            j = list(zpts["obj_ids"]).index(oid)
            shape = stage7_objects.build(zpts["obj_points"][j] * sc[i], str(oid), out + "/assets")
            Tw = A[None] @ zp["T_world_obj"][i]
            okf = np.isfinite(Tw).all((1, 2))
            if not okf.all():                                   # hold the nearest posed frame
                good = np.where(okf)[0]
                for t in np.where(~okf)[0]:
                    Tw[t] = Tw[good[np.argmin(np.abs(good - t))]]
            Tw = smooth_object(Tw, a.smooth)
            objs.append(dict(id=str(oid), shape=shape, T=Tw))
            print("object %s: %s%s" % (oid, shape["kind"], (", " + shape["collision_how"]) if shape["kind"] == "mesh" else
                                       ", %s m" % np.round(shape["size"], 3).tolist()))
        report["objects"] = [{k: v for k, v in o["shape"].items() if k not in ("T_obj_geom", "visual", "collision")} for o in objs]

    # ---- write the model
    K = cg["cam_K"]; Wimg, Himg = meta["image_size"]
    fovy = float(np.degrees(2 * np.arctan(Himg / 2 / K[1, 1])))
    xml = out + "/scene.xml"
    write_scene(xml, hands=hands, human=human_xml(Hm, elbow_axes, boxes), objs=objs, table=(tlo, thi), floor_z=floor_z, cam_fovy=fovy, first=0)
    import mujoco
    m = mujoco.MjModel.from_xml_path(xml)
    d = mujoco.MjData(m)
    print("model: nq %d, nbody %d, ngeom %d, nskin %d, total object mass %s kg" %
          (m.nq, m.nbody, m.ngeom, m.nskin, [round(float(m.body_subtreemass[m.body(o["id"]).id]), 3) for o in objs]))

    # ---- reference qpos
    qpos = np.zeros((T, m.nq))
    qpos[:] = m.qpos0
    adr = lambda name: m.jnt_qposadr[m.joint(name).id]                             # noqa: E731
    a0 = adr("human_root")
    qpos[:, a0:a0 + 3] = root_p
    qpos[:, a0 + 3:a0 + 7] = quat_wxyz(Rloc[:, 0])
    for i in range(1, 22):
        if elbow_axes is not None and i in (18, 19):               # the hinge pair takes the solved angles as they are
            qpos[:, adr(SMPL_NAMES[i] + "_flex")] = arms["elbow_flex"][:, i - 18]
            qpos[:, adr(SMPL_NAMES[i] + "_twist")] = arms["elbow_twist"][:, i - 18]
            continue
        qpos[:, adr(SMPL_NAMES[i]):adr(SMPL_NAMES[i]) + 4] = quat_wxyz(Rloc[:, i])
    for h, side in enumerate(SIDES):
        pre = side.lower() + "h_"
        ar = adr(pre + "root")
        qpos[:, ar:ar + 3] = HJ[h][:, 0]
        qpos[:, ar + 3:ar + 7] = quat_wxyz(RH[h])
        pose = cg["hand_pose"][h].reshape(T, 15, 3)
        for j in range(1, 16):
            aj = adr(pre + MANO_NAMES[j])
            qpos[:, aj:aj + 4] = quat_wxyz(Rotation.from_rotvec(pose[:, j - 1]).as_matrix())
    for o in objs:
        ao = adr(o["id"] + "_root")
        qpos[:, ao:ao + 3] = o["T"][:, :3, 3]
        qpos[:, ao + 3:ao + 7] = quat_wxyz(o["T"][:, :3, :3])
    for j in range(m.njnt):                                      # one sign per quaternion over time (q and -q are the same turn)
        if m.jnt_type[j] in (mujoco.mjtJoint.mjJNT_BALL, mujoco.mjtJoint.mjJNT_FREE):
            aq = m.jnt_qposadr[j] + (3 if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE else 0)
            Q = qpos[:, aq:aq + 4]
            sgn = np.cumprod(np.r_[1.0, np.where((Q[1:] * Q[:-1]).sum(1) < 0, -1.0, 1.0)])
            qpos[:, aq:aq + 4] = Q * sgn[:, None]
    cam_pos = Tcam[:, :3, 3]
    cam_quat = quat_wxyz(Tcam[:, :3, :3])

    if floor_src.startswith("from the feet"):                  # floor under the human's lowest geometry, 5th percentile frame
        hb = [i for i in range(m.ngeom) if m.body(m.geom_bodyid[i]).name in SMPL_NAMES]
        low = np.zeros(T)
        for t in range(T):
            d.qpos[:] = qpos[t]
            mujoco.mj_kinematics(m, d)
            z = [d.geom_xpos[i][2] + d.geom_xmat[i].reshape(3, 3)[2] @ m.geom_aabb[i][:3]
                 - np.abs(d.geom_xmat[i].reshape(3, 3)[2]) @ m.geom_aabb[i][3:] for i in hb]
            low[t] = min(z)
        floor_z = float(np.percentile(low, 5))
        floor_src = "under the human's lowest geometry, 5th percentile frame [est]"
        write_scene(xml, hands=hands, human=human_xml(Hm, elbow_axes, boxes), objs=objs, table=(tlo, thi), floor_z=floor_z, cam_fovy=fovy, first=0)
        m = mujoco.MjModel.from_xml_path(xml)
        d = mujoco.MjData(m)
        print("floor moved to z = %.3f (%s); table top %.2f m above it" % (floor_z, floor_src, -floor_z))
        report["scene"].update(floor_z=floor_z, floor_source=floor_src)

    # ---- checks
    err = np.zeros((2, T, 21)); gap = np.zeros((2, T)); body_err = np.zeros((T, 22))
    pen = {"hand_object": np.zeros(T), "object_table": np.zeros(T), "object_object": np.zeros(T), "hand_table": np.zeros(T), "body_table_top": np.zeros(T)}
    top_id = m.geom("table_top").id
    pen_pairs = {}
    gid_kind = {}
    for gi in range(m.ngeom):
        b = m.body(m.geom_bodyid[gi]).name
        gid_kind[gi] = ("hand" if b[:3] in ("lh_", "rh_") else "obj" if any(b == o["id"] for o in objs)
                        else "table" if b == "table" or m.geom(gi).name == "floor" else "body" if b in SMPL_NAMES else "other")
    mocap = m.body("head_cam").mocapid[0]
    model_err = 0.0
    for t in range(T):
        d.qpos[:] = qpos[t]
        d.mocap_pos[mocap] = cam_pos[t]; d.mocap_quat[mocap] = cam_quat[t]
        mujoco.mj_forward(m, d)
        for h, side in enumerate(SIDES):
            pre = side.lower() + "h_"
            for k, src_j in enumerate(CLIP_FROM_MANO):
                p = d.site(pre + src_j[1] + "_tip").xpos if isinstance(src_j, tuple) else d.body(pre + MANO_NAMES[src_j]).xpos
                err[h, t, k] = np.linalg.norm(p - HJ[h][t, k])
            gap[h, t] = np.linalg.norm(d.site(SMPL_NAMES[WRIST[h]] + "_site").xpos - d.body(pre + "wrist").xpos)
        for i in range(22):
            body_err[t, i] = np.linalg.norm(d.body(SMPL_NAMES[i]).xpos - Jb[t, i])
            model_err = max(model_err, float(np.linalg.norm(d.body(SMPL_NAMES[i]).xpos - Gt[t, i])))
        for ci in range(d.ncon):
            con = d.contact[ci]
            k1, k2 = sorted([gid_kind[con.geom1], gid_kind[con.geom2]])
            key = {("hand", "obj"): "hand_object", ("obj", "table"): "object_table", ("obj", "obj"): "object_object",
                   ("hand", "table"): "hand_table"}.get((k1, k2))
            if (k1, k2) == ("body", "table") and top_id in (con.geom1, con.geom2):
                key = "body_table_top"
            if key and -con.dist > pen[key][t]:
                pen[key][t] = -con.dist
            if t == 0 and con.dist < -0.002:
                nm = tuple(sorted([m.body(m.geom_bodyid[con.geom1]).name, m.body(m.geom_bodyid[con.geom2]).name]))
                pen_pairs["%s / %s" % nm] = max(pen_pairs.get("%s / %s" % nm, 0), round(-1000 * con.dist, 1))
    print("the model's human joints sit %.3f mm at most from the solver's" % (1000 * model_err))
    if model_err > 1e-3:
        sys.exit("the MuJoCo human does not reproduce the solver's joints (%.1f mm): the model's joints and the solve disagree" % (1000 * model_err))
    report["model_against_solver_mm_max"] = round(1000 * model_err, 4)
    tips = [4, 8, 12, 16, 20]
    obs = src >= clipdata.OBSERVED_FROM
    rep_h = {}
    for h, side in enumerate(SIDES):
        rep_h[side] = {
            "joints_mm_p50_p99_max": np.round(1000 * np.percentile(np.delete(err[h], tips, 1), [50, 99, 100]), 2).tolist(),
            "tips_mm_p50_p99_max": np.round(1000 * np.percentile(err[h][:, tips], [50, 99, 100]), 2).tolist(),
            "human_wrist_gap_mm_observed_p50_p90_max": np.round(1000 * np.percentile(gap[h][obs[h]], [50, 90, 100]), 1).tolist() if obs[h].any() else None,
            "human_wrist_gap_mm_infilled_p50_p90_max": np.round(1000 * np.percentile(gap[h][~obs[h]], [50, 90, 100]), 1).tolist() if (~obs[h]).any() else None,
            "frames_gap_over_20mm": int((gap[h] > 0.02).sum()),
            "observed_frames_gap_over_50mm": int((gap[h][obs[h]] > 0.05).sum()), "observed_frames_gap_over_100mm": int((gap[h][obs[h]] > 0.1).sum()),
            "wrist_step_mm_p50_p99_max": np.round(1000 * np.percentile(np.linalg.norm(np.diff(HJ[h][:, 0], axis=0), axis=1), [50, 99, 100]), 1).tolist(),
            "frames_wrist_faster_than_1_5_m_s": int((np.linalg.norm(np.diff(HJ[h][:, 0], axis=0), axis=1) * fps > 1.5).sum()),
        }
        print("%s hand: joints %s mm, tips %s mm (p50/p99/max); human wrist to hand: observed %s, infilled %s mm (p50/p90/max); "
              "wrist step per frame %s mm, faster than 1.5 m/s on %d frames"
              % (side, rep_h[side]["joints_mm_p50_p99_max"], rep_h[side]["tips_mm_p50_p99_max"],
                 rep_h[side]["human_wrist_gap_mm_observed_p50_p90_max"], rep_h[side]["human_wrist_gap_mm_infilled_p50_p90_max"],
                 rep_h[side]["wrist_step_mm_p50_p99_max"], rep_h[side]["frames_wrist_faster_than_1_5_m_s"]))
    report["hands"] = rep_h
    be = {SMPL_NAMES[i]: round(1000 * float(np.median(body_err[bvalid, i])), 1) for i in range(22)}
    report["body_joint_error_mm_median"] = be
    print("human joints against the body solve (median mm): head %.0f, neck %.0f, elbows %.0f/%.0f, pelvis %.0f, knees %.0f/%.0f"
          % (be["Head"], be["Neck"], be["L_Elbow"], be["R_Elbow"], be["Pelvis"], be["L_Knee"], be["R_Knee"]))
    report["penetration_first_frame_mm"] = pen_pairs
    report["penetration_mm"] = {k: {"p50": round(1000 * float(np.median(v)), 1), "p90": round(1000 * float(np.percentile(v, 90)), 1),
                                    "max": round(1000 * float(v.max()), 1), "frames_over_5mm": int((v > 0.005).sum())} for k, v in pen.items()}
    print("first frame, pairs more than 2 mm into each other: %s" % (pen_pairs or "none"))
    for k, v in report["penetration_mm"].items():
        print("  %-14s deepest per frame: p50 %.1f, p90 %.1f, max %.1f mm; %d frames over 5 mm" % (k, v["p50"], v["p90"], v["max"], v["frames_over_5mm"]))

    np.savez_compressed(out + "/reference.npz", qpos=qpos, fps=fps, cam_pos=cam_pos, cam_quat=cam_quat,
                        joint_names=np.array([m.joint(i).name for i in range(m.njnt)]), hand_source=src,
                        human_wrist_gap=gap, A_gravity_from_clip=A)
    report["seconds"] = round(time.time() - t_start, 1)
    with open(out + "/report.json", "w") as fh:
        json.dump(report, fh, indent=1)
    print("wrote %s, reference.npz, report.json (%.0f s)" % (xml, time.time() - t_start))

    if a.video:
        render(m, d, qpos, cam_pos, cam_quat, R_ + "/video.mp4", out + "/playback.mp4", a.video_size, fps,
               centre=np.r_[(tlo + thi) / 2, 0.1], orbit=a.orbit)


def render(m, d, qpos, cam_pos, cam_quat, video, path, size, fps, centre, orbit=0.0):
    import cv2
    import mujoco
    Wv, Hv = size
    r = mujoco.Renderer(m, Hv, Wv)
    mocap = m.body("head_cam").mocapid[0]
    free = mujoco.MjvCamera()
    free.type = mujoco.mjtCamera.mjCAMERA_FREE
    free.lookat[:] = centre
    free.distance = 1.9
    free.elevation = -22
    opt = mujoco.MjvOption()
    opt_head = mujoco.MjvOption()
    opt_head.skingroup[1] = 0                                    # no head or hair of the human in its own head camera
    cap = cv2.VideoCapture(video)
    tmp = path + ".tmp.mp4"
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (3 * Wv, Hv))
    T = len(qpos)
    az0 = None
    for t in range(T):
        ok, im = cap.read()
        im = cv2.resize(im, (Wv, Hv)) if ok else np.zeros((Hv, Wv, 3), np.uint8)
        d.qpos[:] = qpos[t]
        d.mocap_pos[mocap] = cam_pos[t]; d.mocap_quat[mocap] = cam_quat[t]
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera="head_cam", scene_option=opt_head)
        a_ = r.render()[:, :, ::-1]
        if az0 is None:                                         # start behind and to the side of the person
            fwd = cam_pos[0][:2] - centre[:2]
            az0 = np.degrees(np.arctan2(fwd[1], fwd[0])) + 40
        free.azimuth = az0 + orbit * t / max(T - 1, 1)
        r.update_scene(d, camera=free, scene_option=opt)
        b_ = r.render()[:, :, ::-1]
        frame = np.concatenate([im, a_, b_], 1)
        for x, txt in ((10, "source %d" % t), (Wv + 10, "MuJoCo, head camera"), (2 * Wv + 10, "MuJoCo, outside")):
            cv2.putText(frame, txt, (x, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(frame, txt, (x, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 1, cv2.LINE_AA)
        vw.write(np.ascontiguousarray(frame))
    vw.release()
    cap.release()
    if shutil.which("ffmpeg") and subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                                                  "-crf", "22", "-movflags", "+faststart", path]).returncode == 0:
        os.remove(tmp)
    else:
        os.replace(tmp, path)
    print("wrote %s" % path)


if __name__ == "__main__":
    main()
