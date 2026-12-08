"""Row L.2 edges: move each action's start and end to the nearest grasp and release of its hand. PROPOSED. Runs on a Mac.

    python pipeline/action_snap.py <clip folder> [--in action_segments_clean.json] [--contacts contact_segments.json]
        [--out action_segments_snap.json] [--window 45] [--ends start,end]

Why: in OakInk2's annotation an action is bounded by contact. Over all 43 true actions of the 16 sweep 3 clips the
action starts a median 12 frames after its hand's true contact begins and ends within 4 frames (median) of when it
ends. The vision-language model's segments start a median 22 frames early (they take in the reach), 48 frames off in
absolute value.

Rule: for each segment and each edge in --ends, the nearest contact start (for a segment's start) or contact end (for
its end) of the same hand within --window frames is taken, and the edge moves there. No event in the window: the
edge stays. A segment that would come out shorter than 5 frames keeps its original edges. The contact segments are
L.1's output (contact_segments.py), so the result is only as good as L.1's timing.

Writes <clip>/<out>: the input with edges moved; each moved segment keeps its first edges as start0 and end0.
"""
import argparse, json, os


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clip")
    ap.add_argument("--in", dest="inp", default="action_segments_clean.json"); ap.add_argument("--contacts", default="contact_segments.json")
    ap.add_argument("--out", default="action_segments_snap.json"); ap.add_argument("--window", type=int, default=45)
    ap.add_argument("--ends", default="start,end")
    a = ap.parse_args(); ends = set(a.ends.split(","))
    src = json.load(open(os.path.join(a.clip, a.inp)))
    K = json.load(open(os.path.join(a.clip, a.contacts)))["contacts"]
    out, moved = [], 0
    for s in src["actions"]:
        n = dict(s); st, en = s["start"], s["end"]
        mine = [k for k in K if k["hand"] == s["hand"]]
        if "start" in ends:
            c = [k["start"] for k in mine if abs(k["start"] - st) <= a.window]
            if c: st = min(c, key=lambda x: abs(x - s["start"]))
        if "end" in ends:
            c = [k["end"] for k in mine if abs(k["end"] - en) <= a.window]
            if c: en = min(c, key=lambda x: abs(x - s["end"]))
        if en - st + 1 >= 5 and (st, en) != (s["start"], s["end"]):
            n.update(start=int(st), end=int(en), start0=s["start"], end0=s["end"]); moved += 1
        out.append(n)
    json.dump(dict(src, actions=out, snapped=dict(contacts=a.contacts, window=a.window, ends=sorted(ends))),
              open(os.path.join(a.clip, a.out), "w"), indent=1)
    print("%s: %d of %d segments moved" % (os.path.basename(os.path.normpath(a.clip)), moved, len(out)))


if __name__ == "__main__":
    main()
