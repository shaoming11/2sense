"""Is a hand pose possible, and does the hand move like a hand? PROPOSED (7 Dec, the user: "figure out what's an
awkward hand pose and just delete that").

    python pipeline/hand_checks.py <run folder> --clip clip_hg6 [--hand 0]

awkward(J)  per frame, from the 21 joints alone: a finger joint bent past its range (flexion, or backward past its
            hyperextension), a finger's middle or end joint bent sideways (those are hinges), a knuckle spread too
            far, or a bone stretched or shrunk against the clip's own seen bone lengths. Ranges are anatomical
            [est: textbook active ranges, widened a little for joint-position noise]:
              finger knuckle (MCP)  -30 .. 100 deg flexion, sideways up to 35
              middle joint (PIP)    -10 .. 115, sideways up to 25
              end joint (DIP)       -30 .. 90, sideways up to 35 (short bones: noisier)
              thumb MCP             -20 .. 75, sideways 50;  thumb IP  -25 .. 90, sideways 35
              bone length            0.75 .. 1.33 of the clip's median
motion      per frame pair: wrist speed (m/s), hand turn (deg/s), and how far the fingers moved in the hand's own
            frame (mm), so finger jitter shows apart from the hand moving.
handover    at every switch between a seen and a filled frame: how far the wrist moves (mm), how far the hand turns
            (deg) and how far the fingers move in the hand's frame (mm, the worst joint) across that one step.

Prints counts for seen and filled frames of the hand: awkward frames (with which joint), and frames over
--max_speed m/s, --max_turn deg/s and --max_finger mm per frame.
"""
import argparse, json, os, sys
import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

FINGERS = {"thumb": [1, 2, 3, 4], "index": [5, 6, 7, 8], "middle": [9, 10, 11, 12], "ring": [13, 14, 15, 16], "pinky": [17, 18, 19, 20]}
LIMITS = {  # (flex min, flex max, sideways max) per joint along the chain, degrees
    "finger": [(-30, 100, 35), (-10, 115, 25), (-30, 90, 35)],
    "thumb": [(-90, 90, 90), (-20, 75, 50), (-25, 90, 35)],              # the thumb's base (CMC) moves freely: not tested
}


def palm_frames(J):
    """(T, 3, 3) columns: x wrist -> middle knuckle, y across the palm, z palm normal (sign as built)."""
    x = J[:, 9] - J[:, 0]; x /= np.linalg.norm(x, axis=-1, keepdims=True)
    z = np.cross(J[:, 5] - J[:, 0], J[:, 17] - J[:, 0]); z -= (z * x).sum(-1, keepdims=True) * x; z /= np.linalg.norm(z, axis=-1, keepdims=True)
    return np.stack([x, np.cross(z, x), z], -1)


def bends(J, sign=1.0):
    """(T, 5, 3, 2) flexion and sideways angle (deg) at each finger's three joints."""
    Fp = palm_frames(J); out = np.full((len(J), 5, 3, 2), np.nan)
    for fi, ch in enumerate(FINGERS.values()):
        pts = [J[:, 0]] + [J[:, k] for k in ch]
        for j in range(3):
            b0 = pts[j + 1] - pts[j]; b1 = pts[j + 2] - pts[j + 1]
            b0h = b0 / np.linalg.norm(b0, axis=-1, keepdims=True)
            n = sign * Fp[..., 2]; n = n - (n * b0h).sum(-1, keepdims=True) * b0h; n /= np.linalg.norm(n, axis=-1, keepdims=True)
            lat = np.cross(b0h, n)
            out[:, fi, j, 0] = np.degrees(np.arctan2(-(b1 * n).sum(-1), (b1 * b0h).sum(-1)))      # toward the palm is positive
            out[:, fi, j, 1] = np.degrees(np.arctan2((b1 * lat).sum(-1), np.hypot((b1 * b0h).sum(-1), (b1 * n).sum(-1))))
    return out


def flex_sign(J, ref):
    """Which way the built palm normal points for this hand: fingers mostly flex toward the palm on seen frames."""
    b = bends(J[ref], 1.0)
    return 1.0 if np.nanmedian(b[:, 1:4, 1, 0]) >= 0 else -1.0


def bone_lengths(J):
    L = []
    for ch in FINGERS.values():
        pts = [0] + ch
        L += [np.linalg.norm(J[:, pts[i + 1]] - J[:, pts[i]], axis=-1) for i in range(4)]
    return np.stack(L, 1)


def awkward(J, sign, ref_len):
    """(T,) bool and (T,) reason strings."""
    b = bends(J, sign); bad = np.zeros(len(J), bool); why = [""] * len(J)
    for fi, name in enumerate(FINGERS):
        lims = LIMITS["thumb" if name == "thumb" else "finger"]
        for j in range(3):
            lo, hi, sd = lims[j]
            f, s = b[:, fi, j, 0], b[:, fi, j, 1]
            m = np.isfinite(f) & ((f < lo) | (f > hi) | (np.abs(s) > sd))
            for t in np.where(m & ~bad)[0]:
                why[t] = "%s joint %d flex %.0f side %.0f" % (name, j, f[t], s[t])
            bad |= m
    r = bone_lengths(J) / ref_len
    m = np.isfinite(r).all(1) & ((r < 0.75) | (r > 1.33)).any(1)
    for t in np.where(m & ~bad)[0]:
        why[t] = "bone length x%.2f" % r[t][np.argmax(np.abs(np.log(r[t])))]
    bad |= m
    return bad, why


