#!/usr/bin/env python3
"""Laser-cut test jig for a hand-made wire pad (Proposed, untested).

Two small flat plates from 3 mm acrylic, one per wire direction. Each has V-notches along two opposite OUTER edges.
A bare wire is wrapped over one edge in its notch, pulled across the top face, wrapped over the opposite edge in the
matching notch and taped on the back. The bend round the edge is what holds it in the notch, so the wires lie flat on
the top face at the notch spacing, and sticky film can be pressed straight onto them.
(A first version had closed slots inside a window, with a base plate. A wire cannot both lie on the base and carry on
past a closed slot, so it would have ridden over the top and been held by nothing. Found in review, before any cut.)

Plate A: 8 wires, 1.875 mm apart, 84 mm span = the sense lines along a finger pad (15 mm / 8) [calc: finger_long design].
Plate B: 12 wires, 2.453 mm apart, 30 mm span = a section of the drive lines across it (78.5 mm / 32) [calc].
The two films with Velostat between them make an 8 x 12 test patch.

Writes test-jig.dxf (the file to send: mm, 1:1, layer CUT), test-jig.svg (the same outlines, hairline red) and test-jig-preview.svg next to this file.
The laser's kerf is not compensated: KERF below is an estimate used only for the tooth width check.
"""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
T = 3.0                       # acrylic thickness
WIRE = 0.255                  # 30 AWG solid wire [src: AWG table]
KERF = 0.2                    # [est] width the laser removes; not measured on this machine
NOTCH_W, NOTCH_D = 0.8, 0.8   # V-notch: width at the edge, depth
GAP = 8.0                     # between the two plates on the sheet

# span = plate size along the wires; side = plate size across them
PLATE_A = dict(name="A", span=84.0, side=40.0, n=8, pitch=15.0 / 8)
PLATE_B = dict(name="B", span=30.0, side=60.0, n=12, pitch=78.5 / 32)


def centres(pl):
    w = (pl["n"] - 1) * pl["pitch"]
    return [pl["side"] / 2 - w / 2 + i * pl["pitch"] for i in range(pl["n"])]


def outline(pl, ox, oy):
    """Closed outline, wires along x: notches in the left and right edges. Clockwise in a y-down frame."""
    S, H, c, m, d = pl["span"], pl["side"], centres(pl), NOTCH_W / 2, NOTCH_D
    p = [(0, 0), (S, 0)]
    for u in c: p += [(S, u - m), (S - d, u), (S, u + m)]
    p += [(S, H), (0, H)]
    for u in reversed(c): p += [(0, u + m), (d, u), (0, u - m)]
    return [(ox + x, oy + y) for x, y in p]


def strip_length(pl): return pl["span"] + 2 * T + 8.0      # across the face, down both edges, and some to tape on the back


def check():
    for pl in (PLATE_A, PLATE_B):
        c = centres(pl)
        assert c[0] - NOTCH_W / 2 >= 6.0 and c[-1] + NOTCH_W / 2 <= pl["side"] - 6.0, "notches too near a corner"
        land = pl["pitch"] - NOTCH_W - KERF
        assert land >= 0.6, f"tooth between notches too thin: {land:.2f}"
        assert NOTCH_D >= 2 * WIRE, "notch too shallow to hold the wire"
        assert pl["span"] > 2 * NOTCH_D + 15.0, "no flat span left"
        print(f"plate {pl['name']}: {pl['span']:.0f} x {pl['side']:.0f} mm, {pl['n']} wires at {pl['pitch']:.3f} mm, "
              f"tooth about {land:.2f} mm wide and {NOTCH_D} mm long (kerf {KERF} [est]), strip {strip_length(pl):.0f} mm of each wire")
    print(f"sheet area {PLATE_A['span'] + GAP + PLATE_B['span']:.0f} x {max(PLATE_A['side'], PLATE_B['side']):.0f} mm, {T:.0f} mm acrylic")


def svg(polys, W, H, stroke, width, extra=""):
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">', extra]
    for p in polys:
        out.append('<path d="M' + " L".join(f"{x:.3f},{y:.3f}" for x, y in p) + f' Z" fill="none" stroke="{stroke}" stroke-width="{width}"/>')
    return "\n".join(out) + "\n</svg>\n"


