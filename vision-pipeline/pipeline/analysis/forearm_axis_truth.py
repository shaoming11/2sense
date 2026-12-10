"""Is the forearm axis hand_steady.py fits to the arm mask the real forearm? [bench, ARCTIC: needs body_gt.npz]

The truth is the capture's own elbow and wrist (body_gt.npz body_joints_world, SMPL-X joints 18/19 elbows; gt.npz hand
wrists), projected into the picture. For every hand-frame hand_steady treated as hidden:
  - forearm in the picture: at least --min_px of the true elbow-to-wrist line lies inside the picture. An axis is wanted.
  - forearm not in the picture: less than that. No axis is wanted (the user's rule: no forearm in view, no hand drawn).
Reports, per clip folder: of the wanted axes, how many were fitted, the angle between the fitted axis and the true forearm
(direction counts: 180 is an axis pointing from hand to elbow), the true wrist's distance across the axis and along it from
the axis's end; and how many axes were fitted where no forearm is in view.

  python forearm_axis_truth.py <root> <clipdir,clipdir,...> <seq> [<seq> ...] [--arm_masks arm_masks2.npz] [--rows out.json]
"""
import sys, os, json, argparse, numpy as np


def proj(p, T, K):
    q = p @ T[:3, :3].T + T[:3, 3]
    return q[:2] / q[2] * [K[0, 0], K[1, 1]] + K[:2, 2], q[2]


def true_forearm(B, HJ, Tg, Kg, h, t, W, H):
    """-> (elbow_uv, wrist_uv, px of the line inside the picture) or None"""
    pe, pw = B[t, 18 + h], HJ[h, t, 0]
    w_, zw = proj(pw, Tg[t], Kg[t])
    if zw <= 0.02 or not np.isfinite(w_).all() or not np.isfinite(pe).all():
        return None
    e_, ze = proj(pe, Tg[t], Kg[t])
    if ze <= 0.02:                                                         # elbow behind the camera: stop the line just in front of it
        qe = pe @ Tg[t, :3, :3].T + Tg[t, :3, 3]; qw = pw @ Tg[t, :3, :3].T + Tg[t, :3, 3]
        e_, _ = proj(pe + (0.05 - qe[2]) / (qw[2] - qe[2]) * (pw - pe), Tg[t], Kg[t])
    L = np.linalg.norm(w_ - e_)
    pts = e_ + np.linspace(0, 1, 200)[:, None] * (w_ - e_)
    vis = ((pts[:, 0] >= 0) & (pts[:, 0] < W) & (pts[:, 1] >= 0) & (pts[:, 1] < H)).mean() * L
    return e_, w_, float(vis)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("root"); ap.add_argument("clips"); ap.add_argument("seqs", nargs="+")
    ap.add_argument("--min_px", type=float, default=60.0); ap.add_argument("--rows", default=""); ap.add_argument("--size", default="840x600")
    a = ap.parse_args(); W, H = [int(x) for x in a.size.split("x")]
    allrows = []
    for c in a.clips.split(","):
        rows = []
        for s in a.seqs:
            d = os.path.join(a.root, s); f = os.path.join(d, c, "hand_steady.npz")
            if not os.path.exists(f):
                continue
            g = np.load(os.path.join(d, "gt.npz")); Tg, Kg, HJ = g["cam_T_cam_world"], g["cam_K"], g["hand_joints_world"]
            B = np.load(os.path.join(d, "body_gt.npz"), allow_pickle=True)["body_joints_world"]
            if len(B) != len(Tg):
                B = B[g["frame_ids"]] if g["frame_ids"].max() < len(B) else B[:len(Tg)]
            S = np.load(f); hid, LA, LE = S["hidden"], S["line_angle"], S["line_end"]
            outp = S["out_of_picture"] if "out_of_picture" in S.files else np.zeros_like(hid)
            for h in range(2):
                for t in np.where(hid[h])[0]:
                    tf = true_forearm(B, HJ, Tg, Kg, h, t, W, H)
                    if tf is None:
                        continue
                    e_, w_, vis = tf; r = dict(clip=c, s=s, h=h, t=int(t), vis=vis, axis=bool(np.isfinite(LA[h, t])), out=bool(outp[h, t]))
                    if r["axis"]:
                        d_ = (w_ - e_) / (np.linalg.norm(w_ - e_) + 1e-9); u = np.array([np.cos(LA[h, t]), np.sin(LA[h, t])]); nn = np.array([-u[1], u[0]])
                        r.update(ang=float(np.degrees(np.arccos(np.clip(u @ d_, -1, 1)))), perp=float(abs((w_ - LE[h, t]) @ nn)), along=float((w_ - LE[h, t]) @ u))
                    rows.append(r)
        allrows += rows
        print("== %s" % c)
        for name, sel in [("all", rows)] + [(s[:3], [r for r in rows if r["s"] == s]) for s in a.seqs]:
            want = [r for r in sel if r["vis"] >= a.min_px]; no = [r for r in sel if r["vis"] < a.min_px]
            got = [r for r in want if r["axis"]]; bad = [r for r in no if r["axis"]]
            if not sel:
                continue
            ang = np.array([r["ang"] for r in got]); pe = np.array([r["perp"] for r in got]); al = np.array([r["along"] for r in got])
            q = lambda x, p: float(np.percentile(x, p)) if len(x) else float("nan")
            print("  %-4s forearm in picture: %4d hand-frames, axis on %4d | off the true forearm: median %5.1f  p75 %5.1f  p90 %5.1f deg, over 30 deg %3.0f%% | true wrist across the axis: median %3.0f p75 %3.0f px; past its end: median %4.0f px"
                  % (name, len(want), len(got), q(ang, 50), q(ang, 75), q(ang, 90), 100 * (ang > 30).mean() if len(ang) else float("nan"), q(pe, 50), q(pe, 75), q(al, 50)))
            print("       no forearm in picture: %4d hand-frames, axis on %4d (wanted 0), of them called out of picture %d; without an axis and called out of picture %d"
                  % (len(no), len(bad), sum(r["out"] for r in bad), sum(r["out"] for r in no if not r["axis"])))
    if a.rows:
        json.dump(allrows, open(a.rows, "w"))


if __name__ == "__main__":
    main()
