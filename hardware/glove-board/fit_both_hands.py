#!/usr/bin/env python3
"""Does the two-handed socket layout (sym.py) fit the modelled hand, worn on the right hand and on the left?

Usage: python3 fit_both_hands.py            (writes fab/fit-both-hands.txt, exit code 1 if any check fails)

The left hand is the right hand mirrored: there is no photo of the left hand. Everything is [calc] from the glove
model (one photo, [est] parameters). Pass limits are fixed here, before looking at results:
  SIDE   a finger tail may sit this far to the side of its socket's centre line. The user makes the fold that sets the line.  [est]
  ANGLE  and be this far off the socket's direction.                                                                        [est]
  SLACK  spare tail in a full fist, worst case of the model's parameter sweep. The right-hand board's own worst is 5.5.    [calc]
  KNUCKLE every knuckle centre to the nearest board edge. The right-hand board's own smallest (little finger) is 5.3.       [calc]
  OVER   a tail may lie over the end of a neighbouring socket by this much. The right-hand board's own largest is 4.0
         (little tail over the ring socket; index over palm 3.0, ring over middle 2.3).                                    [calc]
"""
import math, sys, pathlib
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "glove-model"))
import glove_model as gm
import sym

SIDE, ANGLE, SLACK, KNUCKLE, OVER = 2.0, 3.0, 5.0, 5.3, 4.0
import parts
SENSE_BACK = {k: -parts.SENSE_AT[k] for k in ("S1", "S2", "S3", "S4")}     # sense socket's tail tip, mm further along the tail than the drive tip
TAIL_W = 16.5
OUT = []; FAIL = []


def say(*a):
    s = " ".join(str(x) for x in a); OUT.append(s); print(s)


def check(ok, what):
    say(("  ok    " if ok else "  FAIL  ") + what)
    if not ok: FAIL.append(what)


def seg_d(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1]); L2 = ab[0] ** 2 + ab[1] ** 2
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / L2))
    return math.hypot(p[0] - a[0] - t * ab[0], p[1] - a[1] - t * ab[1])


def inside(p, poly):
    c = False
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]): c = not c
    return c


def edge_dist(p, poly): return min(seg_d(p, a, b) for a, b in zip(poly, poly[1:] + poly[:1]))


def body(sock, n=32):
    """Socket body corners (THD0515: half width 0.25 n + 2.05, from 0.75 behind the pad row to 4.5 toward the mouth)."""
    u = sock["dir"]; e = (u[1], -u[0]); P = (sock["tip"][0] - 0.4 * u[0], sock["tip"][1] - 0.4 * u[1]); h = 0.25 * n + 2.05
    return [(P[0] + x * e[0] + y * u[0], P[1] + x * e[1] + y * u[1]) for x, y in ((-h, -0.75), (h, -0.75), (h, 4.5), (-h, 4.5))]


def overlap_depth(a, b):
    """0 if two convex quads are apart, else the smallest push that separates them (mm)."""
    best = 1e9
    for poly in (a, b):
        for i in range(4):
            ex, ey = poly[(i + 1) % 4][0] - poly[i][0], poly[(i + 1) % 4][1] - poly[i][1]; n = math.hypot(ex, ey); ax = (-ey / n, ex / n)
            pa = [ax[0] * q[0] + ax[1] * q[1] for q in a]; pb = [ax[0] * q[0] + ax[1] * q[1] for q in b]
            d = min(max(pa), max(pb)) - max(min(pa), min(pb))
            if d <= 0: return 0.0
            best = min(best, d)
    return best


# ---------------------------------------------------------------- the model's sweep: how far behind its knuckle each tail tip can sit
def reaches():
    out = {}
    sets = [dict(gm.P)] + [dict(gm.P, **{k: v}) for k, vals in (("scale", (0.95, 1.05)), ("glove", (0.5, 2.0)), ("depth_ratio", (0.75, 0.95)),
            ("pip_deg", (85, 110)), ("mcp_deg", (70, 95)), ("mcp_radius", (10, 14)), ("fold_extra", (1, 6))) for v in vals]
    for i, q in enumerate(sets):
        _, rows = gm.report(q)
        for f in gm.FINGERS:
            for kind in ("drive", "sense"):
                r = rows[f]["reach_fist"][kind]; flat = rows[f]["reach_flat"][kind]
                o = out.setdefault((f, kind), dict(nom=r, lo=r, hi=r, flat=flat)); o["lo"] = min(o["lo"], r); o["hi"] = max(o["hi"], r)
    return out


REACH = reaches()
say("Two-handed layout against the glove model. Left hand = the right hand mirrored about x =", sym.CX)
say(f"limits: side {SIDE} mm, angle {ANGLE} deg, fist slack {SLACK} mm (worst of the sweep), knuckle to board edge {KNUCKLE} mm\n")
say("sockets (tail tip x, y; direction):")
for n, s in sym.SOCKETS.items(): say(f"  {n}  ({s['tip'][0]:6.2f}, {s['tip'][1]:5.2f})  ({s['dir'][0]:+.3f}, {s['dir'][1]:+.3f})")

