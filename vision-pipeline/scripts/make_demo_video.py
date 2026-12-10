"""Build the 2sense demo video: title, the pipeline working, then one clip per stage.
Style after supermimic.github.io: light grey page, bold Apple-style headline, rounded card, pill caption."""
import subprocess, os
from PIL import Image, ImageDraw, ImageFont

S = "/tmp/2sense-demo-build"  # intermediate files
os.makedirs(S, exist_ok=True)
X = "/Users/shaoming/Documents/GitHub/touchy/vision-pipeline"
M = f"{X}/writeup/public/media"
O = f"{X}/outputs"
OUT = f"{O}/2sense-demo.mp4"
W, H, FPS = 1920, 1080, 30
BG = (245, 245, 247)
INK = (29, 29, 31)
GREY = (110, 110, 115)
BLUE = (0, 113, 227)
PILL = (232, 232, 237)
FADE = 0.35
SF = "/System/Library/Fonts/SFNS.ttf"


def font(size, weight="Bold"):
    f = ImageFont.truetype(SF, size)
    f.set_variation_by_name(weight)
    return f


def tw(d, text, f):
    b = d.textbbox((0, 0), text, font=f)
    return b[2] - b[0]


def rounded_mask(w, h, r):
    m = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), r * 4, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def card_box(aspect, top=232, max_w=1760, max_h=704):
    w = min(max_w, max_h * aspect)
    h = w / aspect
    w, h = int(w) // 2 * 2, int(h) // 2 * 2
    x = (W - w) // 2 // 2 * 2
    y = top + (max_h - h) // 2 // 2 * 2
    return x, y, w, h


def overlay_png(path, eyebrow, eyebrow_color, headline, box, pill, tags=()):
    """Page with a rounded hole at box (x, y, w, h); the clip shows through the hole."""
    x, y, w, h = box
    im = Image.new("RGBA", (W, H), BG + (255,))
    hole = rounded_mask(w, h, 30)
    alpha = Image.new("L", (W, H), 255)
    alpha.paste(Image.eval(hole, lambda v: 255 - v), (x, y))
    im.putalpha(alpha)
    d = ImageDraw.Draw(im)
    fe, fh = font(30, "Semibold"), font(64, "Bold")
    d.text(((W - tw(d, eyebrow, fe)) / 2, 62), eyebrow, font=fe, fill=eyebrow_color)
    d.text(((W - tw(d, headline, fh)) / 2, 106), headline, font=fh, fill=INK)
    # small tags over the picture (top-left of each panel)
    ft = font(22, "Semibold")
    for tx, ty, t in tags:
        pw = tw(d, t, ft) + 32
        d.rounded_rectangle((x + tx, y + ty, x + tx + pw, y + ty + 40), 20, fill=(255, 255, 255, 225))
        d.text((x + tx + 16, y + ty + 7), t, font=ft, fill=INK)
    # pill caption under the card, as on the SuperMimic hero
    bold, grey = pill
    fb, fg = font(26, "Semibold"), font(23, "Regular")
    pw = max(tw(d, bold, fb), tw(d, grey, fg)) + 64
    py = y + h + 24
    px = (W - pw) // 2
    d.rounded_rectangle((px, py, px + pw, py + 84), 30, fill=PILL + (255,))
    d.text((px + 32, py + 12), bold, font=fb, fill=INK)
    d.text((px + 32, py + 46), grey, font=fg, fill=GREY)
    im.save(path)


def title_png(path):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f1, f2 = font(230, "Bold"), font(58, "Medium")
    t1, t2 = "2sense", "An egocentric video pipeline."
    d.text(((W - tw(d, t1, f1)) / 2, 318), t1, font=f1, fill=INK)
    d.text(((W - tw(d, t2, f2)) / 2, 628), t2, font=f2, fill=GREY)
    im.save(path)


def run(cmd):
    print(" ".join(cmd[-1:]))
    subprocess.run(cmd, check=True)


ENC = ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]
bgc = "0x%02x%02x%02x" % BG


def segment(name, dur, src_filter, inputs, box, png):
    """src_filter turns the inputs into [clip]; it is scaled into box and put under png."""
    x, y, w, h = box
    fc = (
        f"{src_filter};[clip]scale={w}:{h}:flags=lanczos,setsar=1,fps={FPS}[v];"
        f"color=c={bgc}:s={W}x{H}:r={FPS}:d={dur}[bg];"
        f"[bg][v]overlay={x}:{y}:shortest=1[b];"
        f"[b][{len(inputs)}:v]overlay=0:0,format=yuv420p,"
        f"fade=t=in:st=0:d={FADE}:color={bgc},fade=t=out:st={dur - FADE:.3f}:d={FADE}:color={bgc}[out]"
    )
    args = ["ffmpeg", "-v", "error", "-y"]
    for i in inputs:
        args += i
    args += ["-loop", "1", "-i", png, "-filter_complex", fc, "-map", "[out]", "-t", str(dur)] + ENC + [f"{S}/seg_{name}.mp4"]
    run(args)


def clip(path, start, dur, speed=1.0):
    return ["-ss", str(start), "-t", str(dur * speed + 0.5), "-i", path]


segs = []

