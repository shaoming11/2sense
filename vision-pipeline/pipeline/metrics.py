"""Hand joint error metrics. Numpy only.

Definitions follow the FreiHAND evaluation code that the DexYCB toolkit (and HaWoR's
fork of it) calls, so numbers from here can be compared with published ones:

  PA-MPJPE   error after the best similarity fit of the prediction to the ground
             truth (translation, scale, and an ORTHOGONAL matrix). FreiHAND uses
             scipy's orthogonal_procrustes, which allows a reflection, so a
             mirrored hand can score well. `allow_reflection=False` gives the
             strict version (rotations only); report both when it matters.
  RR-MPJPE   root-relative: both hands moved so joint 0 (the wrist) is at the
             origin, nothing else. Units and mirroring errors show up here.
  AUC        area under the PCK curve (share of joints within a threshold) for
             thresholds from 0 to 50 mm in 100 steps, normalised to 0..1.

All means are "mean over joints of the per-joint mean over frames", as FreiHAND's
EvalUtil computes them. With every joint present in every frame that equals the
plain mean.

Inputs are (N, J, 3) arrays in millimetres.
"""
import numpy as np

AUC_MIN_MM = 0.0
AUC_MAX_MM = 50.0
AUC_STEPS = 100


def procrustes_align(gt, pred, allow_reflection=True):
    """Fit pred (N, J, 3) to gt (N, J, 3), one similarity transform per frame."""
    gt = np.asarray(gt, dtype=np.float64)
    pred = np.asarray(pred, dtype=np.float64)
    t1 = gt.mean(axis=1, keepdims=True)
    t2 = pred.mean(axis=1, keepdims=True)
    a = gt - t1
    b = pred - t2
    s1 = np.linalg.norm(a, axis=(1, 2), keepdims=True) + 1e-8
    s2 = np.linalg.norm(b, axis=(1, 2), keepdims=True) + 1e-8
    a = a / s1
    b = b / s2
    # Orthogonal R minimising |b R - a|  (per frame): R = U V^T from SVD of b^T a.
    u, w, vt = np.linalg.svd(np.einsum("nji,njk->nik", b, a))
    if not allow_reflection:
        d = np.sign(np.linalg.det(np.einsum("nij,njk->nik", u, vt)))
        u = u.copy()
        w = w.copy()
        u[:, :, -1] *= d[:, None]
        w[:, -1] *= d
    r = np.einsum("nij,njk->nik", u, vt)
    scale = w.sum(axis=1)[:, None, None]
    return np.einsum("nji,nik->njk", b, r) * scale * s1 + t1


def per_joint_error(gt, pred):
    """Euclidean distance per frame and joint, (N, J)."""
    return np.linalg.norm(np.asarray(gt, dtype=np.float64) - np.asarray(pred, dtype=np.float64), axis=2)


def mean_and_auc(err):
    """err (N, J) in mm -> (mean error in mm, AUC in 0..1), FreiHAND's way."""
    thresholds = np.linspace(AUC_MIN_MM, AUC_MAX_MM, AUC_STEPS)
    mean = err.mean(axis=0).mean()
    pck = (err[None, :, :] <= thresholds[:, None, None]).mean(axis=1)      # (steps, J)
    trapezoid = getattr(np, "trapezoid", None) or np.trapz              # numpy 2 renamed it
    auc = trapezoid(pck, thresholds, axis=0) / (AUC_MAX_MM - AUC_MIN_MM)  # (J,)
    return float(mean), float(auc.mean())


def hand_joint_scores(gt, pred):
    """All the rows for one set of frames. gt, pred: (N, 21, 3) in mm."""
    gt = np.asarray(gt, dtype=np.float64)
    pred = np.asarray(pred, dtype=np.float64)
    out = {"frames": int(len(gt))}
    if len(gt) == 0:
        return out
    out["pa_mpjpe"], out["pa_auc"] = mean_and_auc(per_joint_error(gt, procrustes_align(gt, pred)))
    out["pa_mpjpe_no_reflection"], _ = mean_and_auc(
        per_joint_error(gt, procrustes_align(gt, pred, allow_reflection=False)))
    out["rr_mpjpe"], out["rr_auc"] = mean_and_auc(
        per_joint_error(gt - gt[:, :1], pred - pred[:, :1]))
    out["abs_mpjpe"], out["abs_auc"] = mean_and_auc(per_joint_error(gt, pred))
    return out
