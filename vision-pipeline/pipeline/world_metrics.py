"""World-frame hand and camera metrics. Numpy only. Inputs in metres, outputs in millimetres.

W-MPJPE and WA-MPJPE cut a clip into 100-frame segments and, per segment and per hand,
fit the predicted joints onto the ground truth before measuring:

  W-MPJPE    the fit uses only the segment's first two frames, so drift over the
             segment shows up
  WA-MPJPE   the fit uses the whole segment, so only the trajectory's shape is judged

Two kinds of fit are reported, because they answer different questions:

  rigid       rotation and translation only. A prediction at the wrong metric scale
              is penalised. This is what "is the hand in the right place, in metres"
              needs, and it is what research/defining-metrics.md describes.
  similarity  rotation, translation AND one scale factor. Published W-/WA-MPJPE
              numbers in the SLAHMR / TRAM / HaWoR line are believed to use this
              [est: from memory of those repos' eval code, not re-read]. Use this
              column when comparing with a paper, the rigid one for our own claims.

A segment needs at least two frames where both prediction and ground truth exist.
"""
import numpy as np

SEGMENT = 100


def fit(src, dst, with_scale):
    """Least-squares transform taking src (N, 3) onto dst (N, 3). Returns (s, R, t)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    a, b = src - mu_s, dst - mu_d
    u, w, vt = np.linalg.svd(b.T @ a / len(src))
    d = np.sign(np.linalg.det(u @ vt))
    D = np.diag([1.0, 1.0, d])
    R = u @ D @ vt
    s = (w * np.diag(D)).sum() / (a ** 2).sum() * len(src) if with_scale else 1.0
    return s, R, mu_d - s * R @ mu_s


def apply(s, R, t, pts):
    return s * pts @ R.T + t


def segment_errors(gt, pred, first_frames=None, with_scale=False):
    """gt, pred (T, J, 3) with NaN rows where missing. Returns per-frame error (T,) in mm, NaN where unscored."""
    T = len(gt)
    out = np.full(T, np.nan)
    ok = np.isfinite(gt).all(axis=(1, 2)) & np.isfinite(pred).all(axis=(1, 2))
    for a in range(0, T, SEGMENT):
        idx = np.arange(a, min(a + SEGMENT, T))[ok[a:a + SEGMENT]]
        if len(idx) < 2:
            continue
        use = idx[:first_frames] if first_frames else idx
        s, R, t = fit(pred[use].reshape(-1, 3), gt[use].reshape(-1, 3), with_scale)
        aligned = apply(s, R, t, pred[idx].reshape(-1, 3)).reshape(len(idx), -1, 3)
        out[idx] = np.linalg.norm(aligned - gt[idx], axis=2).mean(axis=1) * 1000.0
    return out


def accel_errors(gt, pred):
    """Acceleration error per frame (T,), mm/frame^2: the jitter metric.

    Per segment the prediction is fitted rigidly onto the ground truth (whole
    segment), then the second difference over three consecutive frames is compared.
    The fit only brings the two world frames into line; a rigid move does not
    change an acceleration's size.
    """
    T = len(gt)
    out = np.full(T, np.nan)
    ok = np.isfinite(gt).all(axis=(1, 2)) & np.isfinite(pred).all(axis=(1, 2))
    for a in range(0, T, SEGMENT):
        b = min(a + SEGMENT, T)
        idx = np.arange(a, b)[ok[a:b]]
        if len(idx) < 3:
            continue
        _, R, _ = fit(pred[idx].reshape(-1, 3), gt[idx].reshape(-1, 3), False)
        p = pred[a:b] @ R.T
        acc_p = p[2:] - 2 * p[1:-1] + p[:-2]
        acc_g = gt[a + 2:b] - 2 * gt[a + 1:b - 1] + gt[a:b - 2]
        triple = ok[a:b][2:] & ok[a:b][1:-1] & ok[a:b][:-2]
        e = np.linalg.norm(acc_p - acc_g, axis=2).mean(axis=1) * 1000.0
        out[a + 1:b - 1][triple] = e[triple]
    return out


def fill_errors(gt, pred, observed):
    """Error on frames the candidate did NOT see, after a rigid fit on the frames it did. (T,) mm.

    Per 100-frame segment: the prediction is fitted onto the ground truth using only
    the observed frames, and the error is read on the other frames that have an
    estimate. This is the fill's error with the candidate's own world-frame offset
    taken out, and without letting the fill's frames help the fit. A segment needs
    at least two observed frames.
    """
    T = len(gt)
    out = np.full(T, np.nan)
    ok = np.isfinite(gt).all(axis=(1, 2)) & np.isfinite(pred).all(axis=(1, 2))
    for a in range(0, T, SEGMENT):
        seg = np.arange(a, min(a + SEGMENT, T))
        use = seg[ok[seg] & observed[seg]]
        score = seg[ok[seg] & ~observed[seg]]
        if len(use) < 2 or len(score) == 0:
            continue
        s, R, t = fit(pred[use].reshape(-1, 3), gt[use].reshape(-1, 3), False)
        aligned = apply(s, R, t, pred[score].reshape(-1, 3)).reshape(len(score), -1, 3)
        out[score] = np.linalg.norm(aligned - gt[score], axis=2).mean(axis=1) * 1000.0
    return out


def world_hand_rows(gt, pred):
    """Per-frame W- and WA-MPJPE for one hand, both fits. gt, pred (T, 21, 3) metres."""
    return {
        "w_rigid": segment_errors(gt, pred, first_frames=2, with_scale=False),
        "wa_rigid": segment_errors(gt, pred, with_scale=False),
        "w_sim": segment_errors(gt, pred, first_frames=2, with_scale=True),
        "wa_sim": segment_errors(gt, pred, with_scale=True),
        "acc": accel_errors(gt, pred),
    }


def camera_rows(gt_T_world_cam, pred_T_world_cam):
    """Camera trajectory error over the whole clip. Both (T, 4, 4), camera to world."""
    g = gt_T_world_cam[:, :3, 3]
    p = pred_T_world_cam[:, :3, 3]
    out = {"path_length_m": float(np.linalg.norm(np.diff(g, axis=0), axis=1).sum())}
    for name, with_scale in (("rigid", False), ("sim", True)):
        s, R, t = fit(p, g, with_scale)
        e = np.linalg.norm(apply(s, R, t, p) - g, axis=1) * 1000.0
        out["ate_%s_mm" % name] = float(np.sqrt((e ** 2).mean()))
        if with_scale:
            out["scale_pred_to_gt"] = float(s)     # 1.0 = the predicted trajectory is the right size
    # Relative rotation error between consecutive frames, degrees per frame.
    def rel(Tm):
        return np.einsum("tij,tjk->tik", Tm[:-1, :3, :3].transpose(0, 2, 1), Tm[1:, :3, :3])
    d = np.einsum("tij,tjk->tik", rel(gt_T_world_cam).transpose(0, 2, 1), rel(pred_T_world_cam))
    ang = np.degrees(np.arccos(np.clip((np.trace(d, axis1=1, axis2=2) - 1) / 2, -1, 1)))
    out["rot_rel_deg_per_frame"] = float(ang.mean())
    return out
