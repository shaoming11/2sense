#!/usr/bin/env python3
"""Draw all six hand pads in place on a hand outline, 1:1 on one A4 page.

Usage: python3 hardware/fpc/overview.py
Needs references/ (run scripts/fetch_refs.sh). Writes build/overview_hand.svg, plus
build/overview_hand.pdf if rsvg-convert is installed.

The hand is a schematic RIGHT hand seen from the palm side, built from the male-mean
dimensions the pads are sized to (Greiner 1991, docs/hardware-design.md 4.6). It is not
a tracing of anyone's hand. Finger-base heights, finger spacing, the wrist taper and the
thumb's position and angle are estimates chosen to look like a hand: change HAND below
when ruler measurements exist.

Each pad is the drive-side board (the one with the wider tail), as on the print sheets.
Tails are cut off close to the pad: on the glove they fold round to the back of the hand. The middle
and ring tails are cut shortest, because laid flat they would lie across the next finger.
"""
import json, math, pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
GEN = HERE.parents[1] / "references/FlexiTac/flexitac-gen"
sys.path.insert(0, str(GEN))
from engine import generate_design  # noqa: E402
from engine.profile import load_profile  # noqa: E402

BUILD = HERE / "build"
W, H = 210.0, 297.0  # A4, mm
X0, Y0 = 44.0, 262.0  # page position of the hand origin (little-finger edge of the palm, wrist crease)
STUB = {"index": 14.0, "little": 14.0, "middle": 2.5, "ring": 2.5, "thumb": 8.0, "palm": 12.0}  # mm of tail drawn

# Hand frame: x across the palm from the little-finger edge, y from the wrist crease toward the fingertips.
HAND = {
    "breadth": 90.4,  # [src] hand breadth at the knuckles
    "length": 194.1,  # [src] hand length (not used to draw: palm + middle finger gives 194.3)
    "wrist": 66.0,  # [src] wrist breadth at the crease
    # digit: (centre x [est], base y [est; middle is src palm length], length [src], breadth [src])
    "little": (11.5, 91.0, 64.7, 17.4),
    "ring": (32.0, 105.0, 79.2, 18.5),
    "middle": (53.5, 110.5, 83.8, 19.8),
    "index": (76.0, 104.0, 75.3, 20.1),
    # thumb: base centre [est], angle from straight up toward the thumb side in degrees [est], length [src], breadth [src]
    "thumb": ((93.0, 54.0), 45.0, 69.7, 24.0),
}
# pad -> (design, which side the tail leaves: +1 thumb side, -1 little-finger side)
FINGERS = {"index": ("finger_long", +1), "middle": ("finger_long", +1), "ring": ("finger_long", -1), "little": ("finger_short", -1)}
COLOR = {"finger_long": "#1f6fb2", "finger_short": "#2a9d8f", "thumb": "#c2571a", "palm": "#7a4fb5"}
CURL = 5.0  # mm of taxel field past the fingertip, to curl over it


def page(p):
    return (X0 + p[0], Y0 - p[1])


def rot(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return lambda p: (c * p[0] - s * p[1], s * p[0] + c * p[1])


def path(pts):
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in map(page, pts)) + " Z"


def drive_board(key):
    d = json.loads((HERE / "designs" / f"{key}.json").read_text())          # the thumb has its own design file (same matrix as the long finger pad)
    prof = load_profile(d["template_id"]); prof["limits"]["maximum_tail_length_mm"] = 320.0      # as in generate.py: the tails are longer than the generator's 200 mm cap
    r = generate_design(d, profile=prof)
    assert r["ok"], key
    role = "row" if key == "palm" else "column"
    return r["boards"][role]


def placed(board, angle, field_centre_at, stub):
    """Rotate the board by angle and move it so the centre of its taxel field lands on field_centre_at."""
    g = board["grid_registration"]["active_region"]
    R = rot(angle)
    c = R((g["x"] + g["width"] / 2, g["y"] + g["height"] / 2))
    T = lambda p: (R(p)[0] - c[0] + field_centre_at[0], R(p)[1] - c[1] + field_centre_at[1])
    w, h, t = board["metrics"]["outline_width_mm"], board["metrics"]["outline_height_mm"], board["tail"]["length_mm"]
    tc = board["tail"]["bounds"]["x"] + board["tail"]["bounds"]["width"] / 2
    return {
        "outline": [T(p) for p in board["outline"]["points"]],
        "field": [T(p) for p in ((g["x"], g["y"]), (g["x"] + g["width"], g["y"]), (g["x"] + g["width"], g["y"] + g["height"]), (g["x"], g["y"] + g["height"]))],
        "clip": [T(p) for p in ((-1, t - stub), (w + 1, t - stub), (w + 1, h + 1), (-1, h + 1))],
        "tail_mid": T((tc, t - stub)),
        "tail_end": T((tc, t - stub - min(7.0, stub + 1.5))),
        "tail_len": t,
    }


