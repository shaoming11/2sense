"""Row L.2 cleanup: drop segments where the hand does nothing to an object. PROPOSED. Runs on a Mac, text only.

    python pipeline/action_cleanup.py <clip folder> [--in action_segments.json] [--out action_segments_clean.json]
        [--min_frames 0]

Why: with Qwen3-VL-32B on the 16 sweep 3 clips, 37 of 83 estimated segments overlapped no true action (IoU under
0.25), and nearly all of them were the hands moving to or resting on the table at the start and end of a recording:
"move hand", "place hand on table", "place hand on mat", with the hand or the surface as the object. The prompt asks
for these to be left out; the model does not always comply. This applies the same instruction after the fact.

Rule: a segment is idle, and dropped, when its object is the hand itself or a support surface (table, mat, cutting
mat, desk, surface, counter, board) and its verb is one of placing, putting, moving, resting, lowering, raising,
lifting or reaching, or when its verb or sentence says the hand rests or is idle. Segments shorter than --min_frames
are dropped too (0 = off). Nothing from any dataset's annotation is used.

--dedupe: of two segments of one hand that overlap by more than half of the shorter, the shorter is dropped (the model
sometimes gives one hand two actions over the same frames). --merge_gap N: consecutive segments of one hand on the same
object (same head noun) at most N frames apart become one ("pick up the bottle", then "place the bottle").

Writes <clip>/<out>: the input with "actions" filtered and the dropped ones under "dropped".
"""
import argparse, json, os, re

SURFACES = {"hand", "hands", "left hand", "right hand", "table", "tabletop", "mat", "cutting mat", "desk", "surface",
            "counter", "board", "black block", "work surface"}
IDLE_VERBS = re.compile(r"^(place|put|move|rest|lower|raise|lift|reach|position|set)\b")
IDLE_TEXT = re.compile(r"\b(rests?|resting|idle|does nothing|stays still)\b")


def idle(s):
    v, o, d = s.get("verb", "").lower().strip(), s.get("object", "").lower().strip(), s.get("desc", "").lower()
    o = re.sub(r"^(the|a|an)\s+", "", o)
    if IDLE_TEXT.search(v) or (IDLE_TEXT.search(d) and o in SURFACES):
        return True
    if o in SURFACES and IDLE_VERBS.search(v):
        return True
    return bool(re.search(r"\b(hand|hands)\b", v) and IDLE_VERBS.search(v))      # "move hand", "place hand on table"


def noun(o):
    o = re.sub(r"^(the|a|an)\s+", "", o.lower().strip())
    return o.split()[-1] if o else ""                               # head noun: "wooden test tube holder" -> "holder"


def dedupe(acts):
    """Two segments of one hand overlapping by more than half of the shorter: keep the longer."""
    acts = sorted(acts, key=lambda s: -(s["end"] - s["start"])); keep, drop = [], []
    for s in acts:
        if any(k["hand"] == s["hand"] and min(k["end"], s["end"]) - max(k["start"], s["start"]) + 1 > 0.5 * (s["end"] - s["start"] + 1) for k in keep):
            drop.append(s)
        else:
            keep.append(s)
    return sorted(keep, key=lambda s: (s["start"], s["hand"])), drop


def merge_same_object(acts, gap):
    """Consecutive segments of one hand on the same object (head noun), at most gap frames apart, become one."""
    out = []
    for h in ("left", "right"):
        cur = None
        for s in sorted([x for x in acts if x["hand"] == h], key=lambda x: x["start"]):
            if cur and noun(s.get("object", "")) and noun(s.get("object", "")) == noun(cur.get("object", "")) and s["start"] - cur["end"] <= gap:
                cur["end"] = max(cur["end"], s["end"]); cur["desc"] = cur.get("desc", "").rstrip(".") + "; then " + s.get("desc", "")
                cur["verb"] = cur.get("verb", "") + " / " + s.get("verb", ""); cur.setdefault("merged_from", 1); cur["merged_from"] += 1
            else:
                if cur: out.append(cur)
                cur = dict(s)
        if cur: out.append(cur)
    return sorted(out, key=lambda s: (s["start"], s["hand"]))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clip")
    ap.add_argument("--in", dest="inp", default="action_segments.json"); ap.add_argument("--out", default="action_segments_clean.json")
    ap.add_argument("--min_frames", type=int, default=0)
    ap.add_argument("--dedupe", action="store_true", help="drop the shorter of two segments of one hand that overlap by more than half of it")
    ap.add_argument("--merge_gap", type=int, default=-1, help="merge consecutive same-hand segments on the same object at most this many frames apart (-1 = off)")
    a = ap.parse_args()
    src = json.load(open(os.path.join(a.clip, a.inp))); keep, drop = [], []
    for s in src["actions"]:
        (drop if idle(s) or s["end"] - s["start"] + 1 < a.min_frames else keep).append(s)
    if a.dedupe:
        keep, d2 = dedupe(keep); drop += d2
    if a.merge_gap >= 0:
        keep = merge_same_object(keep, a.merge_gap)
    json.dump(dict(src, actions=keep, dropped=drop, cleaned=dict(rule="idle: object is the hand or a support surface with a "
                                                                     "placing or moving verb, or the hand rests", min_frames=a.min_frames,
                                                                dedupe=a.dedupe, merge_gap=a.merge_gap)),
              open(os.path.join(a.clip, a.out), "w"), indent=1)
    print("%s: kept %d, dropped %d (%s)" % (os.path.basename(os.path.normpath(a.clip)), len(keep), len(drop),
                                             "; ".join("%s %s" % (s.get("verb", ""), s.get("object", "")) for s in drop)[:150]))


if __name__ == "__main__":
    main()