def dxf(polys, H, scores=()):
    """Minimal DXF (R12): one closed polyline per plate on layer CUT, red. Millimetres, 1:1. DXF's y axis points up, so y is flipped.
    scores: optional ((x1, y1), (x2, y2)) lines, written as LINE entities on a second layer SCORE, blue."""
    out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4", "9", "$MEASUREMENT", "70", "1", "0", "ENDSEC",
           "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", "2" if scores else "1",
           "0", "LAYER", "2", "CUT", "70", "0", "62", "1", "6", "CONTINUOUS"]
    if scores: out += ["0", "LAYER", "2", "SCORE", "70", "0", "62", "5", "6", "CONTINUOUS"]
    out += ["0", "ENDTAB", "0", "ENDSEC",
           "0", "SECTION", "2", "ENTITIES"]
    for p in polys:
        out += ["0", "POLYLINE", "8", "CUT", "62", "1", "66", "1", "70", "1", "10", "0.0", "20", "0.0", "30", "0.0"]
        for x, y in p: out += ["0", "VERTEX", "8", "CUT", "10", f"{x:.4f}", "20", f"{H - y:.4f}", "30", "0.0"]
        out += ["0", "SEQEND", "8", "CUT"]
    for (x1, y1), (x2, y2) in scores:
        out += ["0", "LINE", "8", "SCORE", "62", "5", "10", f"{x1:.4f}", "20", f"{H - y1:.4f}", "30", "0.0", "11", f"{x2:.4f}", "21", f"{H - y2:.4f}", "31", "0.0"]
    return "\n".join(out + ["0", "ENDSEC", "0", "EOF"]) + "\n"


if __name__ == "__main__":
    check()
    bx = PLATE_A["span"] + GAP
    cut = [outline(PLATE_A, 0, 0), outline(PLATE_B, bx, 0)]
    (HERE / "test-jig.svg").write_text(svg(cut, bx + PLATE_B["span"], max(PLATE_A["side"], PLATE_B["side"]), "#ff0000", 0.025))
    (HERE / "test-jig.dxf").write_text(dxf(cut, max(PLATE_A["side"], PLATE_B["side"])))      # the centre takes DWG and DXF only [src: its request form, 2026-11-25]

    # preview: top view with the wires drawn in, and a side view showing the wrap over the edges
    M, TOP = 12.0, 16.0
    pv = [outline(PLATE_A, M, TOP), outline(PLATE_B, M + bx, TOP)]
    ex = ['<rect width="100%" height="100%" fill="white"/>']
    F = 'font-family="sans-serif"'
    for pl, ox, col in ((PLATE_A, M, "#c60"), (PLATE_B, M + bx, "#06c")):
        for u in centres(pl):
            ex.append(f'<line x1="{ox + NOTCH_D:.2f}" y1="{TOP + u:.2f}" x2="{ox + pl["span"] - NOTCH_D:.2f}" y2="{TOP + u:.2f}" stroke="{col}" stroke-width="0.26"/>')
        ex.append(f'<text x="{ox}" y="{TOP - 7}" font-size="3" {F}>Plate {pl["name"]}: {pl["n"]} wires,</text>')
        ex.append(f'<text x="{ox}" y="{TOP - 3}" font-size="3" {F}>{pl["pitch"]:.3f} mm apart</text>')
    ex.append(f'<text x="{M}" y="{TOP + 46}" font-size="3" {F}>top view: wires held by notches in two edges</text>')
    # side view of plate A
    sy = TOP + 68.0; sx = M; S = PLATE_A["span"]
    ex.append(f'<rect x="{sx}" y="{sy}" width="{S}" height="{T}" fill="#ddd" stroke="#222" stroke-width="0.2"/>')
    ex.append(f'<path d="M{sx + 26},{sy + T + 0.4} L{sx - 0.4},{sy + T + 0.4} L{sx - 0.4},{sy - 0.4} L{sx + S + 0.4},{sy - 0.4} L{sx + S + 0.4},{sy + T + 0.4} L{sx + S - 10},{sy + T + 0.4}" fill="none" stroke="#c60" stroke-width="0.35"/>')
    ex.append(f'<rect x="{sx + 8}" y="{sy + T + 0.9}" width="14" height="1" fill="#fc6"/><rect x="{sx + S - 16}" y="{sy + T + 0.9}" width="12" height="1" fill="#fc6"/>')
    ex.append(f'<path d="M{sx + 26},{sy + T + 0.4} C{sx + 40},{sy + T + 0.4} {sx + 44},{sy + 14} {sx + 60},{sy + 14}" fill="none" stroke="#333" stroke-width="0.9"/>')
    ex.append(f'<text x="{sx + 62}" y="{sy + 15}" font-size="3" {F}>insulated lead, on to the board</text>')
    ex.append(f'<text x="{sx}" y="{sy - 4}" font-size="3" {F}>side view: the bare wire wraps over both edges and is taped (yellow) on the back</text>')
    (HERE / "test-jig-preview.svg").write_text(svg(pv, 2 * M + bx + PLATE_B["span"], sy + 24, "#222", 0.2, "\n".join(ex)))
    print("wrote test-jig.svg, test-jig.dxf, test-jig-preview.svg")
