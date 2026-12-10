"""Video of rigid_by_contact.py at work, in the writeup site's style (as render_labels.py: page, cards, fonts, colours).

    python pipeline/render_rigid_check.py --out rigid.mp4 [--title "..."] <run>:<track id>:<name>:<rigid|deformable> [...]

One panel per object, side by side: the clip with the object's mask outlined and, while a hand is on it, the points
followed over --gap frames, each drawn as its path: blue where one rigid motion explains it, red where it does not.
Under each panel a card: the object's name, what it truly is, the share of points not explained on this frame, the
object's score (the median over the frames that count), and a strip over the clip (bar height: that frame's share;
grey: handled but the points only slide, not counted; empty: not handled) with the playhead.
Panels from different clips play for the length of the longest; a shorter one holds its last frame.
"""
import argparse, json, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_labels as rl  # noqa: E402
import rigid_by_contact as rbc  # noqa: E402

BLUE, RED = rl.SEEN, rl.hexc("#e5484d")
HERE = os.path.dirname(os.path.abspath(__file__))


def analyse(run, tid, gap):
    f = "obj_masks_found.npz" if tid.startswith("found") else "obj_masks_big.npz"; i = int(tid.split("_")[1])
    M = np.load(os.path.join(run, f))["masks"][i]; HM = np.load(os.path.join(run, "hand_masks_sam2.npz"))["masks"].any(0); shape = M.shape[1:]
    cap = cv2.VideoCapture(os.path.join(run, "video.mp4")); col = []; T = min(len(M), len(HM))
    while len(col) < T:
        ok, im = cap.read()
        if not ok:
            break
        col.append(cv2.resize(im, (shape[1], shape[0])))
    T = len(col); gray = [cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) for c in col]; vs = (int(cap.get(3)), int(cap.get(4))); fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    fx, fy, cx, cy = json.load(open(os.path.join(run, "inputs.json")))["K"]; sx, sy = shape[1] / vs[0], shape[0] / vs[1]
    K = np.array([[fx * sx, 0, cx * sx], [0, fy * sy, cy * sy], [0, 0, 1.0]]); use, _ = rbc.handled_frames(M[:T], HM[:T]); ker = np.ones((5, 5), np.uint8)
    fr = []                                                             # per frame: (state, share, p, q, inliers); state none | few | slide | ok
    for t in range(T):
        u = t + gap; rec = ("none", None, None, None, None)
        if use[t] and u < T and use[u] and M[t].sum() >= 300 and M[u].sum() >= 300:
            rec = ("few", None, None, None, None); size = float(np.sqrt(M[t].sum()))
            ok0 = cv2.erode(M[t].astype(np.uint8), ker) & ~cv2.dilate(HM[t].astype(np.uint8), np.ones((9, 9), np.uint8))
            p = cv2.goodFeaturesToTrack(gray[t], maxCorners=400, qualityLevel=0.005, minDistance=4, mask=ok0)
            if p is not None and len(p) >= 25:
                q, st, _ = cv2.calcOpticalFlowPyrLK(gray[t], gray[u], p, None, **rbc.LK); r, st2, _ = cv2.calcOpticalFlowPyrLK(gray[u], gray[t], q, None, **rbc.LK)
                p, q, r = p[:, 0], q[:, 0], r[:, 0]; qi = np.clip(np.round(q).astype(int), 0, [shape[1] - 1, shape[0] - 1])
                keep = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm(r - p, axis=1) < 1.0) & cv2.dilate(M[u].astype(np.uint8), ker).astype(bool)[qi[:, 1], qi[:, 0]]
                keep &= ~cv2.dilate(HM[u].astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)[qi[:, 1], qi[:, 0]]
                p, q = p[keep], q[keep]
                if len(p) >= 25:
                    thr = max(2.0, 0.015 * size); _, ins = cv2.estimateAffinePartial2D(p, q, method=cv2.RANSAC, ransacReprojThreshold=thr)
                    E, inl = cv2.findEssentialMat(p, q, K, method=cv2.RANSAC, prob=0.999, threshold=thr)
                    if E is not None and inl is not None:
                        inl = inl[:, 0].astype(bool); slide = ins is not None and ins.mean() >= 0.9
                        rec = ("slide" if slide else "ok", 1 - float(inl.mean()), p, q, inl)
        fr.append(rec)
    sc = [r[1] for r in fr if r[0] == "ok"]
    return dict(col=col, M=M[:T], fr=fr, score=float(np.median(sc)) if sc else None, T=T, fps=fps, shape=shape)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("items", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--title", default="rigid or deformable")
    ap.add_argument("--gap", type=int, default=20); ap.add_argument("--fonts", default=os.path.join(HERE, "..", "outputs", "fonts")); a = ap.parse_args()
    F = rl.Fonts(a.fonts); panels = []
    for it in a.items:
        run, tid, name, truth = it.split(":"); d = analyse(run, tid, a.gap); d.update(name=name, truth=truth, tid=tid); panels.append(d)
    n = len(panels); PAD = rl.PAD; PW = 800 if n > 1 else 1000; PH = int(round(PW * panels[0]["shape"][0] / panels[0]["shape"][1])); CH = 168
    W = PAD * 2 + n * PW + (n - 1) * 24; H = PAD + 62 + PH + 20 + CH + PAD; W += W % 2; H += H % 2
    T = max(p["T"] for p in panels); fps = panels[0]["fps"]
    base = Image.new("RGB", (W, H), rl.BG); d = ImageDraw.Draw(base)
    d.text((PAD, PAD - 2), a.title, font=F.title, fill=rl.INK)
    sub = "points followed over %d frames while a hand is on the object" % a.gap; rl.tag(d, PAD, PAD + 34, sub, F)
    lx = PAD + d.textlength(sub.upper(), font=F.tag) + 32               # legend
    for colr, txt in ((BLUE, "moves with the rest: one rigid motion explains it"), (RED, "does not")):
        d.line((lx, PAD + 41, lx + 22, PAD + 41), fill=colr, width=3); d.text((lx + 30, PAD + 32), txt, font=F.body, fill=rl.BODY); lx += 30 + d.textlength(txt, font=F.body) + 28
    mask = Image.new("L", (PW, PH), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, PW - 1, PH - 1), 12, fill=255)
    vy = PAD + 62; cy0 = vy + PH + 20
    for k, p in enumerate(panels):                                      # static part of each card
        x0 = PAD + k * (PW + 24); rl.rr(d, (x0, cy0, x0 + PW, cy0 + CH), 10, fill=rl.WHITE, outline=rl.RULE)
        d.text((x0 + 18, cy0 + 14), p["name"], font=F.h, fill=rl.INK)
        rl.pill(d, x0 + 18 + d.textlength(p["name"], font=F.h) + 12, cy0 + 17, "truly " + p["truth"], "open", F)
        rl.tag(d, x0 + 18, cy0 + 52, "not explained, this frame", F); rl.tag(d, x0 + 250, cy0 + 52, "score: median over the clip", F)
        d.text((x0 + 250, cy0 + 68), "%.3f" % p["score"] if p["score"] is not None else "no evidence", font=F.h, fill=rl.INK)
        sx0, sx1, sy1 = x0 + 18, x0 + PW - 18, cy0 + CH - 18; p["strip"] = (sx0, sx1, sy1)
        d.line((sx0, sy1, sx1, sy1), fill=rl.RULE, width=1)
        for t, r in enumerate(p["fr"]):
            x = sx0 + (sx1 - sx0) * t / max(T - 1, 1)
            if r[0] == "ok":
                h_ = 4 + 40 * min(r[1], 0.3) / 0.3; d.line((x, sy1 - h_, x, sy1), fill=rl.SEEN2 if r[1] < 0.1 else RED, width=1)
            elif r[0] in ("slide", "few"):
                d.line((x, sy1 - 3, x, sy1), fill=rl.INK3, width=1)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", "%g" % fps, "-i", "-",
           "-c:v", "libx264", "-crf", "24", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for t in range(T):
        im = base.copy(); d = ImageDraw.Draw(im)
        for k, p in enumerate(panels):
            tt = min(t, p["T"] - 1); x0 = PAD + k * (PW + 24); s = PW / p["shape"][1]
            fr_ = cv2.resize(p["col"][tt], (PW, PH), interpolation=cv2.INTER_AREA)
            cs, _ = cv2.findContours(cv2.resize(p["M"][tt].astype(np.uint8), (PW, PH), interpolation=cv2.INTER_NEAREST), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(fr_, cs, -1, (255, 255, 255), 2, cv2.LINE_AA)
            st, sh, P_, Q_, inl = p["fr"][tt]
            if P_ is not None:
                for a_, b_, k_ in sorted(zip(P_, Q_, inl), key=lambda z: not z[2]):          # red drawn last, on top
                    c_ = BLUE[::-1] if k_ else RED[::-1]
                    cv2.line(fr_, (int(a_[0] * s), int(a_[1] * s)), (int(b_[0] * s), int(b_[1] * s)), c_, 2, cv2.LINE_AA); cv2.circle(fr_, (int(a_[0] * s), int(a_[1] * s)), 3, c_, -1, cv2.LINE_AA)
            im.paste(Image.fromarray(cv2.cvtColor(fr_, cv2.COLOR_BGR2RGB)), (x0, vy), mask)
            if st == "ok":
                d.text((x0 + 18, cy0 + 68), "%d%%" % round(100 * sh), font=F.h, fill=RED if sh >= 0.1 else rl.INK); rl.pill(d, x0 + 84, cy0 + 71, "%d points" % len(P_), "seen", F)
            elif st == "slide":
                d.text((x0 + 18, cy0 + 68), "–", font=F.h, fill=rl.MUTED); rl.pill(d, x0 + 44, cy0 + 71, "only sliding: not counted", "open", F)
            elif st == "few":
                d.text((x0 + 18, cy0 + 68), "–", font=F.h, fill=rl.MUTED); rl.pill(d, x0 + 44, cy0 + 71, "too few points", "open", F)
            else:
                d.text((x0 + 18, cy0 + 68), "–", font=F.h, fill=rl.MUTED); rl.pill(d, x0 + 44, cy0 + 71, "no hand on it", "open", F)
            sx0, sx1, sy1 = p["strip"]; x = sx0 + (sx1 - sx0) * t / max(T - 1, 1); d.line((x, sy1 - 50, x, sy1 + 4), fill=rl.INK, width=2)
        ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait(); print("wrote", a.out, W, H, T)


if __name__ == "__main__":
    main()
