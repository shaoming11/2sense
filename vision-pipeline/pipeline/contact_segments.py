"""Row L.1: contact segments per hand, with grasp and release events. PROPOSED. Runs on a Mac.

    python pipeline/contact_segments.py <clip folder> [--source h23_else_geom|geom|h23|and] [--min_len 5]
        [--thr 0.010] [--out contact_segments.json]

Two per-frame sources, both already made by the chain:
  geom  contact_labels.npz (row 5.5): any fingertip of the final hand within --thr of an object's surface
        at its estimated pose. Has a value on every frame where the hand and an object have a pose,
        seen or filled, but inherits the object pose error.
  h23   hands23.npz (row 4.1's detector): Hands23's own contact state per detected hand ("object_contact"
        or not) and how the object is touched ("held", "touched", "used"), on every --stride-th frame.
        Image evidence, so only where the hand is detected; each detection covers the frames up to the
        next sampled one.
Sources (--source): geom; h23 (no detection = no contact); h23_else_geom (Hands23 where it saw the hand,
geometry elsewhere); and (both say contact, geometry alone where Hands23 has no detection).
Runs shorter than --min_len frames are merged into their neighbours. A segment's object is the object
nearest the fingertips over the segment (contact_labels.npz's "object"), an index into objects_found.json.

Writes <clip>/contact_segments.json:
    {"source", "min_len", "contacts": [{"hand", "start", "end", "object", "grip"}],
     "events": [{"frame", "hand", "type": "grasp"|"release", "object"}]}
"""
import argparse, collections, json, os, sys
import cv2
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from label_common import runs, smooth_runs, close_gaps, drop_short  # noqa: E402

HANDS = ("left", "right")


def h23_tracks(path, T, kinds=None, max_box=None, frame_area=848 * 480):
    """-> contact (2, T) of 1, 0 or -1 (no detection), grip (2, T) str. kinds: the touch kinds that count as contact
    (held, touched, used; None = all); max_box: an object box covering more than this share of the frame (the table)
    does not count (None = off)."""
    d = np.load(path, allow_pickle=True); stride = int(d["stride"])
    best = {}
    for i in range(len(d["frame"])):
        k = (int(d["frame"][i]), int(d["side"][i]))
        if k not in best or d["hand_score"][i] > d["hand_score"][best[k]]:
            best[k] = i
    con = np.full((2, T), -1); grip = np.full((2, T), "", object)
    for (f, h), i in best.items():
        c = 1 if str(d["contact"][i]) == "object_contact" else 0
        g = str(d["obj_touch"][i]).split(",")[-1].strip("_ ") if c else ""
        if c and kinds is not None and g not in kinds:
            c, g = 0, ""
        if c and max_box is not None:
            ob = np.asarray(d["obj_box"][i], float)
            if np.isfinite(ob).all() and (ob[2] - ob[0]) * (ob[3] - ob[1]) > max_box * frame_area:
                c, g = 0, ""
        con[h, f:min(f + stride, T)] = c; grip[h, f:min(f + stride, T)] = g
    return con, grip


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clip")
    ap.add_argument("--source", default="h23_else_geom", choices=["geom", "h23", "h23_else_geom", "and"])
    ap.add_argument("--min_len", type=int, default=5); ap.add_argument("--thr", type=float, default=0.010)
    ap.add_argument("--out", default="contact_segments.json")
    ap.add_argument("--gap", type=int, default=0, help="fill no-contact gaps shorter than this inside contact (frames); with --drop replaces --min_len")
    ap.add_argument("--drop", type=int, default=0, help="remove contact runs shorter than this (frames)")
    ap.add_argument("--h23_kinds", default="", help="comma list of Hands23 touch kinds that count as contact (held,touched,used); empty = all")
    ap.add_argument("--h23_max_box", type=float, default=0, help="an object box over this share of the frame does not count (the table); 0 = off")
    a = ap.parse_args(); C = a.clip
    cl = np.load(os.path.join(C, "contact_labels.npz")); d = cl["tip_dist"]; who = cl["object"]; T = d.shape[1]
    geom = np.isfinite(d).all(2) & (np.nan_to_num(d, nan=1.0) < a.thr).any(2)
    if a.source != "geom":
        cap = cv2.VideoCapture(os.path.join(C, "video.mp4")); area = (cap.get(3) * cap.get(4)) or 848 * 480
        hc, grip = h23_tracks(os.path.join(C, "hands23.npz"), T, set(a.h23_kinds.split(",")) if a.h23_kinds else None,
                              a.h23_max_box or None, area)
    else:
        hc, grip = np.full((2, T), -1), np.full((2, T), "", object)
    if a.source == "geom":
        raw = geom
    elif a.source == "h23":
        raw = hc == 1
    elif a.source == "h23_else_geom":
        raw = np.where(hc >= 0, hc == 1, geom)
    else:
        raw = np.where(hc >= 0, (hc == 1) & geom, geom)

    contacts, events = [], []
    for h in (0, 1):
        if a.gap > 0 or a.drop > 0:                     # gaps and blips handled apart: outer edges stay where they were seen
            x = drop_short(close_gaps(raw[h], a.gap), a.drop)
        else:
            x = smooth_runs(raw[h], a.min_len)
        for s, e in runs(x):
            ob = who[h, s:e + 1]; ob = ob[ob >= 0]
            k = int(np.bincount(ob).argmax()) if len(ob) else -1
            g = collections.Counter(v for v in grip[h, s:e + 1] if v).most_common(1)
            contacts.append(dict(hand=HANDS[h], start=int(s), end=int(e), object=k, grip=g[0][0] if g else ""))
            events += [dict(frame=int(s), hand=HANDS[h], type="grasp", object=k), dict(frame=int(e), hand=HANDS[h], type="release", object=k)]
    contacts.sort(key=lambda s: (s["start"], s["hand"])); events.sort(key=lambda s: (s["frame"], s["hand"]))
    json.dump(dict(source=a.source, min_len=a.min_len, thr_m=a.thr, h23_kinds=a.h23_kinds, h23_max_box=a.h23_max_box, gap=a.gap, drop=a.drop, contacts=contacts, events=events), open(os.path.join(C, a.out), "w"), indent=1)
    print("%s: %d contact segments (L %d, R %d); frames in contact L %d%% R %d%%" % (
        a.source, len(contacts), sum(c["hand"] == "left" for c in contacts), sum(c["hand"] == "right" for c in contacts),
        100 * sum(c["end"] - c["start"] + 1 for c in contacts if c["hand"] == "left") / T,
        100 * sum(c["end"] - c["start"] + 1 for c in contacts if c["hand"] == "right") / T))


if __name__ == "__main__":
    main()
