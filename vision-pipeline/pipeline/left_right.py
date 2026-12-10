"""Row 2.5: is each hand's left/right label the right one, and does it stay on the same hand? A check, no relabelling. PROPOSED.

    python pipeline/left_right.py <run folder> --clip clip_dynhamr [--other clip_hawor] [--kp2d kp2d_mediapipe.npz]
        [--h23 hands23.npz] [--out left_right.json] [--gt <dataset sequence folder>]

The chain's hands carry a label each (slot 0 left, slot 1 right), set by the hand estimator: Dyn-HaMR gives one
label to a whole track, HaWoR follows each hand from frame to frame. Nothing after stage 2 looks at the picture
again to ask whether that label is true. This does, on every hand-frame the chain says it saw, with whatever
independent evidence the run folder holds:

  h23     Hands23's own left/right for the detection whose box overlaps this hand's drawn box (IoU >= 0.3);
  mp      MediaPipe's handedness for the detection whose 21 keypoints lie on this hand's drawn joints;
  other   the other hand estimator's label for the hand it drew in the same place (--other, e.g. HaWoR's
          when the chain uses Dyn-HaMR's): a second chain with its own detector and tracker.

A hand-frame is DISPUTED when more of that evidence says the other side than says its own. Written: the share
of seen hand-frames disputed, every run of disputed frames per hand, and how often each source agrees with the
label. The arm masks are not evidence: they are seeded from these same hands and inherit their labels.

With --gt (scoring only; the folder holds gt.npz): the spec's measure, frames where an estimated hand is nearer
the true OTHER hand than its own true hand (camera frame, mean over the 21 joints), its longest run, the frames
where both hands are swapped at once, and how the disputes above and each source do against that truth.
Bar (spec 2.5): under 0.5% of observed frames, no run over 5 frames.
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

SIDES = ("left", "right")
MP_FLIP = None     # set from truth on 9 Dec, see mp_label(): MediaPipe's raw "Left"/"Right" against the true side


def project(J, Tcw, K):
    """World joints (2, T, 21, 3) -> pixels (2, T, 21, 2), in front of the camera (2, T)."""
    X = np.einsum("tij,htnj->htni", Tcw[:, :3, :3], np.nan_to_num(J)) + Tcw[None, :, None, :3, 3]
    z = np.where(np.abs(X[..., 2]) < 1e-6, 1e-6, X[..., 2])
    uv = np.stack([K[0, 0] * X[..., 0] / z + K[0, 2], K[1, 1] * X[..., 1] / z + K[1, 2]], -1)
    return uv, (X[..., 2] > 0.02).all(2) & np.isfinite(J).all((2, 3)), X


def boxes(uv, pad=0.15):
    lo, hi = uv.min(2), uv.max(2)
    d = (hi - lo) * pad
    return np.concatenate([lo - d, hi + d], -1)                     # (2, T, 4) x0 y0 x1 y1


def iou(a, b):
    w = max(0.0, min(a[2], b[2]) - max(a[0], b[0])); h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h
    return w * h / u if u > 0 else 0.0


def runs(mask):
    out, t, T = [], 0, len(mask)
    while t < T:
        if mask[t]:
            s = t
            while t + 1 < T and mask[t + 1]:
                t += 1
            out.append((s, t))
        t += 1
    return out


def votes(R, clip, other="", kp2d="", h23="", iou_min=0.3, mp_flip=False):
    """Per seen hand-frame, each source's vote: -1 none, 0 left, 1 right. Returns dict name -> (2, T), seen (2, T), and the clip."""
    _, c = clipdata.load(R + "/" + clip)
    Tcw = np.linalg.inv(c["cam_T_world_cam"]); K = c["cam_K"]; T = len(Tcw)
    uv, front, _ = project(c["hand_joints"], Tcw, K)
    seen = (c["hand_source"] >= clipdata.OBSERVED_FROM) & front
    B = boxes(uv)
    size = np.linalg.norm(B[..., 2:] - B[..., :2], axis=-1)          # box diagonal, px
    V = {}
    if h23 and os.path.exists(R + "/" + h23):
        d = np.load(R + "/" + h23, allow_pickle=True)
        v = -np.ones((2, T), int)
        best = np.zeros((2, T))
        for f, s, b in zip(d["frame"], d["side"], d["hand_box"]):
            f = int(f)
            if f >= T:
                continue
            o = [iou(B[h, f], b) if seen[h, f] else 0.0 for h in (0, 1)]
            h = int(np.argmax(o))                                   # the drawn hand this detection lies on
            if o[h] >= iou_min and o[h] > best[h, f]:
                best[h, f] = o[h]; v[h, f] = int(s)
        V["h23"] = v
    if kp2d and os.path.exists(R + "/" + kp2d):
        d = np.load(R + "/" + kp2d, allow_pickle=True)
        v = -np.ones((2, T), int)
        n = min(T, len(d["det_kp"]))
        for t in range(n):
            for k in range(d["det_kp"].shape[1]):
                if not d["det_score"][t, k] > 0 or not np.isfinite(d["det_kp"][t, k]).all():
                    continue
                dist = [np.linalg.norm(uv[h, t] - d["det_kp"][t, k], axis=1).mean() if seen[h, t] else np.inf for h in (0, 1)]
                h = int(np.argmin(dist))
                if dist[h] < 0.35 * size[h, t]:
                    lab = int(d["det_label"][t, k])
                    v[h, t] = (1 - lab) if mp_flip else lab
        V["mp"] = v
    if other and os.path.exists(R + "/" + other + "/clip.npz"):
        _, co = clipdata.load(R + "/" + other)
        n = min(T, len(co["cam_T_world_cam"]))
        uvo, fo, _ = project(co["hand_joints"][:, :n], np.linalg.inv(co["cam_T_world_cam"][:n]), co["cam_K"])
        so = (co["hand_source"][:, :n] >= clipdata.OBSERVED_FROM) & fo
        v = -np.ones((2, T), int)
        for t in range(n):
            for h in (0, 1):
                if not seen[h, t]:
                    continue
                dist = [np.linalg.norm(uv[h, t] - uvo[g, t], axis=1).mean() if so[g, t] else np.inf for g in (0, 1)]
                g = int(np.argmin(dist))
                if dist[g] < 0.35 * size[h, t]:
                    v[h, t] = g
        V["other"] = v
    return V, seen, c


