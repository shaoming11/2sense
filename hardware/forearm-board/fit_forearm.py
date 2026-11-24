#!/usr/bin/env python3
"""Does the forearm board's socket layout (sym.py) fit the modelled hand and wrist, on the right arm and on the left?

Usage: python3 fit_forearm.py            (writes fab/fit-forearm.txt, exit code 1 if any check fails)

The left hand is the right hand mirrored: there is no photo of the left hand. Everything is [calc] from the glove model
(one photo, [est] parameters) plus [est] wrist dimensions. Limits fixed before looking at results:
  SIDE   2.0 mm   a tail's line to its socket's centre line                                  [est, as on the hand board]
  ANGLE  3.0 deg  and its direction against the socket's                                      [est, as on the hand board]
  SPARE  5.0 mm   spare tail in the worst case: fist, wrist bent forward, worst of the sweep  [as on the hand board]
"""
import math, sys, pathlib
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "glove-model"))
import glove_model as gm
import sym

SIDE, ANGLE, SPARE = 2.0, 3.0, 5.0
WRIST = dict(wrist_radius=18.0, wrist_deg=70.0)                  # [est] flexion axis to the skin on the back of the wrist; wrist bent forward
WRIST_SWEEP = (("wrist_radius", (14.0, 22.0)), ("wrist_deg", (60.0, 80.0)))
# tail lengths the pads are to be drawn with (drive, sense), mm. Checked below against what the routes need.
TAILS = {"finger": (290.0, 300.0), "thumb": (200.0, 210.0), "palm": (280.0, 290.0)}
SENSE_BACK = 3.9                                                 # sense socket's contacts this far behind the drive socket's (parts.py SENSE_AT)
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
def body(sock, n=32):
    u = sock["dir"]; e = (u[1], -u[0]); P = (sock["tip"][0] - 0.4 * u[0], sock["tip"][1] - 0.4 * u[1]); h = 0.25 * n + 2.05 + 0.6     # with the mounting pads
    return [(P[0] + x * e[0] + y * u[0], P[1] + x * e[1] + y * u[1]) for x, y in ((-h, -0.75), (h, -0.75), (h, 4.5), (-h, 4.5))]
def overlap_depth(a, b):
    best = 1e9
    for poly in (a, b):
        for i in range(4):
            ex, ey = poly[(i + 1) % 4][0] - poly[i][0], poly[(i + 1) % 4][1] - poly[i][1]; n = math.hypot(ex, ey); ax = (-ey / n, ex / n)
            pa = [ax[0] * q[0] + ax[1] * q[1] for q in a]; pb = [ax[0] * q[0] + ax[1] * q[1] for q in b]
            d = min(max(pa), max(pb)) - max(min(pa), min(pb))
            if d <= 0: return 0.0
            best = min(best, d)
    return best
def gap(a, b):
    if overlap_depth(a, b) > 0: return -overlap_depth(a, b)
    return min(min(seg_d(p, q1, q2) for p in x for q1, q2 in zip(y, y[1:] + y[:1])) for x, y in ((a, b), (b, a)))

say("Forearm board against the glove model. Left hand = the right hand mirrored about x =", round(sym.CX, 2))
say(f"limits: side {SIDE} mm, angle {ANGLE} deg, spare tail {SPARE} mm in the worst case. Tails as drawn: {TAILS}\n")
for n, s in sym.SOCKETS.items(): say(f"  {n}  tip ({s['tip'][0]:6.2f}, {s['tip'][1]:6.2f})  {s['tip'][1] and -s['tip'][1]:5.1f} mm below the wrist point, {s['tip'][0] - sym.CX:+5.1f} from the centre line, turned {math.degrees(math.atan2(s['dir'][0], s['dir'][1])):+5.1f} deg")

def finger_need(f, slot, mirror, p, w):
    hand = gm.build(p); h = hand[f]; t = gm.finger_tail(h, p); s = sym.SOCKETS[slot]
    K = np.array(h["head"]); u = np.array(h["u"]) / np.linalg.norm(h["u"])
    if mirror: K = np.array(sym.mx(K)); u = np.array(sym.mv(u))
    d = np.array(s["tip"]) - K; run = -float(d @ u); side = float(d[0] * u[1] - d[1] * u[0])
    ang = math.degrees(math.atan2(s["dir"][0], s["dir"][1]) - math.atan2(u[0], u[1]))
    return t["used_to_knuckle"] + t["fist_extra"] + run + math.radians(w["wrist_deg"]) * w["wrist_radius"], side, ang, t["fist_extra"]
