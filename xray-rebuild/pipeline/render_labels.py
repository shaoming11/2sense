"""Video of the label rows: the clip on the left, the labels on the side. Runs on a Mac.

    python pipeline/render_labels.py <clip folder> [--actions action_segments.json] [--contacts contact_segments.json]
        [--gt <folder with labels_gt.json>] [--out labels_side.mp4] [--panel 560]

Side panel, per hand (left hand blue, right hand orange):
    ESTIMATE  the action segment covering this frame (verb, object, sentence) and whether L.1 says in contact;
    TRUTH     OakInk2's primitive and sentence, and contact drawn from the true meshes (only with --gt).
Below, a timeline of the whole clip: rows for each hand's estimated and true actions and contact, one colour per
action (the same colour for an estimate and a truth the scorer would call a match is not attempted), and a playhead.
With a judge file (<actions>.judge.json, judge_names.py) the truth line shows whether the judge called the
overlapping estimate the same action.
"""
import argparse, json, os, textwrap
import cv2
import numpy as np

HANDS = ("left", "right")
HCOL = {"left": (230, 150, 40), "right": (40, 140, 255)}       # BGR: blue, orange
WHITE, GREY, DARK = (235, 235, 235), (140, 140, 140), (30, 30, 30)


def colour(key):
    h = abs(hash(key)) % 180
    c = cv2.cvtColor(np.uint8([[[h, 160, 220]]]), cv2.COLOR_HSV2BGR)[0, 0]
    return tuple(int(x) for x in c)


def at(segs, hand, t):
    for i, s in enumerate(segs):
        if s["hand"] == hand and s["start"] <= t <= s["end"]:
            return i, s
    return None, None


def put(img, txt, x, y, col=WHITE, scale=0.5, th=1):
    cv2.putText(img, txt, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, col, th, cv2.LINE_AA)


def wrap(img, txt, x, y, width_chars, col=WHITE, scale=0.45, line=17, max_lines=2):
    for k, ln in enumerate(textwrap.wrap(txt, width_chars)[:max_lines]):
        put(img, ln, x, y + k * line, col, scale)
    return y + max_lines * line


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clip")
    ap.add_argument("--actions", default="action_segments.json"); ap.add_argument("--contacts", default="contact_segments.json")
    ap.add_argument("--gt", default=""); ap.add_argument("--out", default="labels_side.mp4"); ap.add_argument("--panel", type=int, default=560)
    a = ap.parse_args(); C = a.clip
    A = json.load(open(os.path.join(C, a.actions)))["actions"] if os.path.exists(os.path.join(C, a.actions)) else []
    K = json.load(open(os.path.join(C, a.contacts)))["contacts"] if os.path.exists(os.path.join(C, a.contacts)) else []
    G = json.load(open(os.path.join(a.gt, "labels_gt.json"))) if a.gt else {"actions": [], "contacts": []}
    jp = os.path.join(C, a.actions + ".judge.json"); J = {o["true"]: o for o in json.load(open(jp))} if os.path.exists(jp) else {}
    cap = cv2.VideoCapture(os.path.join(C, "video.mp4")); fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    T = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    TL = 150                                                       # timeline height under the video
    out = cv2.VideoWriter(os.path.join(C, a.out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W + a.panel, H + TL))

    # static timeline
    rows = []
    for h in HANDS:
        rows += [(h, "est action", A, True), (h, "true action", G["actions"], True), (h, "est contact", K, False), (h, "true contact", G["contacts"], False)]
    tl = np.full((TL, W + a.panel, 3), DARK, np.uint8); x0, x1 = 110, W + a.panel - 10; rh = (TL - 10) // len(rows)
    X = lambda f: int(x0 + (x1 - x0) * f / max(T - 1, 1))
    for r, (h, name, segs, is_act) in enumerate(rows):
        y = 5 + r * rh
        put(tl, ("L " if h == "left" else "R ") + name, 6, y + rh - 4, HCOL[h], 0.38)
        cv2.rectangle(tl, (x0, y + 1), (x1, y + rh - 2), (55, 55, 55), -1)
        for s in segs:
            if s["hand"] != h:
                continue
            col = colour(s.get("primitive") or (s.get("verb", "") + " " + s.get("object", ""))) if is_act else HCOL[h]
            cv2.rectangle(tl, (X(s["start"]), y + 1), (X(s["end"]), y + rh - 2), col, -1)

    for t in range(T):
        ok, im = cap.read()
        if not ok:
            break
        canvas = np.full((H + TL, W + a.panel, 3), DARK, np.uint8); canvas[:H, :W] = im
        p = canvas[:H, W:]; put(p, "t = %.1f s   frame %d" % (t / fps, t), 12, 24, WHITE, 0.55, 1)
        y = 50
        for h in HANDS:
            put(p, ("LEFT HAND" if h == "left" else "RIGHT HAND"), 12, y, HCOL[h], 0.6, 2); y += 22
            _, e = at(A, h, t); _, ek = at(K, h, t)
            put(p, "estimate" + ("   [contact]" if ek else "   [no contact]"), 12, y, GREY, 0.45); y += 18
            if e:
                put(p, "%s  %s" % (e.get("verb", ""), e.get("object", "")), 22, y, WHITE, 0.55, 1); y += 18
                y = wrap(p, e.get("desc", ""), 22, y, 58, (200, 200, 200))
            else:
                put(p, "-", 22, y, GREY); y += 18 + 34
            if a.gt:
                i, g = at(G["actions"], h, t); _, gk = at(G["contacts"], h, t)
                y += 6; put(p, "truth" + ("   [contact]" if gk else "   [no contact]"), 12, y, GREY, 0.45); y += 18
                if g:
                    jm = J.get(G["actions"].index(g))
                    tag = "" if jm is None else ("   judge: same" if jm["same"] else "   judge: different")
                    put(p, g["primitive"].replace("_", " ") + tag, 22, y, (120, 230, 120) if (jm and jm["same"]) else (WHITE if jm is None else (110, 110, 240)), 0.55, 1); y += 18
                    y = wrap(p, g.get("desc", "") if g["primitive"] != "hold" else "holds or steadies an object", 22, y, 58, (200, 200, 200))
                else:
                    put(p, "- (no action)", 22, y, GREY); y += 18 + 34
            y += 16
        canvas[H:] = tl; cv2.line(canvas, (X(t), H), (X(t), H + TL), (255, 255, 255), 1)
        out.write(canvas)
    out.release()
    print("wrote", os.path.join(C, a.out), "%d frames" % T)


if __name__ == "__main__":
    main()
