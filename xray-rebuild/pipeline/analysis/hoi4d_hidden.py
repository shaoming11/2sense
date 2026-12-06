"""HOI4D: which sequences have a hand inside the picture but hidden? Truth only. PROPOSED.

    python pipeline/analysis/hoi4d_hidden.py --root ~/xray-data/hoi4d --mano <MANO models folder> [--out hoi4d_hidden.csv] [--limit N]

HOI4D (CC BY-NC 4.0) gives, per sequence, MANO hand poses in the camera frame (Hand_pose/handpose_{right,left}_hand/
<seq>/<frame>.pickle; manopth with use_pca=False, flat_hand_mean=True, translation added after: our mano_torch gives
the same, our joints land within 1.5 px of HOI4D's kps2D), the camera intrinsics per capture device
(camera_params/<ZY...>/intrin.npy, 1920 x 1080) and 2D masks of the hand and the objects (<seq>/2Dseg/mask/*.png,
colours from utils/color_map.py; which index is the hand from definitions/motion segmentation/label.csv).

Per sequence, hand and frame that has both a pose and a mask:
  in view       at least 18 of the 21 joints inside the picture, in front of the camera;
  drawn         the MANO hand's 1,538 triangles filled at half resolution: where the whole hand would be;
  hidden share  the part of the drawn hand with no hand label under it (behind an object, the other hand, or cut by
                the mask's own errors). A hand-frame is heavily hidden when it is in view and the share is at least
                --frac (default 0.5).
Writes one row per sequence and hand: frames scored, in view, heavily hidden, longest run of heavily hidden frames,
median hidden share in view; and prints the top --top by heavily hidden frames.
Limits: the hand label's quality bounds the share (a mask that misses a visible finger reads as hidden); the drawn hand
is the annotated pose, itself an estimate.
"""
import argparse, csv, glob, os, pickle, re, sys
import cv2, numpy as np, torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import mano_torch as mt  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=os.path.expanduser("~/xray-data/hoi4d")); ap.add_argument("--mano", required=True)
ap.add_argument("--labels", default="", help="definitions/motion segmentation/label.csv of the HOI4D-Instructions repo")
ap.add_argument("--frac", type=float, default=0.5); ap.add_argument("--out", default=""); ap.add_argument("--top", type=int, default=20)
ap.add_argument("--limit", type=int, default=0, help="only the first N sequences (a test)"); ap.add_argument("--stride", type=int, default=1)
a = ap.parse_args(); R = a.root.rstrip("/"); W, H, S = 1920, 1080, 2


def color_map(N=256):
    cmap = np.zeros((N, 3), np.uint8)
    for i in range(N):
        r = g = b = 0; c = i
        for j in range(8):
            r |= ((c >> 0) & 1) << (7 - j); g |= ((c >> 1) & 1) << (7 - j); b |= ((c >> 2) & 1) << (7 - j); c >>= 3
        cmap[i] = (r, g, b)
    return cmap


CMAP = color_map()
hand_index = {}                                                        # category -> {"right": i, "left": i}
if a.labels and os.path.exists(a.labels):
    for row in csv.reader(open(a.labels)):
        if row and re.match(r"C\d+$", row[0]):
            labs = row[2:]
            hand_index[row[0]] = {side: labs.index(name) + 1 for side, name in (("right", "Right Hand"), ("left", "Left Hand")) if name in labs}
models = {s: mt.Mano(mt.find_pkl(a.mano, s), flat_hand_mean=True) for s in ("right", "left")}
faces = models["right"].faces


def frame_no(p):
    return int(re.findall(r"\d+", os.path.basename(p))[-1])


rows = []
tracks = sorted(glob.glob(R + "/Hand_pose/handpose_*_hand/*/*/*/*/*/*/*"))
if a.limit:
    tracks = tracks[:a.limit]