worst = {}
for hand, assign in (("right", sym.RIGHT), ("left", sym.LEFT)):
    say(f"\n== {hand} hand ==")
    M = (lambda p: p) if hand == "right" else sym.mx
    V = (lambda v: v) if hand == "right" else sym.mv
    used = dict(assign); thumb, palm, spare_t, spare_p = ("TL", "PL", "TR", "PR") if hand == "right" else ("TR", "PR", "TL", "PL")
    say("finger tails: side offset, angle, tail tip behind the knuckle, spare tail in a fist (nominal; sweep) and hand flat")
    for slot, f in assign.items():
        h = sym.HAND[f]; K = M(tuple(h["head"])); u = V(sym.unit(h["u"])); s = sym.SOCKETS[slot]
        d = (s["tip"][0] - K[0], s["tip"][1] - K[1]); behind = -(d[0] * u[0] + d[1] * u[1]); side = d[0] * u[1] - d[1] * u[0]
        ang = math.degrees(math.atan2(s["dir"][0], s["dir"][1]) - math.atan2(u[0], u[1]))
        r = REACH[(f, "drive")]; rs = REACH[(f, "sense")]; sb = SENSE_BACK[slot]
        lo = min(r["lo"] - behind, rs["lo"] - behind - sb)
        say(f"  {f:7s} in {slot}: side {side:+5.2f}  angle {ang:+5.2f}  behind knuckle {behind:5.1f}  fist {r['nom'] - behind:5.1f} ({r['lo'] - behind:5.1f} .. {r['hi'] - behind:5.1f})"
            f"  sense fist worst {rs['lo'] - behind - sb:5.1f}  flat {r['flat'] - behind:5.1f}")
        check(abs(side) <= SIDE, f"{hand} {f}: side offset {abs(side):.2f} <= {SIDE}")
        check(abs(ang) <= ANGLE, f"{hand} {f}: angle {abs(ang):.2f} <= {ANGLE}")
        check(lo >= SLACK, f"{hand} {f}: worst fist slack {lo:.1f} >= {SLACK}")
        worst[(hand, f)] = lo
    # thumb and palm sit exactly where the model (or its mirror) puts them, apart from the palm's outward shift
    sw = sym.MODEL["sweep_fist_slack"]
    say(f"  thumb in {thumb}: at the model's spot. Fist slack sweep {sw['thumb_drive'][0]:.1f} .. {sw['thumb_drive'][1]:.1f} [model]")
    say(f"  palm in {palm}: {sym.PALM_OUT} mm outboard of the model's spot, so {sym.PALM_OUT} mm more spare tail: {sw['palm_drive'][0] + sym.PALM_OUT:.1f} .. {sw['palm_drive'][1] + sym.PALM_OUT:.1f}")
    check(sym.PALM_DOWN <= SIDE, f"{hand} palm: tail {sym.PALM_DOWN} mm to the side of its socket's centre line <= {SIDE} (the model's tail height is itself [est])")
    check(sw["thumb_drive"][0] >= SLACK and sw["thumb_sense"][0] >= SLACK, f"{hand} thumb: worst fist slack {min(sw['thumb_drive'][0], sw['thumb_sense'][0]):.1f} >= {SLACK}")
    say("knuckles: distance from each knuckle centre to the nearest board edge (the board must not reach a knuckle)")
    for f in gm.FINGERS:
        K = M(tuple(sym.HAND[f]["head"])); d = edge_dist(K, sym.OUTLINE); ins = inside(K, sym.OUTLINE)
        say(f"  {f:7s} knuckle ({K[0]:6.1f}, {K[1]:5.1f}): {d:5.1f} mm" + ("  INSIDE THE BOARD" if ins else ""))
        check(not ins and d >= KNUCKLE, f"{hand} {f} knuckle: {d:.1f} mm from the board >= {KNUCKLE}")
    # tails lying over things on the top face
    say("tails on the top face: what each drive tail lies over on its way to its socket")
    bodies = {n: body(s) for n, s in sym.SOCKETS.items()}
    x0, y0, x1, y1 = sym.MCU_BODY; mcu = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    usb = [(sym.MCU_XC - 6, y0 - 25), (sym.MCU_XC + 6, y0 - 25), (sym.MCU_XC + 6, y0), (sym.MCU_XC - 6, y0)]       # plug and the first of its cable
    for slot in list(assign) + [thumb, palm]:
        s = sym.SOCKETS[slot]; u = s["dir"]; e = (u[1], -u[0]); a = (s["tip"][0] + 4.2 * u[0], s["tip"][1] + 4.2 * u[1])     # from the mouth outward
        tail = [(a[0] + x * e[0] + y * u[0], a[1] + x * e[1] + y * u[1]) for x, y in ((-TAIL_W / 2, 0), (TAIL_W / 2, 0), (TAIL_W / 2, 60), (-TAIL_W / 2, 60))]
        hits = []
        for n, b in bodies.items():
            if n == slot: continue
            d = overlap_depth(tail, b)
            if d > 0: hits.append((n, d, n in used.values() or n in assign or n in (thumb, palm)))
        dm, du = overlap_depth(tail, mcu), overlap_depth(tail, usb)
        who = assign.get(slot, "thumb" if slot == thumb else "palm")
        say(f"  {who:7s} tail to {slot}: " + (", ".join(f"{n} by {d:.1f} mm" + ("" if live else " (unused socket)") for n, d, live in hits) or "nothing"))
        check(dm == 0, f"{hand} {who} tail clear of the STM32 module (overlap {dm:.1f})")
        check(du == 0, f"{hand} {who} tail clear of the USB plug (overlap {du:.1f})")
        for n, d, live in hits:
            check(d <= OVER, f"{hand} {who} tail lies over socket {n} by {d:.1f} mm <= {OVER}")

