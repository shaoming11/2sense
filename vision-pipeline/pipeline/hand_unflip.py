"""Undo a hand turned the wrong way round by a later step, on the frames where it happened. A patch for one stretch,
so the chain need not be run again; the cause is fixed in hand_steady.py (--max_turn_deg).

    python pipeline/hand_unflip.py <run folder> --clip clip_reach --ref clip_dynhamr_raw [--min_deg 60] [--out <clip>]

For each hand-frame both clips have from the image (hand_source): the angle between the hand's frame in --clip and in --ref (the per-frame hand
model's own estimate, before any repair). Where it is --min_deg or more, the step that turned the hand also moved it (it followed a
backwards forearm axis), so the whole hand is taken from --ref there: --ref's hand, shifted by the offset between the two
clips' wrists on the good frames either side of the stretch (the later steps' own depth correction), blended in over
--ease frames each side. Writes the clip (in place when --out is not given) and
hand_unflip.json: which frames, per hand.
"""
import argparse, json, os, sys
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from hidden_grasp import hand_frame, runs  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--clip", default="clip_reach"); ap.add_argument("--ref", default="clip_dynhamr_raw")
ap.add_argument("--min_deg", type=float, default=60.0); ap.add_argument("--ease", type=int, default=3); ap.add_argument("--out", default=""); a = ap.parse_args()
R_ = a.run.rstrip("/"); meta, c = clipdata.load(os.path.join(R_, a.clip)); _, r = clipdata.load(os.path.join(R_, a.ref))
J = c["hand_joints"].copy(); Jr = r["hand_joints"]; T = min(J.shape[1], Jr.shape[1]); rep = {}
for h in range(2):
    ok = np.isfinite(J[h, :T]).all((1, 2)) & np.isfinite(Jr[h, :T]).all((1, 2))
    if "hand_source" in c and "hand_source" in r:              # only where both clips have the hand from the image: a filled hand may differ
        ok &= (np.asarray(c["hand_source"])[h, :T] >= clipdata.OBSERVED_FROM) & (np.asarray(r["hand_source"])[h, :T] >= clipdata.OBSERVED_FROM)
    F = np.tile(np.eye(4), (T, 1, 1)); Fr = F.copy(); ang = np.zeros(T)
    if ok.any():
        F[ok] = hand_frame(J[h, :T][ok]); Fr[ok] = hand_frame(Jr[h, :T][ok])
        ang[ok] = np.degrees(np.linalg.norm((Rotation.from_matrix(F[ok, :3, :3]).inv() * Rotation.from_matrix(Fr[ok, :3, :3])).as_rotvec(), axis=1))
    bad = ok & (ang >= a.min_deg); spans = []
    for s0, e0 in runs(bad):
        s1, e1 = max(0, s0 - a.ease), min(T, e0 + a.ease)
        good = ok & ~bad                                                  # the hand where both clips agree, either side of the stretch
        b0 = next((t for t in range(s1 - 1, max(-1, s1 - 30), -1) if good[t]), None); b1 = next((t for t in range(e1, min(T, e1 + 30)) if good[t]), None)
        off0 = J[h, b0, 0] - Jr[h, b0, 0] if b0 is not None else None; off1 = J[h, b1, 0] - Jr[h, b1, 0] if b1 is not None else None
        if off0 is None and off1 is None:
            continue
        off0 = off1 if off0 is None else off0; off1 = off0 if off1 is None else off1
        for t in range(s1, e1):
            if not ok[t]:
                continue
            w = 1.0 if s0 <= t < e0 else (t - s1 + 1) / (s0 - s1 + 1) if t < s0 else (e1 - t) / (e1 - e0 + 1)
            u = (t - s1) / max(e1 - 1 - s1, 1)
            J[h, t] = (1 - w) * J[h, t] + w * (Jr[h, t] + (1 - u) * off0 + u * off1)   # --ref's hand, carried by the clip's own offset from it
        spans.append([int(s0), int(e0 - 1), round(float(ang[s0:e0].max()))])
    rep[clipdata.HAND_ORDER[h]] = spans
    print("%s hand: %d stretches turned back %s" % (clipdata.HAND_ORDER[h], len(spans), spans))
oc = dict(c); oc["hand_joints"] = J
for k in clipdata.HAND_FLOAT_FIELDS:                           # MANO parameters no longer match the joints: fit_mano_joints.py refits them
    if k != "hand_joints" and k in oc:
        oc.pop(k)
meta = dict(meta); meta["fields"] = {k: v for k, v in meta.get("fields", {}).items() if k in oc}
out = os.path.join(R_, a.out or a.clip); clipdata.save(out, meta, oc)
json.dump(dict(clip=a.clip, ref=a.ref, min_deg=a.min_deg, turned_back=rep), open(os.path.join(out, "hand_unflip.json"), "w"), indent=1)
