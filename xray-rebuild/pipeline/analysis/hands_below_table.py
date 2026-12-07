"""Hands under the table: how often, whether truth is there too, and whether sliding the hand along its
viewing ray until it clears the table brings it closer to truth. Test before building (Proposed).

    python pipeline/analysis/hands_below_table.py <run> [<run> ...] [--clip clip_final_mano] [--margin 0.01]

Found while building stage 7 (stage7_scene.py): on sweep 2 scene_01 O001 6713 both hands are detected
resting on the table at frame 150, and the clip puts them 5 to 10 cm under the table plane.

Per hand per frame, in the clip's gravity frame (regravity_clip.frame_from_plane, table at z = 0):
  * below = the lowest of the 21 joints is more than --margin under the plane;
  * truth height = the true joints moved into the camera frame (gt cam_T_cam_world), then into the gravity
    frame through the ESTIMATED camera, so it is the true hand against our own table;
  * slide = the whole hand moved along its wrist's viewing ray, towards the camera, until its lowest joint
    is on the plane, for every hand under it (so the slide is continuous), capped at 0.3 m, none where
    the ray rises less than 0.2 (stage7_scene.hands_above_table); the wrist stays on its ray;
  * error = mean joint distance to truth in the camera frame (no alignment), before and after the slide.
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import clipdata  # noqa: E402
from regravity_clip import frame_from_plane  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("runs", nargs="+")
ap.add_argument("--clip", default="clip_final_mano")
ap.add_argument("--margin", type=float, default=0.01)
a = ap.parse_args()

for R_ in a.runs:
    R_ = R_.rstrip("/")
    _, c = clipdata.load(R_ + "/" + a.clip)
    g = np.load(R_ + "/gravity_tracks.npz")
    gt = np.load(R_ + "/gt/gt.npz")
    Tw = c["cam_T_world_cam"]; T = len(Tw)
    A = frame_from_plane(g["up_world_fused"], float(g["plane_d_world"]), Tw[0])
    Tg = A @ Tw                                                       # camera -> gravity frame
    Tcg = np.linalg.inv(Tg)
    print("== %s (%d frames)" % (os.path.basename(R_), T))
    rows = []
    for h, side in enumerate(("left", "right")):
        J = c["hand_joints"][h] @ A[:3, :3].T + A[:3, 3]             # (T, 21, 3) gravity frame
        Jc_true = np.einsum("tij,tkj->tki", gt["cam_T_cam_world"][:T, :3, :3], gt["hand_joints_world"][h][:T]) + gt["cam_T_cam_world"][:T, None, :3, 3]
        Jg_true = np.einsum("tij,tkj->tki", Tg[:, :3, :3], Jc_true) + Tg[:, None, :3, 3]
        ok = np.isfinite(J).all((1, 2)) & np.isfinite(Jc_true).all((1, 2))
        low = J[..., 2].min(1)
        below = ok & (low < -a.margin)
        C = Tg[:, :3, 3]
        u = C - J[:, 0]; u /= np.linalg.norm(u, axis=1, keepdims=True)
        lam = np.where(ok & (low < 0) & (u[:, 2] >= 0.2), np.minimum(-low / np.maximum(u[:, 2], 0.2), 0.3), 0.0)
        Js = J + lam[:, None, None] * u[:, None, :]
        toc = lambda X: np.einsum("tij,tkj->tki", Tcg[:, :3, :3], X) + Tcg[:, None, :3, 3]   # noqa: E731
        e0 = np.linalg.norm(toc(J) - Jc_true, axis=-1).mean(1) * 1000
        e1 = np.linalg.norm(toc(Js) - Jc_true, axis=-1).mean(1) * 1000
        obs = c["hand_source"][h] >= clipdata.OBSERVED_FROM
        tl = Jg_true[..., 2].min(1)
        for name, m in (("observed", below & obs), ("infilled", below & ~obs)):
            if m.sum() == 0:
                print("  %-5s %-8s below the table on 0 frames" % (side, name))
                continue
            print("  %-5s %-8s below on %3d of %3d frames: lowest joint %.0f mm under (median), truth's lowest %+.0f mm (median, %.0f%% of them above -%d mm); "
                  "slid %.0f mm; error to truth %.0f -> %.0f mm (median), better on %.0f%%"
                  % (side, name, m.sum(), (ok & (obs if name == "observed" else ~obs)).sum(), -1000 * np.median(low[m]), 1000 * np.median(tl[m]),
                     100 * np.mean(tl[m] > -a.margin), 1000 * a.margin, 1000 * np.median(lam[m]), np.median(e0[m]), np.median(e1[m]), 100 * np.mean(e1[m] < e0[m])))
        rows.append((below & ok, e0, e1, ok))
    allb = np.concatenate([r[0] for r in rows]); e0 = np.concatenate([r[1] for r in rows]); e1 = np.concatenate([r[2] for r in rows])
    allok = np.concatenate([r[3] for r in rows])
    print("  all hand-frames: error to truth mean %.1f -> %.1f mm; on the below frames %.0f -> %.0f mm (mean)"
          % (e0[allok].mean(), e1[allok].mean(), e0[allb].mean() if allb.any() else np.nan, e1[allb].mean() if allb.any() else np.nan))