say("\nsockets against each other and the module (top face): smallest gap, mm")
names = list(sym.SOCKETS); bodies = {n: body(s) for n, s in sym.SOCKETS.items()}
x0, y0, x1, y1 = sym.MCU_BODY; bodies["module"] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
gaps = []
for i, a in enumerate(bodies):
    for b in list(bodies)[i + 1:]:
        if overlap_depth(bodies[a], bodies[b]) > 0: gaps.append((-overlap_depth(bodies[a], bodies[b]), a, b)); continue
        gaps.append((min(min(seg_d(p, q1, q2) for p in bodies[x] for q1, q2 in zip(bodies[y], bodies[y][1:] + bodies[y][:1])) for x, y in ((a, b), (b, a))), a, b))
gaps.sort()
for g, a, b in gaps[:6]: say(f"  {a} - {b}: {g:.2f}")
check(gaps[0][0] >= 0.3, f"no two top-face bodies closer than 0.3 mm (smallest {gaps[0][0]:.2f}, {gaps[0][1]} - {gaps[0][2]})")
for n, b in bodies.items():
    out = [p for p in b if not inside(p, sym.OUTLINE)]
    m = min(edge_dist(p, sym.OUTLINE) for p in b)
    check(not out and m >= 0.3, f"{n} body inside the outline (nearest edge {m:.2f} mm)")

say("\nnot pass/fail, but weaker than the right-hand board:")
pw = max(x for x, y in sym._pr) - min(x for x, y in sym._pr); lw = sym.HAND["little"]["w"]
say(f"  - knuckle pocket: {pw:.1f} mm wide and {sym.Y1 - min(y for x, y in sym._pr):.1f} mm deep, round a little finger the model makes {lw:.1f} mm wide. The board is on three sides")
say(f"    of that knuckle at {sym.POCKET_R} mm; the right-hand board's corner cut passed it on one side at 5.3 mm. Whether that presses in a fist is not modelled.")
say("  - the corner beyond each pocket (with the other hand's palm socket) overhangs the edge of the hand beside the little finger.")
tm = []
for hand, assign in (("right", sym.RIGHT), ("left", sym.LEFT)):
    for slot in assign:
        s_ = sym.SOCKETS[slot]; u = s_["dir"]; e = (u[1], -u[0])
        for L, m in parts.MUX.items():
            if m.get("face") != "F": continue
            d = (m["at"][0] - s_["tip"][0], m["at"][1] - s_["tip"][1])
            if abs(d[0] * e[0] + d[1] * e[1]) < TAIL_W / 2 + 3.7 and d[0] * u[0] + d[1] * u[1] > 4: tm.append(f"{hand} {assign[slot]} tail over mux {L}")
say(f"  - top-face parts under a finger tail (chips 1.2 mm tall, sockets 1.5): {', '.join(tm) or 'none'}; and each palm corner's 16 pulldowns.")
say("  - the left hand is the right hand mirrored. There is no photo or measurement of the left hand.")
say(f"\nboard {sym.X1 - sym.X0:.1f} x {sym.Y1 - sym.Y0:.1f} mm; outline {[(round(x, 1), round(y, 1)) for x, y in sym.OUTLINE]}")
say(f"\n{'ALL CHECKS PASS' if not FAIL else str(len(FAIL)) + ' CHECKS FAIL'}")
(pathlib.Path(__file__).resolve().parent / "fab").mkdir(exist_ok=True)
(pathlib.Path(__file__).resolve().parent / "fab/fit-both-hands.txt").write_text("\n".join(OUT) + "\n")
sys.exit(1 if FAIL else 0)
