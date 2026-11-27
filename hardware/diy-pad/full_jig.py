#!/usr/bin/env python3
"""Laser-cut jig plates for full-size hand-made pads (Proposed, untested, not sent for cutting).

Same idea as test_jig.py: flat 3 mm acrylic plates with V-notches in two opposite edges; a bare wire wraps over both
edges in matching notches. Line counts and spacings are read from the pad designs in ../fpc/designs/, which remain the
reference for where every sensing point goes. (test_jig.py used 1.875 and 2.453 mm; the designs say 2.0 and 2.5 mm.)

Four plates make every pad of a hand:
  F8   8 long wires for a finger or thumb pad (cut shorter for the little finger)
  F32  32 short wires across a finger or thumb pad (use 28 of the notches for the little finger)
  P25  the palm's 25 lines
  P16  the palm's 16 lines
Each plate also has one score line per wire (layer SCORE, blue): a faint guide to lay the wire along, not a groove.
Writes full-jig.dxf (mm, 1:1, layers CUT and SCORE), full-jig.svg and full-jig-preview.svg.
"""
import json, pathlib
import test_jig as tj

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent / "fpc" / "designs"
WRAP = 6.0          # plate length beyond the wire's working length, so the notches are clear of the pad area
SCORE_INSET = 1.0   # score lines stop this far short of the notch tips, so they do not run into the cut
EDGE = 6.5          # from the outermost notch centre to the plate corner (test_jig.check wants 6.0 to the notch edge)


def m(name): return json.loads((D / f"{name}.json").read_text())["matrix"]


def plate(name, n, pitch, length, min_side=0.0):
    side = max((n - 1) * pitch + 2 * EDGE, min_side)
    return dict(name=name, n=n, pitch=pitch, span=round(length + WRAP, 1), side=round(side + 0.49))


fl, fs, th, pa = m("finger_long"), m("finger_short"), m("thumb"), m("palm")
assert (fl["rows"], fl["pitch_x_mm"], fl["pitch_y_mm"]) == (th["rows"], th["pitch_x_mm"], th["pitch_y_mm"]) == (fs["rows"], fs["pitch_x_mm"], fs["pitch_y_mm"])
assert fl["columns"] == th["columns"] == 32 and fs["columns"] == 28
PLATES = [
    plate("F8", fl["rows"], fl["pitch_y_mm"], fl["columns"] * fl["pitch_x_mm"], min_side=40.0),   # 8 wires, each 80 mm long
    plate("F32", fl["columns"], fl["pitch_x_mm"], fl["rows"] * fl["pitch_y_mm"] + 8.0),            # 32 wires, each 16 mm long; 30 mm plate to hold
    plate("P25", pa["rows"], pa["pitch_y_mm"], pa["columns"] * pa["pitch_x_mm"]),                  # 25 wires, each 72 mm long
    plate("P16", pa["columns"], pa["pitch_x_mm"], pa["rows"] * pa["pitch_y_mm"]),                  # 16 wires, each 100 mm long
]

if __name__ == "__main__":
    xs, x = [], 0.0
    for pl in PLATES:
        c = tj.centres(pl)
        assert c[0] - tj.NOTCH_W / 2 >= 6.0 and c[-1] + tj.NOTCH_W / 2 <= pl["side"] - 6.0, pl["name"]
        land = pl["pitch"] - tj.NOTCH_W - tj.KERF
        assert land >= 0.6, pl["name"]
        print(f"plate {pl['name']}: {pl['span']:.0f} x {pl['side']:.0f} mm, {pl['n']} notches per edge at {pl['pitch']} mm, "
              f"tooth about {land:.2f} mm (kerf {tj.KERF} [est]), bare wire {tj.strip_length(pl):.0f} mm")
        xs.append(x); x += pl["span"] + tj.GAP
    W, H = x - tj.GAP, max(pl["side"] for pl in PLATES)
    cut = [tj.outline(pl, ox, 0) for pl, ox in zip(PLATES, xs)]
    # score lines: one faint guide line under each wire, notch to notch, stopping SCORE_INSET short of each notch tip
    scores = [((ox + tj.NOTCH_D + SCORE_INSET, u), (ox + pl["span"] - tj.NOTCH_D - SCORE_INSET, u)) for pl, ox in zip(PLATES, xs) for u in tj.centres(pl)]
    sl = "\n".join(f'<line x1="{a[0]:.3f}" y1="{a[1]:.3f}" x2="{b[0]:.3f}" y2="{b[1]:.3f}" stroke="#0000ff" stroke-width="0.025"/>' for a, b in scores)
    (HERE / "full-jig.svg").write_text(tj.svg(cut, W, H, "#ff0000", 0.025, sl))
    (HERE / "full-jig.dxf").write_text(tj.dxf(cut, H, scores))
    print(f"{len(scores)} score lines on layer SCORE (blue)")
    M, TOP, F = 10.0, 17.0, 'font-family="sans-serif"'
    ex = ['<rect width="100%" height="100%" fill="white"/>']
    for pl, ox in zip(PLATES, xs):
        for u in tj.centres(pl):
            ex.append(f'<line x1="{M + ox + tj.NOTCH_D:.2f}" y1="{TOP + u:.2f}" x2="{M + ox + pl["span"] - tj.NOTCH_D:.2f}" y2="{TOP + u:.2f}" stroke="#06c" stroke-width="0.12" stroke-dasharray="0.6 0.4"/>')
        ex.append(f'<text x="{M + ox}" y="{TOP - 10}" font-size="3" {F}>{pl["name"]}: {pl["n"]} wires</text>')
        ex.append(f'<text x="{M + ox}" y="{TOP - 6}" font-size="3" {F}>{pl["pitch"]} mm apart</text>')
        ex.append(f'<text x="{M + ox}" y="{TOP - 2}" font-size="3" {F}>{pl["span"]:.0f} x {pl["side"]:.0f} mm</text>')
    (HERE / "full-jig-preview.svg").write_text(tj.svg([tj.outline(pl, M + ox, TOP) for pl, ox in zip(PLATES, xs)], W + 2 * M, H + TOP + M, "#222", 0.2, "\n".join(ex)))
    print(f"sheet area {W:.0f} x {H:.0f} mm; wrote full-jig.dxf, full-jig.svg, full-jig-preview.svg")
