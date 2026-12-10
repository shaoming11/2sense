"""Stage 5.5: contact labels per fingertip from the hands and the object poses. PROPOSED. Runs on a Mac.

    python pipeline/contact_labels.py --clip <clip> --poses <object pose npz> --points obj_points.npz --out contact_labels.npz
                                      [--thr 0.010] [--gt <sequence folder with gt.npz and obj_gt.npz>]

A fingertip is in contact on a frame when it is within --thr of the nearest point on any object's
surface at that frame's pose. Fingertips are the five tip joints of the clip's hand (they sit on the
MANO mesh surface); the object surface is the sampled points of obj_points.npz, so the distance is
to the nearest sample (4,000 points per object: a few mm of slack on a large object).
Writes: tip_dist (2, T, 5) metres, NaN where the hand or every object has no pose; contact (2, T, 5);
object (2, T) index of the nearest object on that frame, -1 if none; thr.
--gt scores the per-hand label "any fingertip in contact" against the same rule on the true hands and
true object poses (precision, recall, F1) and reads ground truth for that only.
"""
import argparse, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

TIPS = [4, 8, 12, 16, 20]


def tip_dists(tips_cam, T_co, pts):
    """tips_cam (2, T, 5, 3); T_co (N, T, 4, 4); pts (N, P, 3) -> dist (2, T, 5), obj (2, T)."""
    T = tips_cam.shape[1]; d = np.full((2, T, 5), np.nan); who = np.full((2, T), -1)
    for t in range(T):
        best = np.full((2, 5), np.inf); bo = np.full(2, -1)
        for i in range(len(pts)):
            if t >= T_co.shape[1] or not np.isfinite(T_co[i, t]).all():
                continue
            P = pts[i][::2] @ T_co[i, t, :3, :3].T + T_co[i, t, :3, 3]
            for h in (0, 1):
                if np.isfinite(tips_cam[h, t]).all():
                    dd = np.linalg.norm(tips_cam[h, t][:, None] - P[None], axis=2).min(1)
                    if dd.min() < best[h].min():
                        bo[h] = i
                    best[h] = np.minimum(best[h], dd)
        for h in (0, 1):
            if np.isfinite(best[h]).all():
                d[h, t] = best[h]; who[h, t] = bo[h]
    return d, who


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--clip", required=True); ap.add_argument("--poses", required=True); ap.add_argument("--points", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--thr", type=float, default=0.010); ap.add_argument("--gt", default="")
    a = ap.parse_args()
    _, c = clipdata.load(a.clip); Tcw = np.linalg.inv(c["cam_T_world_cam"])
    tips = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], c["hand_joints"][:, :, TIPS]) + Tcw[None, :, None, :3, 3]
    po = np.load(a.poses); pts = np.load(a.points, allow_pickle=True)["obj_points"]
    if "mesh_scale" in po.files:                               # a point is drawn as pose @ (mesh_scale * point): the mask fit's size
        pts = np.stack([np.asarray(pts[i], float) * float(po["mesh_scale"][i]) if i < len(po["mesh_scale"]) else np.asarray(pts[i], float) for i in range(len(pts))])
    d, who = tip_dists(tips, po["T_cam_obj"], pts); con = d < a.thr
    np.savez_compressed(a.out, tip_dist=d, contact=con, object=who, thr=a.thr)
    print("hand-frames with a distance %d, with any fingertip in contact %d (%.0f%%)" % (np.isfinite(d).all(2).sum(), con.any(2).sum(), 100 * con.any(2).sum() / max(np.isfinite(d).all(2).sum(), 1)))
    if a.gt:
        gt = np.load(a.gt + "/gt.npz"); og = np.load(a.gt + "/obj_gt.npz", allow_pickle=True); G = gt["cam_T_cam_world"]
        tg = np.einsum("tij,htnj->htni", G[:, :3, :3], gt["hand_joints_world"][:, :, TIPS]) + G[None, :, None, :3, 3]
        dg, _ = tip_dists(tg, np.einsum("tij,otjk->otik", G, og["obj_T_world"]), og["obj_points"])
        ok = np.isfinite(dg).all(2); true = (dg < a.thr).any(2)[ok]; est = con.any(2)[ok]       # an estimate with no distance counts as no contact
        tp = (true & est).sum(); p, r = tp / max(est.sum(), 1), tp / max(true.sum(), 1)
        print("against true contact (%d hand-frames, %d in contact): precision %.2f, recall %.2f, F1 %.2f" % (ok.sum(), true.sum(), p, r, 2 * p * r / max(p + r, 1e-9)))


if __name__ == "__main__":
    main()