# 0. Title
T0 = 2.5
title_png(f"{S}/title.png")
run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={bgc}:s={W}x{H}:r={FPS}:d={T0}",
     "-loop", "1", "-i", f"{S}/title.png", "-filter_complex",
     f"[0][1]overlay=0:'18*pow(max(0\\,1-t/0.9)\\,2)',format=yuv420p,"
     f"fade=t=in:st=0:d=0.5:color={bgc},fade=t=out:st={T0 - FADE}:d={FADE}:color={bgc}[out]",
     "-map", "[out]", "-t", str(T0)] + ENC + [f"{S}/seg_0title.mp4"])
segs.append("0title")

D = 3.6  # each stage

# 1. It working: one head-camera video in, a human in MuJoCo out (box-sim: source | sim head cam | sim outside)
box = card_box(1280 / 340)
overlay_png(f"{S}/o_hero.png", "2sense", INK, "One head-camera video in. A human replays it.", box,
            ("Hands, objects, contact and actions, in 3D.", "From colour video alone: no depth sensor, no IMU."),
            tags=[(18, 18, "Video in"), (box[2] // 2 + 18, 18, "MuJoCo out")])
segment("1hero", 4.2,
        "[0:v]crop=640:340:0:22[a];[0:v]crop=640:340:1280:22[b];[a][b]hstack[clip]",
        [clip(f"{M}/box-sim.mp4", 6.8, 4.2)], box, f"{S}/o_hero.png")
segs.append("1hero")

stages = [
    # name, eyebrow, headline, pill, src path, start, speed, crop filter, cropped aspect, tags
    ("2camera", "Stage 1 of 6 · Camera and world", "Where the camera went, and which way is down.",
     ("Camera path, metric depth, gravity, the table.", "HaWoR's SLAM and Metric3D, from colour alone."),
     f"{M}/nb/world-3d.mp4", 3.0, 1.6, "crop=960:460:0:80", 960 / 460, []),
    ("3hands", "Stage 2 of 6 · Hand tracking", "Both hands in 3D, every frame.",
     ("Dyn-HaMR with its motion prior.", "One fit over the whole clip keeps the hands steady."),
     f"{O}/chain/hvd_s08/overlay_clip_dynhamr_prior.mp4", 2.0, 1.0, "crop=840:578:0:22", 840 / 578, []),
    ("4objects", "Stage 3 of 6 · Object tracking", "It finds what the hands touch, and follows it.",
     ("Hands23, SAM 2, SAM 3D Objects, MegaPose.", "Blue points move with the mug as one rigid body."),
     f"{M}/rigid-check-mug.mp4", 4.6, 1.0, "crop=1000:566:28:90", 1000 / 566, []),
    ("5hidden", "Stage 4 of 6 · Hidden hands", "Hands it can't see, it still places.",
     ("A motion prior, kept on the forearm's line.", "The left hand goes behind the box. Left: without the repair. Right: with it."),
     f"{M}/hidden-hands-3way.mp4", 16.5, 1.0, "crop=1260:430:630:20", 1260 / 430, []),
    ("6labels", "Stage 5 of 6 · Action and contact labels", "Who touches what, and what they're doing.",
     ("Contact, grasp and release; action segments.", "Actions named by a vision-language model."),
     f"{O}/labels_videos/scene_03__A007_233b93f6_labels_site.mp4", 20.8, 1.0, "crop=1680:892:0:84", 1680 / 892, []),
]
for name, eb, hl, pill, path, start, speed, crop, aspect, tags in stages:
    box = card_box(aspect)
    png = f"{S}/o_{name}.png"
    overlay_png(png, eb, BLUE, hl, box, pill, tags)
    f = f"[0:v]{crop},setpts=PTS/{speed}[clip]"
    segment(name, D, f, [clip(path, start, D, speed)], box, png)
    segs.append(name)

# 6. Sim: the outside view large, source and head camera stacked beside it (sim-playback: 3 panels of 533x302)
box = card_box(798 / 280)
bw = box[2] * 2 // 3 // 2 * 2
overlay_png(f"{S}/o_7sim.png", "Stage 6 of 6 · Retarget in sim", BLUE, "Replayed on a human in MuJoCo.", box,
            ("Kinematic playback of the whole clip.", "The arms follow the hands inside joint limits."),
            tags=[(18, 18, "MuJoCo"), (bw + 14, 14, "Video in"), (bw + 14, box[3] // 2 + 10, "Sim, head camera")])
segment("7sim", D,
        "[0:v]crop=532:280:1066:22[big];[0:v]crop=532:280:0:22,scale=266:140[s];"
        "[0:v]crop=532:280:533:22,scale=266:140[h];[s][h]vstack[col];[big][col]hstack[clip]",
        [clip(f"{M}/nb/sim-playback.mp4", 10.0, D)], box, f"{S}/o_7sim.png")
segs.append("7sim")

with open(f"{S}/list.txt", "w") as fh:
    for s in segs:
        fh.write(f"file '{S}/seg_{s}.mp4'\n")
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{S}/list.txt"] + ENC + ["-movflags", "+faststart", OUT])
print(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", OUT],
                     capture_output=True, text=True).stdout)