for k, tr in enumerate(tracks):
    side = "right" if "handpose_right_hand" in tr else "left"; seq = tr.split("_hand/")[1]; cam = seq.split("/")[0]; cat = seq.split("/")[2]
    mdir = os.path.join(R, seq, "2Dseg", "mask")
    masks = {frame_no(p): p for p in glob.glob(mdir + "/*.png")} if os.path.isdir(mdir) else {}
    hi = hand_index.get(cat, {}).get(side, 2 if side == "right" else None)
    if not masks or hi is None:
        continue
    K = np.load(os.path.join(R, "camera_params", cam, "intrin.npy")).astype(float); Kh = K.copy(); Kh[:2] /= S
    poses = {frame_no(p): p for p in glob.glob(tr + "/*.pickle")}
    fr = sorted(set(poses) & set(masks))[::a.stride]
    if not fr:
        continue
    P, keep = [], []
    for f in fr:                                                       # a few frames store the pose in another shape: flattened, or left out
        d = pickle.load(open(poses[f], "rb"), encoding="latin1")
        pc_, be_, tr_ = (np.asarray(d.get(k_, []), float).reshape(-1) for k_ in ("poseCoeff", "beta", "trans"))
        if len(pc_) == 48 and len(be_) == 10 and len(tr_) == 3:
            P.append((pc_, be_, tr_)); keep.append(f)
    fr = keep
    if not fr:
        continue
    pc = torch.tensor(np.array([p[0] for p in P])); be = torch.tensor(np.array([p[1] for p in P])); trn = torch.tensor(np.array([p[2] for p in P]))
    with torch.no_grad():
        V, J = models[side](pc[:, :3], pc[:, 3:], be, trn)
    V, J = V.numpy(), J.numpy(); share = np.full(len(fr), np.nan); inview = np.zeros(len(fr), bool)
    for i, f in enumerate(fr):
        if (J[i, :, 2] < 0.05).any() or (V[i, :, 2] < 0.05).any():
            continue
        uv = (J[i] @ K.T)[:, :2] / J[i, :, 2:]
        if ((uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)).sum() < 18:
            continue
        inview[i] = True
        q = (V[i] @ Kh.T)[:, :2] / V[i, :, 2:]; drawn = np.zeros((H // S, W // S), np.uint8)
        cv2.fillPoly(drawn, list(np.round(q[faces]).astype(np.int32)), 1)
        m = cv2.imread(masks[f], cv2.IMREAD_COLOR)
        if m is None:
            continue
        m = cv2.resize(m, (W // S, H // S), interpolation=cv2.INTER_NEAREST)[..., ::-1]   # BGR -> RGB
        hand = (m == CMAP[hi]).all(2); d = drawn > 0
        if d.sum() >= 50:
            share[i] = 1 - (hand & d).sum() / d.sum()
    heavy = inview & (share >= a.frac); e = np.flatnonzero(np.diff(np.r_[0, heavy.astype(int), 0]))
    longest = max([e[j + 1] - e[j] for j in range(0, len(e), 2)], default=0)
    rows.append(dict(sequence=seq, hand=side, frames=len(fr), in_view=int(inview.sum()), heavy=int(heavy.sum()), longest=int(longest),
                     median_share=float(np.nanmedian(share[inview])) if np.isfinite(share[inview]).any() else float("nan")))
    if (k + 1) % 100 == 0:
        print("%d of %d tracks" % (k + 1, len(tracks)), flush=True)
rows.sort(key=lambda r: (-r["heavy"], -r["longest"]))
if a.out:
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("%-42s %-5s %6s %7s %6s %7s %7s" % ("sequence", "hand", "frames", "in view", "heavy", "longest", "median"))
for r in rows[:a.top]:
    print("%-42s %-5s %6d %7d %6d %7d %7.2f" % (r["sequence"], r["hand"], r["frames"], r["in_view"], r["heavy"], r["longest"], r["median_share"]))
print("%d tracks scored" % len(rows))
