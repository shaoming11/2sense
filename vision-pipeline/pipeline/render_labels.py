"""Video of the label rows in the writeup site's style: the clip on the left, the labels in cards on the side.

    python pipeline/render_labels.py <clip folder> [--actions action_segments_clean.json] [--contacts contact_segments.json]
        [--gt <folder with labels_gt.json>] [--out labels_side.mp4] [--fonts outputs/fonts] [--title "..."]

Style follows vision-pipeline/writeup/app/globals.css: page #fbfbf8, cards white with a #e3e3dc hairline and 10 px
corners, ink #23261f for headings and for ground truth, the observed blue #2563eb for the pipeline's estimate,
muted #7d837a for labels, pills in the site's met / miss / open colours, Hanken Grotesk for text and JetBrains Mono
for small uppercase tags. The fonts are the site's own: the Latin variable fonts next/font builds into
writeup/.next/static/media, instanced to static TTFs (Hanken 400/500/600, JetBrains Mono 400/500) in --fonts
(see the notebook, 8 Dec). Without them it falls back to PIL's default font.

Per hand, a card: the estimated action (verb, object, sentence) and the truth (OakInk2's primitive and sentence) with
the judge's verdict when <actions>.judge.json exists (judge_names.py), and whether each says the hand is in contact.
Below, a timeline card: per hand, estimated and true actions and contact over the whole clip, segments alternating
in shade so their edges show, and the playhead. Written straight to H.264 through ffmpeg (mp4v through OpenCV if
ffmpeg is missing).
"""
import argparse, json, os, shutil, subprocess, textwrap
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
HANDS = ("left", "right")
hexc = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
BG, SURF, INK, BODY, MUTED, RULE, WHITE = map(hexc, ("#fbfbf8", "#f3f3ee", "#23261f", "#454b44", "#7d837a", "#e3e3dc", "#ffffff"))
SEEN, SEEN2, SEEN3 = hexc("#2563eb"), hexc("#6d95f0"), hexc("#bcd0f8")
INK2, INK3 = hexc("#6b7068"), hexc("#b9bcb3")
PILL = {"met": (hexc("#dcefdf"), hexc("#24592f")), "miss": (hexc("#f6e3e3"), hexc("#8b2020")),
        "open": (SURF, MUTED), "seen": (hexc("#dbe6fc"), hexc("#1d4ed8"))}

W, H, PAD = 1680, 984, 28                     # canvas
VW = 1080                                     # video width on the canvas
PX = PAD + VW + 24                            # panel x
TL_H = 236                                    # timeline card height


class Fonts:
    def __init__(self, d):
        def f(name, size):
            p = os.path.join(d, name)
            return ImageFont.truetype(p, size) if os.path.exists(p) else ImageFont.load_default()
        self.h = f("HankenGrotesk-500.ttf", 22); self.h_s = f("HankenGrotesk-500.ttf", 18)
        self.body = f("HankenGrotesk-400.ttf", 15); self.label = f("HankenGrotesk-600.ttf", 13)
        self.pill = f("HankenGrotesk-600.ttf", 12); self.tag = f("JetBrainsMono-500.ttf", 12); self.mono = f("JetBrainsMono-400.ttf", 13)
        self.title = f("HankenGrotesk-500.ttf", 26)


def rr(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def pill(d, x, y, text, kind, F):
    bg, fg = PILL[kind]; tw = d.textlength(text, font=F.pill)
    rr(d, (x, y, x + tw + 16, y + 20), 10, fill=bg); d.text((x + 8, y + 3), text, font=F.pill, fill=fg)
    return x + tw + 16 + 6


def tag(d, x, y, text, F, col=MUTED):
    d.text((x, y), text.upper(), font=F.tag, fill=col)


def wrap(d, x, y, text, F, width_px, col=BODY, lines=2, lh=21):
    words, cur, out = text.split(), "", []
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=F.body) <= width_px:
            cur = t
        else:
            out.append(cur); cur = w
    if cur: out.append(cur)
    if len(out) > lines:
        out = out[:lines]; out[-1] = out[-1].rstrip(".,;") + "…"
    for k, ln in enumerate(out):
        d.text((x, y + k * lh), ln, font=F.body, fill=col)
    return y + lines * lh