def dispute(V, seen):
    """(2, T) bool: more evidence for the other side than for the hand's own; and the counts for and against."""
    own = np.arange(2)[:, None]
    n_for = sum(((v == own) & seen).astype(int) for v in V.values()) if V else np.zeros(seen.shape, int)
    n_against = sum(((v == 1 - own) & seen).astype(int) for v in V.values()) if V else np.zeros(seen.shape, int)
    return (n_against > n_for) & seen, n_for, n_against


def truth_swaps(c, gt):
    """The spec's measure. Returns nearer_other (2, T) bool, valid (2, T) bool (est seen, both true hands known), true side (2, T)."""
    G = gt["cam_T_cam_world"]; n = min(len(G), len(c["cam_T_world_cam"]))
    Jt = np.einsum("tij,htnj->htni", G[:n, :3, :3], np.nan_to_num(gt["hand_joints_world"][:, :n])) + G[None, :n, None, :3, 3]
    tok = np.isfinite(gt["hand_joints_world"][:, :n]).all((2, 3))
    Tcw = np.linalg.inv(c["cam_T_world_cam"][:n])
    _, front, Je = project(c["hand_joints"][:, :n], Tcw, c["cam_K"])
    seen = (c["hand_source"][:, :n] >= clipdata.OBSERVED_FROM) & front
    d = np.stack([[np.linalg.norm(Je[h] - Jt[g], axis=-1).mean(-1) for g in (0, 1)] for h in (0, 1)])   # (est, true, T)
    valid = seen & tok.all(0)[None]
    near = np.stack([d[0, 1] < d[0, 0], d[1, 0] < d[1, 1]]) & valid
    side = np.where(np.stack([d[0, 1] < d[0, 0], d[1, 0] < d[1, 1]]), 1 - np.arange(2)[:, None], np.arange(2)[:, None])
    return near, valid, side


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--clip", required=True)
    ap.add_argument("--other", default="")
    ap.add_argument("--kp2d", default="kp2d_mediapipe.npz")
    ap.add_argument("--h23", default="hands23.npz")
    ap.add_argument("--mp_flip", type=int, default=1, help="1: MediaPipe's label is turned round first. It assumes a mirrored (selfie) picture; "
                                                            "checked against truth on 8 OakInk2 clips, see the notebook, 9 Dec")
    ap.add_argument("--min_run", type=int, default=6, help="a run of disputed frames at least this long is listed as a flag (the spec's bar: no run over 5)")
    ap.add_argument("--out", default="left_right.json")
    ap.add_argument("--gt", default="", help="scoring only: a dataset sequence folder with gt.npz")
    a = ap.parse_args()
    R = a.run.rstrip("/")
    V, seen, c = votes(R, a.clip, a.other, a.kp2d, a.h23, mp_flip=bool(a.mp_flip))
    D, n_for, n_against = dispute(V, seen)
    T = seen.shape[1]
    n_seen = int(seen.sum())
    judged = ((n_for + n_against) > 0) & seen
    rep = {"clip": a.clip, "frames": T, "seen_hand_frames": n_seen, "sources": {},
           "hand_frames_with_evidence": int(judged.sum()),
           "disputed_hand_frames": int(D.sum()), "disputed_share_of_seen": round(float(D.sum()) / max(n_seen, 1), 4),
           "disputed_by_hand": {SIDES[h]: int(D[h].sum()) for h in (0, 1)}, "flags": []}
    own = np.arange(2)[:, None]
    for k, v in V.items():
        has = (v >= 0) & seen
        rep["sources"][k] = {"hand_frames": int(has.sum()), "agree_with_label": round(float(((v == own) & has).sum()) / max(int(has.sum()), 1), 4)}
    longest = 0
    for h in (0, 1):
        for s, e in runs(D[h]):
            longest = max(longest, e - s + 1)
            if e - s + 1 >= a.min_run:
                rep["flags"].append({"hand": SIDES[h], "from": int(s), "to": int(e), "frames": int(e - s + 1)})
    rep["longest_disputed_run"] = int(longest)
    print("%s: %d seen hand-frames, evidence on %d; label disputed on %d (%.1f%%), longest run %d; %d run(s) of %d frames or more"
          % (a.clip, n_seen, int(judged.sum()), int(D.sum()), 100 * rep["disputed_share_of_seen"], longest, len(rep["flags"]), a.min_run))
    for k, s in rep["sources"].items():
        print("  %-6s on %5d hand-frames, agrees with the label on %.1f%%" % (k, s["hand_frames"], 100 * s["agree_with_label"]))
    for f in rep["flags"][:12]:
        print("  flag: %s hand, frames %d to %d (%d)" % (f["hand"], f["from"], f["to"], f["frames"]))
    if a.gt:
        gt = np.load(a.gt.rstrip("/") + "/gt.npz", allow_pickle=True)
        near, valid, side = truth_swaps(c, gt)
        n = near.shape[1]
        both = near[0] & near[1]
        lr = max([e - s + 1 for h in (0, 1) for s, e in runs(near[h])] or [0])
        tr = {"scored_hand_frames": int(valid.sum()), "nearer_the_other_true_hand": int(near.sum()),
              "share": round(float(near.sum()) / max(int(valid.sum()), 1), 4), "longest_run": int(lr), "frames_both_swapped": int(both.sum()),
              "bar": "under 0.5% of observed frames, no run over 5", "met": bool(near.sum() / max(int(valid.sum()), 1) < 0.005 and lr <= 5)}
        Dn = D[:, :n]
        tr["disputes"] = {"on_true_swaps": int((Dn & near).sum()), "true_swaps": int(near.sum()), "on_correct_frames": int((Dn & valid & ~near).sum()),
                          "correct_frames": int((valid & ~near).sum())}
        tr["sources_against_truth"] = {}
        for k, v in V.items():
            has = (v[:, :n] >= 0) & valid
            tr["sources_against_truth"][k] = {"hand_frames": int(has.sum()), "says_the_true_side": round(float(((v[:, :n] == side) & has).sum()) / max(int(has.sum()), 1), 4)}
        rep["truth"] = tr
        print("  against truth: nearer the other true hand on %d of %d scored hand-frames (%.2f%%), longest run %d, both at once on %d frames: bar %s"
              % (tr["nearer_the_other_true_hand"], tr["scored_hand_frames"], 100 * tr["share"], lr, tr["frames_both_swapped"], "met" if tr["met"] else "MISSED"))
        print("  disputes: on %d of %d true swaps; on %d of %d correct hand-frames" % (tr["disputes"]["on_true_swaps"], tr["disputes"]["true_swaps"],
                                                                                    tr["disputes"]["on_correct_frames"], tr["disputes"]["correct_frames"]))
        for k, s in tr["sources_against_truth"].items():
            print("  %-6s says the true side on %.1f%% of %d" % (k, 100 * s["says_the_true_side"], s["hand_frames"]))
    if a.out:
        with open(R + "/" + a.out if not os.path.isabs(a.out) else a.out, "w") as fh:
            json.dump(rep, fh, indent=1)
        np.savez_compressed((R + "/" + a.out if not os.path.isabs(a.out) else a.out).replace(".json", ".npz"), disputed=D, seen=seen,
                            **{"vote_" + k: v for k, v in V.items()})


if __name__ == "__main__":
    main()
