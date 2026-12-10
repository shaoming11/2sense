"""Stage 6.4 and 3.3: tie the body's wrists to the hand solve, and take elbows from the image when seen. PROPOSED, version 0.

    python pipeline/wrist_body_tie.py --clip <final clip> --body body_in/joints.npz --out body_tied.npz \
        [--elbows2d elbows2d.npz] [--frames <npy: clip frame index of each body frame>] [--gt <sequence folder>]

The body solve (stage 3) was given the hand solve's wrists but does not land on them exactly. Per arm
per frame, with the body's shoulder kept:
  * the wrist goes to the hand solve's wrist (clip hand_joints[:, :, 0]) when that hand has one;
  * the elbow is re-solved with the body's own upper-arm and forearm lengths (two-bone IK): it stays on
    the circle of points at those lengths from shoulder and wrist, at the angle nearest
      - the 3D point on the camera ray through the detected 2D elbow that is one forearm from the
        wrist (row 3.3), when --elbows2d has that elbow on that frame with score >= 0.5, else
      - the body solve's own elbow.
  * if the wrist is farther from the shoulder than the arm is long, the arm is straightened towards it
    and the wrist is left where the hand solve put it (the gap is reported).
Body joints come in the body solve's world and are written in the clip's world (--frame gives the transform), SMPL order (16/17 shoulders, 18/19 elbows, 20/21 wrists, left first).
--elbows2d: npz with elbow_xy (T, 2, 2) pixels and elbow_score (T, 2), left then right (box/components/rtmw).
--gt prints the wrist gap before the tie and the elbow error before and after.
"""
import argparse, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

SH, EL, WR = (16, 17), (18, 19), (20, 21)


def ik_elbow(s, w, l1, l2, target):
    """Elbow at l1 from s and l2 from w, nearest to target. Returns elbow, reachable."""
    d = w - s; D = np.linalg.norm(d)
    if D < 1e-6:
        return target, False
    u = d / D
    if D >= l1 + l2 - 1e-6:
        return s + u * l1 * D / (l1 + l2), False
    x = (l1 ** 2 - l2 ** 2 + D ** 2) / (2 * D); r = np.sqrt(max(l1 ** 2 - x ** 2, 0.0)); c = s + u * x
    v = target - c; v -= u * (v @ u); n = np.linalg.norm(v)
    if n < 1e-6:
        v = np.cross(u, [0, 0, 1.0]); n = np.linalg.norm(v)
    return c + v / n * r, True


def ray_sphere(o, dvec, c, r, near):
    """Points on the ray o + t dvec at distance r from c; the one nearest `near`. None if the ray misses."""
    dvec = dvec / np.linalg.norm(dvec); oc = o - c; b = oc @ dvec; disc = b * b - (oc @ oc - r * r)
    if disc < 0:
        return None
    ts = [t for t in (-b - np.sqrt(disc), -b + np.sqrt(disc)) if t > 0.05]
    if not ts:
        return None
    pts = [o + t * dvec for t in ts]
    return min(pts, key=lambda p: np.linalg.norm(p - near))


def run(a):
    _, c = clipdata.load(a.clip); b = np.load(a.body, allow_pickle=True); J = b["joints"].astype(float).copy(); n = len(J)
    if a.frame:                                      # the body solve's world is M @ the clip's world (body_inputs*.py): bring it back
        Mi = np.linalg.inv(np.load(a.frame, allow_pickle=True)["M"]); J = J @ Mi[:3, :3].T + Mi[:3, 3]
    fr = np.load(a.frames) if a.frames else np.arange(n); Twc = c["cam_T_world_cam"]; K = c["cam_K"]; Kinv = np.linalg.inv(K)
    e2 = np.load(a.elbows2d) if a.elbows2d else None
    out = J.copy(); gap = np.full((n, 2), np.nan); used_img = np.zeros((n, 2), bool); unreachable = 0
    for i, t in enumerate(fr):
        if t >= len(Twc):
            continue
        for h in (0, 1):
            s, e, w = J[i, SH[h]], J[i, EL[h]], J[i, WR[h]]; l1, l2 = np.linalg.norm(e - s), np.linalg.norm(w - e)
            hw = c["hand_joints"][h, t, 0]
            if not np.isfinite(hw).all():
                continue
            gap[i, h] = np.linalg.norm(hw - w); target = e
            if e2 is not None and t < len(e2["elbow_score"]) and e2["elbow_score"][t, h] >= 0.5:
                ray = Twc[t, :3, :3] @ (Kinv @ np.array([*e2["elbow_xy"][t, h], 1.0]))
                p = ray_sphere(Twc[t, :3, 3], ray, hw, l2, e)
                if p is not None:
                    target = p; used_img[i, h] = True
            el, ok = ik_elbow(s, hw, l1, l2, target); unreachable += not ok
            out[i, EL[h]] = el; out[i, WR[h]] = hw
    np.savez_compressed(a.out, joints=out, frame_valid=b["frame_valid"], wrist_gap_m=gap, elbow_from_image=used_img)
    print("arms tied: %d; wrist gap before the tie: median %.0f mm; elbows from the image on %d arm-frames; out of reach on %d" % (
        np.isfinite(gap).sum(), 1000 * np.nanmedian(gap), used_img.sum(), unreachable))
    if a.gt:
        g = np.load(a.gt + "/body_gt.npz", allow_pickle=True)["body_joints_world"]; G = np.load(a.gt + "/gt.npz")["cam_T_cam_world"]; Tcw = np.linalg.inv(Twc)
        ok = [(i, t) for i, t in enumerate(fr) if t < len(G) and t < len(Twc)]; ii = np.array([x[0] for x in ok]); tt = np.array([x[1] for x in ok])
        tc = np.einsum("tij,tnj->tni", G[tt, :3, :3], g[tt][:, list(EL)]) + G[tt, None, :3, 3]
        for name, X in (("before", J), ("after", out)):
            ec = np.einsum("tij,tnj->tni", Tcw[tt, :3, :3], X[ii][:, list(EL)]) + Tcw[tt, None, :3, 3]
            print("  elbow error, camera frame, %s the tie: mean %.0f mm" % (name, 1000 * np.linalg.norm(ec - tc, axis=2).mean()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("clip", "body", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--elbows2d", default=""); ap.add_argument("--frames", default=""); ap.add_argument("--gt", default=""); ap.add_argument("--frame", default="", help="frame.npz written next to the body inputs (holds M)")
    run(ap.parse_args())