def main():
    BUILD.mkdir(exist_ok=True)
    boards = {k: drive_board(k) for k in COLOR}
    out, labels, pads = [], [], []

    # ---- hand outline: every shape drawn dark and slightly fat, then again in skin tone, so only the union's edge shows
    b, wr = HAND["breadth"], HAND["wrist"]
    wl = (b - wr) / 2
    palm = [(wl, 0), (wl + wr, 0), (b + 1.5, 24), (b + 2.5, 50), (b, 84), (b, HAND["index"][1]), (HAND["middle"][0], HAND["middle"][1] + 2),
            (HAND["ring"][0], HAND["ring"][1] + 1), (0, HAND["little"][1]), (0, 58), (3, 24)]
    sticks = []
    for d in ("little", "ring", "middle", "index"):
        cx, by, ln, br = HAND[d]
        sticks.append(((cx, by - 14), (cx, by + ln - br / 2), br))
    (tx, ty), ta, tl, tb = HAND["thumb"]
    tdir = (math.sin(math.radians(ta)), math.cos(math.radians(ta)))
    sticks.append(((tx - 12 * tdir[0], ty - 12 * tdir[1]), (tx + (tl - tb / 2) * tdir[0], ty + (tl - tb / 2) * tdir[1]), tb))
    for fat, col in ((1.0, "#8a6a55"), (0.0, "#f6e3d3")):
        out.append(f'<path d="{path(palm)}" fill="{col}" stroke="{col}" stroke-width="{4 + fat}" stroke-linejoin="round"/>')
        for a, e, br in sticks:
            (ax, ay), (ex, ey) = page(a), page(e)
            out.append(f'<line x1="{ax:.2f}" y1="{ay:.2f}" x2="{ex:.2f}" y2="{ey:.2f}" stroke="{col}" stroke-width="{br + fat}" stroke-linecap="round"/>')

    # ---- pads
    for d, (key, side) in FINGERS.items():
        cx, by, ln, br = HAND[d]
        g = boards[key]["grid_registration"]["active_region"]
        pads.append((key, d, placed(boards[key], 90 * side, (cx, by + ln + CURL - g["width"] / 2), STUB[d])))
    g = boards["thumb"]["grid_registration"]["active_region"]
    far = tl + CURL - g["width"] / 2                       # same layout as a finger pad: tail off the middle of one long side
    pads.append(("thumb", "thumb", placed(boards["thumb"], 90 - ta, (tx + far * tdir[0], ty + far * tdir[1]), STUB["thumb"])))
    g = boards["palm"]["grid_registration"]["active_region"]
    # As the user tapes it: turned a quarter turn, long side parallel to the knuckles, top edge 5 mm below the index
    # finger's base, tail pointing at the thumb so it passes through the gap between thumb and index finger.
    body = boards["palm"]["metrics"]["outline_height_mm"] - boards["palm"]["tail"]["length_mm"]
    pads.append(("palm", "palm", placed(boards["palm"], 90, (b / 2 - (body - g["height"]) / 2, HAND["index"][1] - 5 - boards["palm"]["metrics"]["outline_width_mm"] / 2), STUB["palm"])))

    defs = []
    for i, (key, d, p) in enumerate(pads):
        c = COLOR[key]
        defs.append(f'<clipPath id="c{i}"><path d="{path(p["clip"])}"/></clipPath>')
        out.append(f'<g clip-path="url(#c{i})"><path d="{path(p["outline"])}" fill="{c}" fill-opacity="0.13" stroke="{c}" stroke-width="0.35"/></g>')
        out.append(f'<path d="{path(p["field"])}" fill="{c}" fill-opacity="0.30" stroke="{c}" stroke-width="0.2" stroke-dasharray="1 0.6"/>')
        (mx, my), (ex, ey) = page(p["tail_mid"]), page(p["tail_end"])
        out.append(f'<line x1="{mx:.2f}" y1="{my:.2f}" x2="{ex:.2f}" y2="{ey:.2f}" stroke="{c}" stroke-width="0.5" stroke-dasharray="1.2 1" marker-end="url(#arr{key})"/>')
        fx = sum(q[0] for q in p["field"]) / 4
        fy = sum(q[1] for q in p["field"]) / 4
        lx, ly = page((fx, fy))
        turn = {"thumb": ta - 90, "palm": 0}.get(d, -90)
        m = boards[key]["grid_registration"]["active_region"]
        labels.append(f'<text x="{lx:.2f}" y="{ly + 1:.2f}" font-size="2.8" text-anchor="middle" fill="{c}" font-weight="bold" transform="rotate({turn} {lx:.2f} {ly:.2f})">{d}: {key}</text>')
        if d in ("index", "little", "thumb", "palm"):
            ux, uy = ex - mx, ey - my
            n = math.hypot(ux, uy)
            ox, oy, anc = {"index": (2.5, 0.9, "start"), "little": (0, -10.5, "start"), "thumb": (2.5 * ux / n - 1, 2.5 * uy / n + 2.5, "end"), "palm": (0, 4.5, "middle")}[d]
            labels.append(f'<text x="{ex + ox:.2f}" y="{ey + oy:.2f}" font-size="2.3" text-anchor="{anc}" fill="{c}">tail continues, {p["tail_len"]:.0f} mm in all</text>')
    markers = "".join(f'<marker id="arr{k}" markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><path d="M0,0 L5,2.5 L0,5 Z" fill="{c}"/></marker>' for k, c in COLOR.items())

    # ---- dimensions and notes
    def dim(a, e, txt, dx=0, dy=0, anchor="middle"):
        (ax, ay), (ex, ey) = page(a), page(e)
        out.append(f'<path d="M{ax:.2f},{ay:.2f} L{ex:.2f},{ey:.2f}" stroke="#444" stroke-width="0.25" marker-start="url(#tick)" marker-end="url(#tick)"/>')
        tx_, ty_ = (ax + ex) / 2 + dx, (ay + ey) / 2 + dy
        turn = f' transform="rotate(-90 {tx_:.2f} {ty_:.2f})"' if abs(ax - ex) < 1e-6 else ""
        labels.append(f'<text x="{tx_:.2f}" y="{ty_:.2f}" font-size="2.6" fill="#444" text-anchor="middle"{turn}>{txt}</text>')

    tip = HAND["middle"][1] + HAND["middle"][2]
    dim((-30, 0), (-30, tip), f"hand length {tip:.0f} mm (palm + middle finger)", dx=-1.5)
    dim((0, -24), (b, -24), f"hand breadth at the knuckles {b:.1f} mm", dy=4)
    dim((-22, 0), (-22, HAND["middle"][1]), f"palm length {HAND['middle'][1]:.1f} mm", dx=-1.5)
    notes = [
        ("touchy: all six pads on the hand they are sized for", 4.2, "bold"),
        ("Right hand, palm side, 1:1 on A4. Print at 100% and measure the 50 mm bar.", 2.9, "normal"),
        ("Lay your hand on the page, wrist crease on the bottom line, to compare sizes.", 2.9, "normal"),
        ("", 2, "normal"),
        ("Hand outline: schematic, built from the male-mean dimensions", 2.6, "normal"),
        ("the pads were sized to (Greiner 1991). Not a tracing of your hand.", 2.6, "normal"),
        ("Finger spacing, finger-base heights and the thumb angle are estimates.", 2.6, "normal"),
        ("", 2, "normal"),
        ("Solid outline: pad body (drive-side board). Dashed fill: taxel field.", 2.6, "normal"),
        (f"Finger and thumb fields run {CURL:.0f} mm past the tip: that part curls over the fingertip.", 2.6, "normal"),
        ("Tails are cut off close to the pad. On the glove each one folds round to the back", 2.6, "normal"),
        ("of the hand. The middle and ring tails (short arrows) leave through the gaps between", 2.6, "normal"),
        ("fingers. The sense tail lies on the drive tail and is 10 mm longer.", 2.6, "normal"),
    ]
    y = 12
    for txt, size, wt in notes:
        labels.append(f'<text x="10" y="{y:.1f}" font-size="{size}" font-weight="{wt}" fill="#222">{txt}</text>')
        y += size * 1.45
    wx0, wy = page((-30, 0))
    out.append(f'<path d="M{wx0:.2f},{wy:.2f} H{page((b + 40, 0))[0]:.2f}" stroke="#444" stroke-width="0.2" stroke-dasharray="2 1.5"/>')
    labels.append(f'<text x="{page((b + 40, 0))[0]:.2f}" y="{wy - 1.2:.2f}" font-size="2.4" fill="#444" text-anchor="end">wrist crease</text>')
    labels.append(f'<path d="M150,{H - 12} h50 m0,-2 v4 m-50,-4 v4" stroke="black" stroke-width="0.3" fill="none"/><text x="150" y="{H - 16}" font-size="2.8">50 mm</text>')

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}" font-family="sans-serif">'
           f'<defs>{markers}<marker id="tick" markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M2,0 V4" stroke="#444" stroke-width="0.6"/></marker>{"".join(defs)}</defs>'
           f'<rect width="{W}" height="{H}" fill="white"/>' + "".join(out) + "".join(labels) + "</svg>")
    f = BUILD / "overview_hand.svg"
    f.write_text(svg)
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", str(BUILD / "overview_hand.pdf"), str(f)], check=True)
    print("wrote", f)


if __name__ == "__main__":
    main()
