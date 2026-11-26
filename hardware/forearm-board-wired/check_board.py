#!/usr/bin/env python3
"""Checks on the hand-wired forearm board that KiCad's rule check does not make. Usage: python3 check_board.py

A. The six pads against the headers: every sensing point gets its own (driver output, mux, channel). Writes taxel_map.json.
B. Bodies and soldering room: header and module bodies, screw heads, and how close the underside parts are to the holes a
   person will solder by hand. (Courtyard checks are off in the rule check, so this is the only body check.)
It works on design files. Nothing is measured, and no board, header or pad exists yet.
"""
import csv, io, json, math, pathlib, sys, zipfile
import sym
from geom import Frame, sub, norm, shape_dist

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]; BUILD = ROOT / "hardware/fpc/build"
pm = json.loads((HERE / "pinmap.json").read_text()); plan = json.loads((HERE / "plan.json").read_text())
fails = []; open_items = []
def check(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok: fails.append(msg)
def note(msg): print("  --   " + msg); open_items.append(msg)

DESIGN = {"palm": "palm", "thumb": "thumb", "index": "finger_long", "middle": "finger_long", "ring": "finger_long", "little": "finger_short"}
def lines(design):
    """(drive lines, sense lines) of a pad design [src: pinout.csv in its review bundle]. The drive side is the one with 32 tail pins."""
    z = zipfile.ZipFile(BUILD / f"{design}__project_review_bundle.zip"); by = {}
    for r in csv.DictReader(io.StringIO(z.read("pinout.csv").decode())): by.setdefault(r["role"], []).append(r)
    used = lambda rs: sum(1 for r in rs if r["logical_index"] and not r["net"].startswith("NC"))
    drole = next(k for k, v in by.items() if len(v) == 32); srole = next(k for k in by if k != drole)
    return used(by[drole]), used(by[srole])

print("A. THE PADS AGAINST THE HEADERS (line n of a pad soldered to D n / S n of its header)")
taxels = {}; wires = 0
for hand, socks in pm["hands"].items():
    seen_all = {}; total = 0; taxels[hand] = []
    for pad, d in DESIGN.items():
        sk = socks[pad]; nd, ns = lines(d)
        check(nd <= 32 and ns == len(pm["sense"][sk]), f"{hand} {pad} ({d}): {nd} drive and {ns} sense lines; {sk} offers 32 and {len(pm['sense'][sk])}")
        ok = True
        for drev in (False, True):
            for srev in (False, True):
                seen = set()
                for dl in range(1, nd + 1):
                    bit = pm["drive"][sk][str(33 - dl if drev else dl)]["shift_bit"]
                    for sl in range(1, ns + 1):
                        s = pm["sense"][sk][str(ns + 1 - sl if srev else sl)]; seen.add((bit, s["mux"], s["channel"]))
                        if not drev and not srev:
                            taxels[hand].append(dict(pad=pad, socket=sk, drive_line_on_pad=dl, sense_line_on_pad=sl, shift_bit=bit, mux=s["mux"], adc_pin=s["adc_pin"], channel=s["channel"]))
                ok = ok and len(seen) == nd * ns and all(b is not None and m for b, m, c in seen)
        check(ok, f"{hand} {pad} on {pm['sense_socket'][sk]}: {nd} x {ns} = {nd * ns} sensing points, each with its own (driver output, mux, channel), wired straight or mirrored across the whole header")
        total += nd * ns
        if hand == "right": wires += nd + ns
        for v in pm["sense"][sk].values(): seen_all.setdefault((v["mux"], v["channel"]), []).append(pad)
    check(all(len(v) == 1 for v in seen_all.values()) and len(seen_all) == 56, f"{hand} hand: no mux input is shared between two pads (56 used, 8 spare)")
    check(total == 1648, f"{hand} hand: {total} sensing points")
print(f"       wires to solder for one hand: {wires} [calc]")
note("both hands use the same headers: a wire goes wherever it is soldered, so there is no left or right version of the board")
note("which way round a pad's lines run on the hand is set when the pad is made; the firmware has a 'reversed' flag per pad and per side")

print("B. BODIES AND SOLDERING ROOM")
by_ref = {}
for q in plan["pads"]: by_ref.setdefault(q["ref"], []).append(q)
th = [q for q in plan["pads"] if q["face"] == "TH"]; smd = [q for q in plan["pads"] if q["face"] != "TH"]
check(all(q["face"] == "B" for q in smd), f"every surface-mount pad is on the underside ({len(smd)} pads); the top face carries only the headers and the module")
def pad_shape(q): return ("disc", q["at"], q["size"][0] / 2) if q["face"] == "TH" else ("box", Frame(q["at"], q["u"]), q["size"][0] / 2, q["size"][1] / 2)
def gap(q, t):
    """Edge to edge, surface-mount pad q to round through-hole pad t."""
    return shape_dist(pad_shape(q), t["at"]) - t["size"][0] / 2
worst = min(((gap(q, t), q["ref"], t["ref"] + "." + t["num"]) for q in smd for t in th if abs(q["at"][0] - t["at"][0]) < 4 and abs(q["at"][1] - t["at"][1]) < 4 and q["net"] != t["net"]), default=(9, "", ""))
check(worst[0] >= 0.9, f"underside parts keep at least 0.9 mm from the hand-soldered holes of another net (closest: {worst[1]} to {worst[2]}, {worst[0]:.2f} mm)")
own = min((gap(q, t), q["ref"], t["ref"] + "." + t["num"]) for q in smd for t in th if abs(q["at"][0] - t["at"][0]) < 4 and abs(q["at"][1] - t["at"][1]) < 4 and q["net"] == t["net"])
print(f"       closest part to a hole of its own net: {own[1]} to {own[2]}, {own[0]:.2f} mm (the pulldowns sit this far from their pins)")
# header bodies: a shrouded (box) header for a ribbon cable is the largest thing that might be fitted
BOX_L, BOX_W = 58.3, 8.9          # [est: typical 2 x 20 box header, 2.54 n/2 + 7.5 long; no part chosen]
def hdr_box(k): yc = (sym.row_y(k, 0) + sym.row_y(k, 1)) / 2; return (-BOX_L / 2, yc - BOX_W / 2, BOX_L / 2, yc + BOX_W / 2)
boxes = [hdr_box(k) for k in range(sym.NHDR)]
check(all(b[0] >= sym.X0 and b[2] <= sym.X1 and b[3] <= sym.Y1 for b in boxes), f"a box header ({BOX_L} x {BOX_W} mm [est]) on every row stays on the board ({sym.X1 - BOX_L / 2:.2f} mm from each side edge)")
g = min(boxes[k][1] - boxes[k + 1][3] for k in range(sym.NHDR - 1))
check(g >= 1.0, f"box headers on neighbouring rows are {g:.2f} mm apart")
def rect_disc(b, c): return math.hypot(max(b[0] - c[0], 0, c[0] - b[2]), max(b[1] - c[1], 0, c[1] - b[3]))
WASHER_R = 3.5                    # [est: M3 washer 7 mm across]
d = min(rect_disc(b, h) for b in boxes for h in sym.HOLES) - WASHER_R
check(d >= 0.2, f"a washer on each mounting screw clears the nearest box header by {d:.2f} mm")
mb = sym.MCU_BODY
check(boxes[-1][1] - mb[3] >= 2.0, f"the module body starts {boxes[-1][1] - mb[3]:.1f} mm behind the last header")
d = min(rect_disc(mb, h) for h in sym.HOLES) - WASHER_R
check(d >= 0.5, f"the washers clear the module body by {d:.1f} mm")
check(mb[0] >= sym.X0 and mb[2] <= sym.X1 and mb[1] >= sym.Y0, f"the module body is on the board ({mb[1] - sym.Y0:.1f} mm from the elbow edge; the USB plug overhangs it)")
# underside parts against the posts the board will stand on
POST_R = 3.6                      # [est: a printed post round an M3 screw; the bracelet for this board is not drawn]
d = min((norm(sub(q["at"], h)) - max(q["size"]) / 2, q["ref"]) for q in smd for h in sym.HOLES)
check(d[0] >= POST_R, f"no underside part within {POST_R} mm of a mounting hole centre (closest: {d[1]}, {d[0]:.1f} mm)")
vd = min(norm(sub(p, h)) for _, p in plan["vias"] for h in sym.HOLES)
print(f"       closest via to a mounting hole centre: {vd:.1f} mm")
# chip bodies against other parts' pads on the same face
body = {}
for q in plan["parts"]:
    if q["lib"] == "Package_SO":
        ps = q["pads"]; nn = len(ps); a = ps["1"]; bb = ps[str(nn // 2)]
        fr = Frame(q["at"], sub(a, bb)); body[q["ref"]] = (fr, 2.2, nn / 4 * 0.65 + 0.2)
clash = sorted({(ref, q["ref"]) for ref, (fr, hx, hy) in body.items() for q in plan["pads"] if q["ref"] != ref and q["face"] in ("B", "TH")
                and abs(fr.l(q["at"])[0]) <= hx + 0.1 and abs(fr.l(q["at"])[1]) <= hy + 0.1})
check(not clash, f"no other part's pad lies inside a chip body {clash[:6] if clash else ''}")
check(sym.HDR_DRILL >= 0.51 + 0.3, f"header holes are {sym.HDR_DRILL} mm: a 0.64 mm square pin (0.91 mm across corners) or a 24 AWG wire (0.51 mm) goes in [calc]")
print("       heights on the underside: TSSOP chips 1.2 mm max, 0402 parts about 0.35 mm [est]; header pins or wire ends stand proud of the underside too")
note(f"board {sym.X1 - sym.X0:.0f} x {sym.Y1 - sym.Y0:.1f} mm. Whether a rigid board this size is comfortable on a forearm is not modelled")
note("with ribbon cables, seven plugs stand side by side and each cable lies over the plugs in front of it: the stack height is not modelled")
note("the bracelet in hardware/bracelet/ was drawn for the flat-cable board (58 x 112.5 mm, other hole positions): it does not fit this board")
note("no header, plug or wire has been chosen, priced or tried")

(HERE / "taxel_map.json").write_text(json.dumps(dict(note="Hand-wired pads on the forearm board, line n of each pad on D n / S n of its header (the palm's sense 9-16 on J7). "
     "A pad wired the other way round reverses its lines; see pinmap.json.", taxels=taxels)))
print("\nopen items (not failures):"); [print("  -", x) for x in open_items]
print("\nFAILED:" if fails else "\nall checks passed", *fails, sep="\n  ")
sys.exit(1 if fails else 0)
