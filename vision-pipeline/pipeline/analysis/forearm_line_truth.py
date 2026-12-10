"""On truly hidden hand-frames (occl_gt.npz): the true and the drawn hand against the forearm's line from arm_masks.py.
    python forearm_line_truth.py <ARCTIC seq folder> <clip> <arm masks npz>"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, clipdata
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); from hand_steady import arm_line
d, cl, am = sys.argv[1], sys.argv[2], sys.argv[3]
g = np.load(os.path.join(d, "gt.npz")); G = np.load(os.path.join(d, "occl_gt.npz")); tr = (G["inview"] > 0.9) & (G["occl"] >= 0.8)
AM = np.load(os.path.join(d, am), allow_pickle=True)["masks"]
m, c = clipdata.load(os.path.join(d, cl)); K = np.asarray(c["cam_K"]); Tcw = np.linalg.inv(c["cam_T_world_cam"]); J = c["hand_joints"]
def uvc(X, t): q = X @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; return q[:, :2] / q[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
def uvg(X, t): Tg = g["cam_T_cam_world"][t]; Kg = g["cam_K"][t]; q = X @ Tg[:3, :3].T + Tg[:3, 3]; return q[:, :2] / q[:, 2:] * [Kg[0, 0], Kg[1, 1]] + Kg[:2, 2]
rows = []
for h in range(2):
    for t in np.where(tr[h])[0]:
        gu = uvg(g["hand_joints_world"][h, t], t); du = uvc(J[h, t], t) if np.isfinite(J[h, t]).all() else None
        r = arm_line(AM[h, t], gu[0], 1500, 2.0)
        if r is None or du is None: continue
        ang, end = r; u = np.array([np.cos(ang), np.sin(ang)]); nperp = np.array([-u[1], u[0]])
        def rel(p): return (p - end) @ u, abs((p - end) @ nperp)
        dirang = lambda P: np.degrees(np.arctan2(*(P[9] - P[0])[::-1]))
        da = lambda x, y: abs((x - y + 180) % 360 - 180)
        rows.append([*rel(gu[0]), *rel(du[0]), da(dirang(gu), np.degrees(ang)), da(dirang(du), np.degrees(ang)), da(dirang(gu), dirang(du)), np.linalg.norm(gu[0] - du[0])])
R = np.array(rows)
print("truly hidden hand-frames with a forearm line:", len(R))
for i, nm in enumerate(["true wrist: along past the arm's end px", "true wrist: off the line px", "Dyn wrist: along px", "Dyn wrist: off the line px",
                        "true hand dir vs line, deg", "Dyn hand dir vs line, deg", "true vs Dyn hand dir, deg", "true vs Dyn wrist px"]):
    print("  %-42s median %6.1f  p25 %6.1f  p75 %6.1f" % (nm, np.median(R[:, i]), np.percentile(R[:, i], 25), np.percentile(R[:, i], 75)))
