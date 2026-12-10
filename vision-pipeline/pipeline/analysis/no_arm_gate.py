"""The no-forearm test (arm mask small, no detector shows the hand) against truly out-of-picture hand-frames.
    python no_arm_gate.py <seq folder> <clip> <clip with hand_steady.npz> <arm masks npz>"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, clipdata
d, cl, st, am = sys.argv[1:5]
G = np.load(os.path.join(d, "occl_gt.npz")); iv = G["inview"]
A = np.load(os.path.join(d, am), allow_pickle=True)["masks"]; area = A.reshape(2, A.shape[1], -1).sum(2)
sh = np.load(os.path.join(d, st, "hand_steady.npz"))["shown"]
m, c = clipdata.load(os.path.join(d, cl)); J = c["hand_joints"]; n = min(J.shape[1], area.shape[1])
est = np.isfinite(J[:, :n]).all((2, 3)); iv = iv[:, :n]; area = area[:, :n]; sh = sh[:, :n]
out = iv < 0.1; print("hand-frames with an estimate %d; truly out of the picture %d, fully in %d" % (est.sum(), (est & out).sum(), (est & (iv > 0.9)).sum()))
for th in [0, 500, 1500, 3000, 6000]:
    pred = est & (area <= th) & ~sh; tp = (pred & out).sum()
    print("  arm mask <= %5d px and not shown: flagged %4d, truly out %4d (precision %.2f, recall %.2f), of them truly fully in view %d" % (th, pred.sum(), tp, tp / max(pred.sum(), 1), tp / max((est & out).sum(), 1), (pred & (iv > 0.9)).sum()))