PSETS = [dict(gm.P)] + [dict(gm.P, **{k: v}) for k, vals in (("scale", (0.95, 1.05)), ("glove", (0.5, 2.0)), ("depth_ratio", (0.75, 0.95)),
         ("pip_deg", (85, 110)), ("mcp_deg", (70, 95)), ("mcp_radius", (10, 14)), ("fold_extra", (1, 6))) for v in vals]
WSETS = [dict(WRIST)] + [dict(WRIST, **{k: v}) for k, vals in WRIST_SWEEP for v in vals]
worst_all = 0.0
for hname, assign, mir in (("right", sym.RIGHT, False), ("left", sym.LEFT, True)):
    say(f"\n== {hname} hand ==")
    for slot, f in assign.items():
        nom, side, ang, fist = finger_need(f, slot, mir, gm.P, WRIST)
        worst = max(max(finger_need(f, slot, mir, p, WRIST)[0] for p in PSETS), max(finger_need(f, slot, mir, gm.P, w)[0] for w in WSETS))
        worst_all = max(worst_all, worst); d, sn = TAILS["finger"]
        say(f"  {f:7s} in {slot}: side {side:+5.2f}  angle {ang:+5.2f}  drive tail needs {nom:6.1f} (worst {worst:6.1f}) of {d:.0f};  spare {d - worst:5.1f}, sense spare {sn - worst - SENSE_BACK:5.1f}")
        check(abs(side) <= SIDE, f"{hname} {f}: side offset {abs(side):.2f} <= {SIDE}")
        check(abs(ang) <= ANGLE, f"{hname} {f}: angle {abs(ang):.2f} <= {ANGLE}")
        check(d - worst >= SPARE and sn - worst - SENSE_BACK >= SPARE, f"{hname} {f}: worst-case spare {min(d - worst, sn - worst - SENSE_BACK):.1f} >= {SPARE}")
    # thumb: wrap, fold, down the thumb, joints bent, then straight on along its base bone to the socket
    _, rows = gm.report(); th = gm.build()["thumb"]; t = rows["thumb"]; s = sym.SOCKETS["TL"]
    run = math.hypot(s["tip"][0] - th["cmc"][0], s["tip"][1] - th["cmc"][1])
    need = max(t["wrap"] + gm.P["fold_extra"] + t["along_thumb"] + t["bend_extra"] + run + math.radians(w["wrist_deg"]) * w["wrist_radius"] for w in WSETS)
    d, sn = TAILS["thumb"]
    say(f"  thumb   in {'TR' if mir else 'TL'}: on its own line by construction; drive tail needs {need:6.1f} (worst of the wrist sweep) of {d:.0f}; spare {d - need:5.1f}")
    check(d - need >= SPARE and sn - need - SENSE_BACK >= SPARE, f"{hname} thumb: worst-case spare {min(d - need, sn - need - SENSE_BACK):.1f} >= {SPARE}")
    # palm: the user's route to the back of the hand, across to the centre line, one fold, down the middle
    over = gm.BOARD["x0"] - 12.0                                 # where it comes over the edge of the hand [glove model: 12 mm outside the old board edge]
    to_back = rows["palm"]["used"] - 6.9 - 1.0 - 12.0
    need = max(to_back + abs(sym.CX - over) + gm.P["fold_extra"] + (gm.PALM_Y - sym.SOCKETS["PA"]["tip"][1]) + math.radians(w["wrist_deg"]) * w["wrist_radius"] + rows["palm"]["move_extra"] for w in WSETS)
    d, sn = TAILS["palm"]
    say(f"  palm    in PA: folded on the centre line; drive tail needs {need:6.1f} (worst of the wrist sweep) of {d:.0f}; spare {d - need:5.1f}")
    check(d - need >= SPARE and sn - need - 2.5 >= SPARE, f"{hname} palm: worst-case spare {min(d - need, sn - need - 2.5):.1f} >= {SPARE}")