def hand_frames(J):
    F = np.full((len(J), 4, 4), np.nan); ok = np.isfinite(J).all((1, 2))
    F[ok, :3, :3] = palm_frames(J[ok]); F[ok, :3, 3] = J[ok, 0]; F[ok, 3] = [0, 0, 0, 1]
    return F


def motion(J, fps):
    """per frame pair t -> t+1: wrist speed m/s, turn deg/s, finger move mm (hand frame)."""
    F = hand_frames(J); T = len(J)
    sp = np.full(T - 1, np.nan); tu = np.full(T - 1, np.nan); fg = np.full(T - 1, np.nan)
    Lc = np.einsum("tjk,tkl->tjl", J - F[:, None, :3, 3], F[:, :3, :3])
    for t in range(T - 1):
        if np.isfinite(F[t]).all() and np.isfinite(F[t + 1]).all():
            sp[t] = np.linalg.norm(J[t + 1, 0] - J[t, 0]) * fps
            tu[t] = np.degrees(np.linalg.norm((Rotation.from_matrix(F[t, :3, :3]).inv() * Rotation.from_matrix(F[t + 1, :3, :3])).as_rotvec())) * fps
            fg[t] = np.linalg.norm(Lc[t + 1] - Lc[t], axis=1).max() * 1000
    return sp, tu, fg


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--clip", required=True); ap.add_argument("--hand", type=int, default=0)
    ap.add_argument("--max_speed", type=float, default=0.5); ap.add_argument("--max_turn", type=float, default=90.0); ap.add_argument("--max_finger", type=float, default=5.0)
    ap.add_argument("--json", default="")
    a = ap.parse_args(); R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); J = c["hand_joints"][a.hand]; fps = float(meta["fps"])
    lab = np.load(os.path.join(R, a.clip, "stage5_labels.npz"))["label"][a.hand]
    fin = np.isfinite(J).all((1, 2)); seen = (lab == 0) & fin; filled = (lab != 0) & fin
    sign = flex_sign(J, seen); ref = np.nanmedian(bone_lengths(J[seen]), 0)
    bad, why = awkward(J, sign, ref)
    sp, tu, fg = motion(J, fps)
    pair_f = filled[:-1] | filled[1:]; pair_s = seen[:-1] & seen[1:]
    def stats(x, m, thr):
        x = x[m & np.isfinite(x)]
        return dict(p50=round(float(np.median(x)), 2), p99=round(float(np.percentile(x, 99)), 2), max=round(float(x.max()), 2), over=int((x > thr).sum()), n=int(len(x))) if len(x) else {}
    rep = dict(clip=a.clip, hand=a.hand,
               awkward=dict(seen=int((bad & seen).sum()), seen_of=int(seen.sum()), filled=int((bad & filled).sum()), filled_of=int(filled.sum()),
                            filled_examples=[(int(t), why[t]) for t in np.where(bad & filled)[0][:8]]),
               speed_mps=dict(filled=stats(sp, pair_f, a.max_speed), seen=stats(sp, pair_s, a.max_speed)),
               turn_dps=dict(filled=stats(tu, pair_f, a.max_turn), seen=stats(tu, pair_s, a.max_turn)),
               finger_mm_per_frame=dict(filled=stats(fg, pair_f, a.max_finger), seen=stats(fg, pair_s, a.max_finger)))
    F = hand_frames(J); Lc = np.einsum("tjk,tkl->tjl", J - F[:, None, :3, 3], F[:, :3, :3]); hv = []
    for t in range(len(J) - 1):
        if fin[t] and fin[t + 1] and seen[t] != seen[t + 1]:
            hv.append((t, np.linalg.norm(J[t + 1, 0] - J[t, 0]) * 1000,
                       np.degrees(np.linalg.norm((Rotation.from_matrix(F[t, :3, :3]).inv() * Rotation.from_matrix(F[t + 1, :3, :3])).as_rotvec())),
                       np.linalg.norm(Lc[t + 1] - Lc[t], axis=1).max() * 1000))
    if hv:
        hv_ = np.array(hv)[:, 1:]
        rep["handover"] = dict(n=len(hv), wrist_mm=np.round(np.percentile(hv_[:, 0], [50, 90, 100]), 0).tolist(), turn_deg=np.round(np.percentile(hv_[:, 1], [50, 90, 100]), 0).tolist(),
                               finger_mm=np.round(np.percentile(hv_[:, 2], [50, 90, 100]), 0).tolist(),
                               worst=[(int(x[0]), round(float(x[1])), round(float(x[2])), round(float(x[3]))) for x in sorted(hv, key=lambda x: -x[1])[:6]])
    print(json.dumps(rep))
    if a.json:
        json.dump(rep, open(os.path.join(R, a.json), "w"), indent=1)


if __name__ == "__main__":
    main()
