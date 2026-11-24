#!/usr/bin/env python3
"""Do the sensor pads fit the forearm board, with the right hand and with the left? Checks the generated glove pads and the stock FlexiTac pad against pinmap.json
(read back from the board by verify.py) and the board plan. Usage: python3 check_pads.py

What this can and cannot show: it works on design files. Nothing is measured, and no pad or board exists yet.
"""
import csv, io, json, pathlib, sys, zipfile
from parts import *

ROOT = HERE.parents[1]; BUILD = ROOT / "hardware/fpc/build"
pm = json.loads((HERE / "pinmap.json").read_text()); plan = json.loads((HERE / "plan.json").read_text())
fails = []; open_items = []
def check(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok: fails.append(msg)
def note(msg): print("  --   " + msg); open_items.append(msg)

HAND = {"palm": "palm", "thumb": "thumb", "index": "finger_long", "middle": "finger_long", "ring": "finger_long", "little": "finger_short"}
HANDS = pm["hands"]          # hand -> pad -> socket name (PA, R1, ...)
# THD0515-nnCL-SN, bottom contact [src: THD drawing "THD0515-xxCL-xx" rev X2, read 2026-11-24]
THD = dict(width=lambda n: 0.5 * (n + 1), width_tol=0.07, contact_len=4.0, thick=0.3, height=1.5)

def load(design):
    z = zipfile.ZipFile(BUILD / f"{design}__project_review_bundle.zip")
    pins = list(csv.DictReader(io.StringIO(z.read("pinout.csv").decode()))); lay = json.loads(z.read("derived-layout.json"))
    return pins, list(lay["boards"].values())
designs = {d: load(d) for d in set(HAND.values())}

print("A. GLOVE PADS AGAINST THE FOREARM BOARD")
print("A1. Each tail against its socket (THD0515 series, 32 / 16 / 8 pin)")
tail = {}
for d, (pins, boards) in sorted(designs.items()):
    for bd in boards:
        t = bd["tail"]; n = t["connector_pins"]; role = "drive" if n == 32 else "sense"; tail[(d, role)] = t
        check(abs(t["width_mm"] - THD["width"](n)) < 1e-6, f"{d} {role}: {n} pin tail {t['width_mm']} mm wide, socket takes {THD['width'](n)} +/-{THD['width_tol']}")
        check(abs(t["connector_pitch_mm"] - 0.5) < 1e-9 and abs(t["contact_width_mm"] - 0.3) < 1e-9, f"{d} {role}: 0.5 mm pitch, 0.3 mm contacts")
        check(t["contact_length_mm"] >= THD["contact_len"] - 1e-9, f"{d} {role}: contacts {t['contact_length_mm']} mm long, socket drawing shows {THD['contact_len']} (no margin)")
for d, (pins, boards) in sorted(designs.items()):
    off = [bd["tail"]["bounds"]["x"] + bd["tail"]["bounds"]["width"] / 2 - (bd["grid_registration"]["active_region"]["x"] + bd["grid_registration"]["active_region"]["width"] / 2) for bd in boards]
    check(max(off) - min(off) < 0.3, f"{d}: the sense tail lies on the centre line of the drive tail (offsets from the pad centre {[round(o, 2) for o in off]} mm), as the sockets assume")
for d, (pins, boards) in sorted(designs.items()):
    off = [bd["tail"]["bounds"]["x"] + bd["tail"]["bounds"]["width"] / 2 - (bd["grid_registration"]["active_region"]["x"] + bd["grid_registration"]["active_region"]["width"] / 2) for bd in boards]
    check(max(abs(o) for o in off) < 0.05, f"{d}: both tails leave the middle of the pad (off centre by {max(abs(o) for o in off):.3f} mm), so the same pad turned half a turn is the left-hand pad, same faces")
note("fab tolerance: the tail outline has to be ordered at +/-0.05 mm to stay inside the socket's +/-0.07 mm; contact zone 0.3 mm thick with the stiffener")
note("the 16 pin and 8 pin sockets are now THD0515-16CL-SN and THD0515-08CL-SN (same series as the 32 pin); only the 8 pin has an LCSC number on record (C283141), stock and price unchecked")

print("A2. Every pad contact reaches the circuit, whichever way round its tail is seated, on either hand")
default_map = {}
for hand, socks in HANDS.items():
    taxels_total = 0; sense_used = {}; default_map[hand] = []
    for pad, d in HAND.items():
        sk = socks[pad]; pins, _ = designs[d]
        nd = {r: sum(1 for p in pins if p["role"] == r) for r in {p["role"] for p in pins}}
        drole = next(r for r, c in nd.items() if c == 32); srole = next(r for r in nd if r != drole)
        dr = [(int(p["pin"]), int(p["logical_index"])) for p in pins if p["role"] == drole and p["logical_index"] and not p["net"].startswith("NC")]
        se = [(int(p["pin"]), int(p["logical_index"])) for p in pins if p["role"] == srole and p["logical_index"] and not p["net"].startswith("NC")]
        ns = nd[srole]
        check(ns == len(pm["sense"][sk]), f"{hand} {pad}: {ns} pin sense tail, {len(pm['sense'][sk])} pin socket {pm['sense_socket'][sk]} ({sk})")
        worst = True
        for drev in (False, True):
            for srev in (False, True):
                seen = set()
                for dpin, dline in dr:
                    bit = pm["drive"][sk][str(33 - dpin if drev else dpin)]["shift_bit"]
                    for spin, sline in se:
                        s = pm["sense"][sk][str(ns + 1 - spin if srev else spin)]
                        seen.add((bit, s["mux"], s["channel"]))
                        if not drev and not srev: default_map[hand].append(dict(pad=pad, socket=sk, drive_line_on_pad=dline, sense_line_on_pad=sline, shift_bit=bit, mux=s["mux"], adc_pin=s["adc_pin"], channel=s["channel"]))
                worst = worst and len(seen) == len(dr) * len(se) and all(b is not None and m for b, m, c in seen)
        check(worst, f"{hand} {pad} ({d}) in {sk}: {len(dr)} drive x {len(se)} sense = {len(dr) * len(se)} taxels, each with its own (driver output, mux, channel) in all four seatings")
        taxels_total += len(dr) * len(se)
        for v in pm["sense"][sk].values(): sense_used.setdefault((v["mux"], v["channel"]), []).append(pad)
    check(all(len(v) == 1 for v in sense_used.values()) and len(sense_used) == 56, f"{hand} hand: no mux input is shared between two pads (56 inputs used; the other 8 belong to the other hand's thumb socket)")
    check(taxels_total == 1648, f"{hand} hand: {taxels_total} taxels")
note("which end of each socket a tail's pin 1 lands on is not known until a pad is mounted: firmware needs one 'reversed' flag per tail and one table per hand")
note("the other hand's thumb socket still has its pulldowns, so its mux inputs read zero, not noise")

print("A3. Faces, sockets and tails")
by_ref = {}
for q in plan["pads"]: by_ref.setdefault(q["ref"], []).append(q)
for sk in PADS:
    check(all(q["face"] == "F" for q in by_ref[pm["drive_socket"][sk]]) and all(q["face"] == "B" for q in by_ref[pm["sense_socket"][sk]]), f"{sk}: drive socket on the top face, sense socket on the underside")
note("faces rest on the mounting rule in HANDOFF.md (drive tails arrive contacts-down, sense tails contacts-up): worked out, never tried on a hand")
fit = (HERE / "fab/fit-forearm.txt").read_text() if (HERE / "fab/fit-forearm.txt").exists() else ""
check("ALL CHECKS PASS" in fit, "fit_forearm.py (tail side offset, angle, spare tail with fist and bent wrist, both hands) passes; see fab/fit-forearm.txt")
for sk in PADS:
    extra = 10.0 + SENSE_AT[sk]          # the sense tail is 10 mm longer than the drive tail; its socket sits SENSE_AT further toward the tail
    check(0 <= extra <= 14, f"{sk}: sense tail has {extra:.1f} mm more slack than the drive tail")
# every part of a sense socket and of a drive socket is on the board
for sk in PADS:
    for fr, n, nm in ((DRV[sk], 32, "drive"), (SNS[sk], SENSE_PINS[sk], "sense")):
        hw, y0, y1 = ffc_body(n); cs = [fr.g(x, y) for x in (-hw, hw) for y in (y0, y1)]
        check(all(inside(c, OUTLINE) and edge_dist(c) >= 0.25 for c in cs), f"{sk} {nm} socket body is on the board (nearest edge {min(edge_dist(c) for c in cs):.2f} mm)")
# nothing but tracks under a sense tail: the tail runs under the board from the edge to its socket
bad = []; stacked = []
for sk in PADS:
    sf = SNS[sk]; n = SENSE_PINS[sk]; hw = tail_half(n) + 0.2
    for q in plan["pads"]:
        if q["face"] != "B" or q["ref"] == pm["sense_socket"][sk]: continue
        x, y = sf.l(q["at"])
        if abs(x) <= hw and y >= 4.5 and inside(q["at"], OUTLINE): (stacked if q["ref"] in pm["sense_socket"].values() else bad).append((sk, q["ref"]))
check(not bad, f"nothing but other sense sockets sits under a sense tail on its way to its socket {sorted(set(bad))[:6] if bad else ''}")
note(f"sense tails run under the board past the sense sockets in front of their own (by design: the sockets stand in rows): {sorted(set(stacked))}. "
     "The bracelet has to leave room under the board for a socket (1.5 mm) plus the tails lying on it")
over = set()
for sk in PADS:
    df = DRV[sk]
    for q in plan["pads"]:
        if q["face"] != "F" or q["ref"].startswith("J") or q["ref"] == "A1": continue
        x, y = df.l(q["at"])
        if abs(x) <= 8.45 and y >= 4.5: over.add((sk, q["ref"]))
if over: note(f"top-face chips lie under a drive tail on its way to its socket (1.2 mm tall against the sockets' 1.5 mm): {sorted(over)}")
# bodies: no pad of another part inside a socket or chip body on the same face
body = {}
for sk in PADS:
    for ref, fr, n, face in ((pm["drive_socket"][sk], DRV[sk], 32, "F"), (pm["sense_socket"][sk], SNS[sk], SENSE_PINS[sk], "B")):
        hw, y0, y1 = ffc_body(n); body[ref] = (fr, -hw, hw, y0, y1, face)
for q in plan["parts"]:
    if q["lib"] == "Package_SO":
        ps = q["pads"]; nn = len(ps); a = ps["1"]; bb = ps[str(nn // 2)]; cc = ps[str(nn)]
        fr = Frame(((a[0] + bb[0] + cc[0] + ps[str(nn // 2 + 1)][0]) / 4, (a[1] + bb[1] + cc[1] + ps[str(nn // 2 + 1)][1]) / 4), sub(a, bb))
        body[q["ref"]] = (fr, -2.2, 2.2, -(nn / 4 * 0.65 + 0.2), nn / 4 * 0.65 + 0.2, q["face"])
clash = set()
for ref, (fr, x0, x1, y0, y1, face) in body.items():
    for q in plan["pads"]:
        if q["ref"] == ref or q["face"] != face: continue
        x, y = fr.l(q["at"])
        if x0 - 0.1 <= x <= x1 + 0.1 and y0 - 0.1 <= y <= y1 + 0.1: clash.add((ref, q["ref"]))
check(not clash, f"no part's pad lies inside a socket or chip body on the same face {sorted(clash)[:6] if clash else ''}")
print(f"       heights: sockets {THD['height']} mm [src: THD drawing], TSSOP chips 1.2 mm max [src: TI and Nexperia outlines], 0402 parts about 0.35 mm [est]")
check(1.2 <= THD["height"], "every chip is lower than the sockets it sits beside")
note("how a rigid board about 58 x 113 mm sits on a forearm in its bracelet, how the tails lie stacked over the sockets in front of their own, and whether twelve tails can be plugged in by hand, are not modelled")
note("the left hand is the right hand mirrored: no photo or measurement of the left hand exists")

print("\nB. A STOCK FLEXITAC PAD (SO-101) AGAINST THE FOREARM BOARD")
print("    One stock pad plugs into the palm pair PA (" + pm["drive_socket"]["PA"] + " top, " + pm["sense_socket"]["PA"] + " underside),")
print("    through the extenders and ribbon cables already bought. Stock pad: 32 drive x 12 sense, tails 16.5 and 6.5 mm wide [src: reference-notes].")
sk = "PA"
check(len(pm["drive"][sk]) == 32 and len(pm["sense"][sk]) == 16, f"{sk} has a 32 pin and a 16 pin socket at 0.5 mm pitch, the stock reader's pair of sizes")
allok = True
for off in (0, 4):                      # the 12 contact tail sits at one side or the other of a 16 way path
    for drev in (False, True):
        for srev in (False, True):
            seen = set()
            for dpin in range(1, 33):
                bit = pm["drive"][sk][str(33 - dpin if drev else dpin)]["shift_bit"]
                for row in range(12):
                    spin = off + row + 1; s = pm["sense"][sk][str(17 - spin if srev else spin)]; seen.add((bit, s["mux"], s["channel"]))
            allok = allok and len(seen) == 384
check(allok, f"{sk}: 12 x 32 = 384 taxels, each with its own (driver output, mux, channel), for both side positions of the 12 pin tail and both seatings of each cable")
print(f"       its 16 sense contacts are split over two muxes: { {k: v['mux'] + ' ch ' + str(v['channel']) for k, v in pm['sense'][sk].items()} }")
check(all(v["pulldown"] for v in pm["sense"][sk].values()), f"{sk}: every sense line has its pulldown, so the 12 pin tail may land on any 12 of the 16")
note("this board has ONE 16 pin sense socket, so it reads one stock pad at a time. Both SO-101 fingers at once need the hand board (hardware/glove-board) or a second forearm board")
note("firmware/flexitac_compat/ reads this board through board_map.h, which gen_map.py writes from pinmap.json: re-run gen_map.py after every "
     "board build. The firmware is checked in simulation (test/run_sim.sh) and compiles for the STM32; it has not run on hardware")
note("the sockets take a 0.3 mm thick ribbon end with contacts facing the board; whether the bought cables seat the right way up is an arrival check")
note("the stock pad's 12 pin tail must be pushed against one side wall of the 16 way extender slot")

(HERE / "taxel_map.json").write_text(json.dumps(dict(note="Glove pads on the forearm board, one table per hand, each tail seated pin 1 to socket contact 1. "
     "A tail seated the other way round reverses its pad's lines; see pinmap.json.", taxels=default_map)))
print("\nopen items (not failures):"); [print("  -", x) for x in open_items]
print("\nFAILED:" if fails else "\nall checks passed", *fails, sep="\n  ")
sys.exit(1 if fails else 0)