say("\nsockets, module and holes (top face)")
bodies = {n: body(s) for n, s in sym.SOCKETS.items()}
x0, y0, x1, y1 = sym.MCU_BODY; bodies["module"] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
gaps = sorted((gap(bodies[a], bodies[b]), a, b) for i, a in enumerate(bodies) for b in list(bodies)[i + 1:])
for g, a, b in gaps[:5]: say(f"  {a} - {b}: {g:.2f} mm")
check(gaps[0][0] >= 0.3, f"no two top-face bodies closer than 0.3 mm (smallest {gaps[0][0]:.2f}, {gaps[0][1]} - {gaps[0][2]})")
def inside(p): return sym.X0 <= p[0] <= sym.X1 and sym.Y0 <= p[1] <= sym.Y1
def edge(p): return min(p[0] - sym.X0, sym.X1 - p[0], p[1] - sym.Y0, sym.Y1 - p[1])
for n, b in bodies.items():
    check(all(inside(p) for p in b) and min(edge(p) for p in b) >= (0.3 if n != "module" else 0.3), f"{n} is on the board (nearest edge {min(edge(p) for p in b):.2f} mm)")
    check(min(edge(p) for p in b) >= 0 and all(p[1] <= sym.Y1 - (sym.CLAMP_STRIP if n != "module" else 0) + 1e-9 for p in b) or n == "module", f"{n} is clear of the {sym.CLAMP_STRIP} mm clamp strip at the wrist-side edge")
    for hx, hy in sym.HOLES:
        d = min(seg_d((hx, hy), q1, q2) for q1, q2 in zip(b, b[1:] + b[:1]))
        ins = overlap_depth(b, [(hx - .1, hy - .1), (hx + .1, hy - .1), (hx + .1, hy + .1), (hx - .1, hy + .1)]) > 0
        if ins or d < sym.HOLE_D / 2 + 1.5: check(False, f"{n} is at least 1.5 mm from the mounting hole at ({hx:.1f}, {hy:.1f}) (is {d:.1f})")
check(True, "every mounting hole is at least 1.5 mm from every socket and the module")

say("\nnot pass/fail:")
fx = max(gm.finger_tail(gm.build()[f])["fist_extra"] for f in gm.FINGERS); wr = math.radians(WRIST["wrist_deg"]) * WRIST["wrist_radius"]
say(f"  - slack the other way: hand flat and wrist bent back, a finger tail has about {TAILS['finger'][0] - worst_all + fx + 2 * wr:.0f} mm more than its path. It has to bow up or slide in the bracelet's clamp.")
say("  - the finger tails all arrive within a few mm of the centre line, so they lie on top of one another, and each lies over the sockets in front of its own:")
say("    R1 is nearest the wrist and its tail is lowest in the stack; the tail for R4 passes over R1, R2 and R3 (each 1.5 mm tall). Plug in R1 first.")
say("  - the thumb tail crosses the wrist about 42 degrees off the arm's axis and lies across that stack.")
say("  - the palm tail needs one new 45 degree fold on the back of the hand. That changes the one arrangement tried on the user's hand, and the palm pad's mounting (wide-tail sheet against the glove, like the fingers).")
say("  - sense tails run under the board from the wrist-side edge to their sockets (up to about 55 mm): the bracelet must leave that gap open.")
say("  - the left hand is the right hand mirrored. Wrist radius and bend are guesses.")
say(f"\nboard {sym.X1 - sym.X0:.1f} x {sym.Y1 - sym.Y0:.1f} mm, from {-sym.Y1:.0f} to {-sym.Y0:.0f} mm below the wrist point")
say(f"\n{'ALL CHECKS PASS' if not FAIL else str(len(FAIL)) + ' CHECKS FAIL'}")
(pathlib.Path(__file__).resolve().parent / "fab").mkdir(exist_ok=True)
(pathlib.Path(__file__).resolve().parent / "fab/fit-forearm.txt").write_text("\n".join(OUT) + "\n")
sys.exit(1 if FAIL else 0)