def at(segs, hand, t):
    for i, s in enumerate(segs):
        if s["hand"] == hand and s["start"] <= t <= s["end"]:
            return i, s
    return None, None


def human(p):
    return p.replace("_", " ")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clip")
    ap.add_argument("--actions", default="action_segments_clean.json"); ap.add_argument("--contacts", default="contact_segments.json")
    ap.add_argument("--gt", default=""); ap.add_argument("--out", default="labels_side.mp4")
    ap.add_argument("--fonts", default=os.path.join(HERE, "..", "outputs", "fonts")); ap.add_argument("--title", default="")
    a = ap.parse_args(); C = a.clip; F = Fonts(a.fonts)
    load = lambda f, k: json.load(open(os.path.join(C, f)))[k] if os.path.exists(os.path.join(C, f)) else []
    A, K = load(a.actions, "actions"), load(a.contacts, "contacts")
    G = json.load(open(os.path.join(a.gt, "labels_gt.json"))) if a.gt else {"actions": [], "contacts": []}
    jp = os.path.join(C, a.actions + ".judge.json"); J = {o["true"]: o for o in json.load(open(jp))} if os.path.exists(jp) else {}
    cap = cv2.VideoCapture(os.path.join(C, "video.mp4")); fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    T = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); vw, vh = int(cap.get(3)), int(cap.get(4)); VH = int(round(vh * VW / vw))
    title = a.title or os.path.basename(os.path.normpath(C))

    # ---- static layer: page, video frame mask, timeline card ----
    base = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(base)
    d.text((PAD, PAD - 2), "action and contact labels", font=F.title, fill=INK)
    tag(d, PAD, PAD + 34, title, F)
    vy = PAD + 62
    mask = Image.new("L", (VW, VH), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, VW - 1, VH - 1), 12, fill=255)
    ty0 = vy + VH + 20; tx0, tx1 = PAD, W - PAD
    rr(d, (tx0, ty0, tx1, ty0 + TL_H), 10, fill=WHITE, outline=RULE)
    lx0, lx1 = tx0 + 150, tx1 - 22                                  # bar extent
    X = lambda f: lx0 + (lx1 - lx0) * f / max(T - 1, 1)
    rows = [("left", "estimate", A, True), ("left", "truth", G["actions"], True), ("left", "contact", None, False),
            ("right", "estimate", A, True), ("right", "truth", G["actions"], True), ("right", "contact", None, False)]
    ry = ty0 + 34; tag(d, tx0 + 18, ty0 + 12, "timeline", F)
    for s in range(0, int(T / fps) + 1, 5):                         # time ticks every 5 s
        x = X(s * fps); d.line((x, ty0 + 26, x, ty0 + TL_H - 26), fill=SURF, width=1)
        d.text((x - 8, ty0 + TL_H - 22), "%ds" % s, font=F.tag, fill=MUTED)
    row_y = {}
    for k, (h, name, segs, is_act) in enumerate(rows):
        y = ry + k * 30 + (8 if h == "right" else 0); row_y[(h, name)] = y
        if name == "estimate":
            d.text((tx0 + 18, y + 2), h + " hand", font=F.label, fill=INK)
        tag(d, tx0 + 96, y + 3, {"estimate": "est", "truth": "true", "contact": "touch"}[name], F)
        if is_act:
            mine = sorted([s for s in segs if s["hand"] == h], key=lambda s: s["start"])
            for i, s in enumerate(mine):
                col = (SEEN if i % 2 == 0 else SEEN2) if name == "estimate" else (INK if i % 2 == 0 else INK2)
                rr(d, (X(s["start"]), y + 2, max(X(s["end"]), X(s["start"]) + 3), y + 20), 4, fill=col)
        else:                                                       # contact: estimate above, truth below, thin
            for s in [s for s in K if s["hand"] == h]:
                rr(d, (X(s["start"]), y + 2, max(X(s["end"]), X(s["start"]) + 3), y + 9), 3, fill=SEEN3)
            for s in [s for s in G["contacts"] if s["hand"] == h]:
                rr(d, (X(s["start"]), y + 13, max(X(s["end"]), X(s["start"]) + 3), y + 20), 3, fill=INK3)
    # legend
    lgx = tx1 - 420; lgy = ty0 + 10
    for col, txt in ((SEEN, "estimate"), (INK, "ground truth"), (SEEN3, "est contact"), (INK3, "true contact")):
        rr(d, (lgx, lgy + 4, lgx + 14, lgy + 14), 3, fill=col); d.text((lgx + 20, lgy), txt, font=F.label, fill=MUTED); lgx += 22 + d.textlength(txt, font=F.label) + 18

    # ---- writer ----
    out_path = os.path.join(C, a.out)
    if shutil.which("ffmpeg"):
        proc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(fps),
                                 "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", out_path], stdin=subprocess.PIPE)
        write = lambda im: proc.stdin.write(im.tobytes())
    else:
        vw_ = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H)); proc = None
        write = lambda im: vw_.write(np.asarray(im)[:, :, ::-1])

    cw = W - PAD - PX; card_h = (VH - 16) // 2
    for t in range(T):
        ok, fr = cap.read()
        if not ok:
            break
        im = base.copy(); d = ImageDraw.Draw(im)
        im.paste(Image.fromarray(cv2.resize(fr, (VW, VH), interpolation=cv2.INTER_AREA)[:, :, ::-1]), (PAD, vy), mask)
        # time chip on the video
        chip = "%5.1f s   frame %d" % (t / fps, t); tw = d.textlength(chip, font=F.mono)
        rr(d, (PAD + 14, vy + 14, PAD + 14 + tw + 20, vy + 40), 13, fill=(255, 255, 255)); d.text((PAD + 24, vy + 19), chip, font=F.mono, fill=INK)
        for k, h in enumerate(HANDS):
            y0 = vy + k * (card_h + 16); rr(d, (PX, y0, PX + cw, y0 + card_h), 10, fill=WHITE, outline=RULE)
            x = PX + 18; y = y0 + 14
            tag(d, x, y, h + " hand", F, INK)
            _, ek = at(K, h, t); _, gk = at(G["contacts"], h, t)
            pills = [("est: touching" if ek else "est: free", "seen" if ek else "open")]
            if a.gt:
                pills.append(("true: touching" if gk else "true: free", "met" if gk else "open"))
            px = PX + cw - 18 - sum(d.textlength(tx, font=F.pill) + 22 for tx, _ in pills) + 6       # right-aligned
            for tx, kind in pills:
                px = pill(d, px, y - 3, tx, kind, F)
            y += 30
            _, e = at(A, h, t)
            d.ellipse((x, y + 6, x + 8, y + 14), fill=SEEN); d.text((x + 14, y + 1), "estimate", font=F.label, fill=MUTED); y += 22
            if e:
                head = (e.get("verb", "") + (" · " + e["object"] if e.get("object") else "")).strip()
                d.text((x, y), head[:60], font=F.h, fill=INK); y += 30
                y = wrap(d, x, y, e.get("desc", ""), F, cw - 36)
            else:
                d.text((x, y), "no action", font=F.h_s, fill=MUTED); y += 30 + 42
            if a.gt:
                y += 8; i, g = at(G["actions"], h, t)
                d.ellipse((x, y + 6, x + 8, y + 14), fill=INK); d.text((x + 14, y + 1), "ground truth", font=F.label, fill=MUTED)
                if g is not None:
                    jm = J.get(G["actions"].index(g))
                    if jm is not None:
                        pill(d, x + 120, y - 1, "same action" if jm["same"] else "different", "met" if jm["same"] else "miss", F)
                y += 22
                if g:
                    d.text((x, y), human(g["primitive"]), font=F.h_s, fill=INK); y += 26
                    wrap(d, x, y, g.get("desc", "") if g["primitive"] != "hold" else "Holds or steadies an object while the other hand works.", F, cw - 36, lines=1)
                else:
                    d.text((x, y), "no action", font=F.h_s, fill=MUTED)
        xp = X(t); d.line((xp, ty0 + 30, xp, ty0 + TL_H - 26), fill=INK, width=2); d.ellipse((xp - 4, ty0 + 26, xp + 4, ty0 + 34), fill=INK)
        write(im)
    if proc:
        proc.stdin.close(); proc.wait()
    else:
        vw_.release()
    print("wrote", out_path, "%d frames" % T)


if __name__ == "__main__":
    main()
