#!/usr/bin/env python3
"""Do the sensor pads fit the glove board? Checks the generated glove pads and the stock FlexiTac pad against pinmap.json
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

HAND = {"palm": "palm", "thumb": "finger_long", "index": "finger_long", "middle": "finger_long", "ring": "finger_long", "little": "finger_short"}
# THD0515-nnCL-SN, bottom contact [src: THD drawing "THD0515-xxCL-xx" rev X2, read 2026-11-24]
THD = dict(width=lambda n: 0.5 * (n + 1), width_tol=0.07, contact_len=4.0, thick=0.3, height=1.5)

def load(design):
    z = zipfile.ZipFile(BUILD / f"{design}__project_review_bundle.zip")
    pins = list(csv.DictReader(io.StringIO(z.read("pinout.csv").decode()))); lay = json.loads(z.read("derived-layout.json"))
    return pins, list(lay["boards"].values())
designs = {d: load(d) for d in set(HAND.values())}

print("A. GLOVE PADS AGAINST THE GLOVE BOARD")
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
note("fab tolerance: the tail outline has to be ordered at +/-0.05 mm to stay inside the socket's +/-0.07 mm; contact zone 0.3 mm thick with the stiffener")
note("the 16 pin and 8 pin sockets are now THD0515-16CL-SN and THD0515-08CL-SN (same series as the 32 pin); only the 8 pin has an LCSC number on record (C283141), stock and price unchecked")

print("A2. Every pad contact reaches the circuit, whichever way round its tail is seated")
taxels_total = 0; sense_used = {}; default_map = []
for pad, d in HAND.items():
    pins, _ = designs[d]
    nd = {r: sum(1 for p in pins if p["role"] == r) for r in {p["role"] for p in pins}}
    drole = next(r for r, c in nd.items() if c == 32); srole = next(r for r in nd if r != drole)
    dr = [(int(p["pin"]), int(p["logical_index"])) for p in pins if p["role"] == drole and p["logical_index"] and not p["net"].startswith("NC")]
    se = [(int(p["pin"]), int(p["logical_index"])) for p in pins if p["role"] == srole and p["logical_index"] and not p["net"].startswith("NC")]
    ns = nd[srole]
    check(ns == len(pm["sense"][pad]), f"{pad}: {ns} pin sense tail, {len(pm['sense'][pad])} pin socket {pm['sense_socket'][pad]}")
    worst = True
    for drev in (False, True):
        for srev in (False, True):
            seen = set()
            for dpin, dline in dr:
                bit = pm["drive"][pad][str(33 - dpin if drev else dpin)]["shift_bit"]
                for spin, sline in se:
                    s = pm["sense"][pad][str(ns + 1 - spin if srev else spin)]
                    seen.add((bit, s["mux"], s["channel"]))
                    if not drev and not srev: default_map.append(dict(pad=pad, drive_line_on_pad=dline, sense_line_on_pad=sline, shift_bit=bit, mux=s["mux"], adc_pin=s["adc_pin"], channel=s["channel"]))
            worst = worst and len(seen) == len(dr) * len(se) and all(b is not None and m for b, m, c in seen)
    check(worst, f"{pad} ({d}): {len(dr)} drive x {len(se)} sense = {len(dr) * len(se)} taxels, each with its own (driver output, mux, channel) in all four seatings")
    taxels_total += len(dr) * len(se)
    for v in pm["sense"][pad].values(): sense_used.setdefault((v["mux"], v["channel"]), []).append(pad)
check(all(len(v) == 1 for v in sense_used.values()) and len(sense_used) == 56, "no mux input is shared between two pads (56 inputs used of 64)")
check(taxels_total == 1648, f"whole hand: {taxels_total} taxels")
note("which end of each socket a tail's pin 1 lands on is not known until a pad is mounted: firmware needs one 'reversed' flag per tail, found with a one-corner press test")

print("A3. Faces, sockets and tails")
by_ref = {}
for q in plan["pads"]: by_ref.setdefault(q["ref"], []).append(q)
for pad in HAND:
    check(all(q["face"] == "F" for q in by_ref[pm["drive_socket"][pad]]) and all(q["face"] == "B" for q in by_ref[pm["sense_socket"][pad]]), f"{pad}: drive socket on the top face, sense socket on the underside")
note("faces rest on the mounting rule in HANDOFF.md (drive tails arrive contacts-down, sense tails contacts-up): worked out, never tried on a hand")
S = {(s["pad"], s["kind"]): s for s in MODEL["sockets"]}
for pad in HAND:
    tip = S[(pad, "drive")]["tip"]; u = unit(S[(pad, "drive")]["dir"]); moved = dot(sub(DRV[pad].P, sub(tip, mul(u, 0.4))), u)
    extra = 10.0 + SENSE_AT[pad]          # the sense tail is 10 mm longer than the drive tail; its socket sits SENSE_AT further toward the tail
    print(f"       {pad:7s} drive socket {moved:+.1f} mm along its tail from the glove model's spot; sense tail has {extra:.1f} mm more slack than the drive tail")
    check(abs(moved) <= 1.6 and 0 <= extra <= 14, f"{pad}: socket within 1.6 mm of the model's position; sense tail reaches with slack to spare")
note("tail lengths and fist slack are the glove model's [calc from est]; the index finger had the least (about 12 mm)")
# nothing but tracks under a sense tail: the tail runs under the board from the edge to its socket
bad = []
for pad in HAND:
    sf = SNS[pad]; n = SENSE_PINS[pad]; hw = tail_half(n) + 0.2
    for q in plan["pads"]:
        if q["face"] != "B" or q["ref"] == pm["sense_socket"][pad]: continue
        x, y = sf.l(q["at"])
        if abs(x) <= hw and y >= 4.5 and inside(q["at"], OUTLINE): bad.append((pad, q["ref"]))
check(not bad, f"no part sits under a sense tail on its way to its socket {sorted(set(bad))[:6] if bad else ''}")
# bodies: no pad of another part inside a socket or chip body on the same face
body = {}
for pad in HAND:
    for ref, fr, n in ((pm["drive_socket"][pad], DRV[pad], 32), (pm["sense_socket"][pad], SNS[pad], SENSE_PINS[pad])):
        hw, y0, y1 = ffc_body(n); body[ref] = (fr, -hw, hw, y0, y1, plan_face := ("F" if ref == pm["drive_socket"][pad] else "B"))
for q in plan["parts"]:
    if q["lib"] == "Package_SO":
        ps = q["pads"]; nn = len(ps); a = ps["1"]; bb = ps[str(nn // 2)]; cc = ps[str(nn)]
        fr = Frame(((a[0] + bb[0] + cc[0] + ps[str(nn // 2 + 1)][0]) / 4, (a[1] + bb[1] + cc[1] + ps[str(nn // 2 + 1)][1]) / 4), sub(a, bb))
        body[q["ref"]] = (fr, -2.2, 2.2, -(nn / 4 * 0.65 + 0.2), nn / 4 * 0.65 + 0.2, "B")
clash = set()
for ref, (fr, x0, x1, y0, y1, face) in body.items():
    for q in plan["pads"]:
        if q["ref"] == ref or q["face"] != face: continue
        x, y = fr.l(q["at"])
        if x0 - 0.1 <= x <= x1 + 0.1 and y0 - 0.1 <= y <= y1 + 0.1: clash.add((ref, q["ref"]))
check(not clash, f"no part's pad lies inside a socket or chip body on the same face {sorted(clash)[:6] if clash else ''}")
print(f"       underside heights: sockets {THD['height']} mm [src: THD drawing], TSSOP chips 1.2 mm max [src: TI and Nexperia outlines], 0402 parts about 0.35 mm [est]")
check(1.2 <= THD["height"], "every underside chip is lower than the sockets it sits beside")
note("how a rigid board about 80 x 68 mm sits on the back of this hand, and whether twelve tails can be plugged in by hand at these spacings, is not modelled")

print("\nB. STOCK FLEXITAC PAD (SO-101) AGAINST THE GLOVE BOARD")
print("    One stock pad plugs into the palm's pair: 32 pin drive socket " + pm["drive_socket"]["palm"] + " (top) and 16 pin sense socket " + pm["sense_socket"]["palm"] + " (underside),")
print("    through the extenders and ribbon cables already bought. Stock pad: 32 drive x 12 sense, tails 16.5 and 6.5 mm wide [src: reference-notes].")
check(len(pm["drive"]["palm"]) == 32 and len(pm["sense"]["palm"]) == 16, "palm port has a 32 pin and a 16 pin socket at 0.5 mm pitch, the stock reader's pair of sizes")
allok = True; cases = {}
for off in (0, 4):                      # the 12 contact tail sits at one side or the other of a 16 way path
    for drev in (False, True):
        for srev in (False, True):
            seen = set()
            for dpin in range(1, 33):
                bit = pm["drive"]["palm"][str(33 - dpin if drev else dpin)]["shift_bit"]
                for row in range(12):
                    spin = off + row + 1; s = pm["sense"]["palm"][str(17 - spin if srev else spin)]; seen.add((bit, s["channel"]))
            allok = allok and len(seen) == 384
check(allok, "12 x 32 = 384 taxels, each with its own (driver output, mux channel), for both side positions of the 12 pin tail and both seatings of each cable")
check(len({v["mux"] for v in pm["sense"]["palm"].values()}) == 1, f"all 16 palm sense contacts are on one mux ({pm['sense']['palm']['1']['mux']}, ADC pin {pm['sense']['palm']['1']['adc_pin']}), so a stock pad needs one ADC pin")
check(all(v["pulldown"] for v in pm["sense"]["palm"].values()), "every palm sense line has its pulldown, so the 12 pin tail may land on any 12 of the 16")
note("the firmware in firmware/flexitac_compat/ is written for the rev 1 bench board (contact n = line n, channel = row + 4). On the glove board both are "
     "table lookups from pinmap.json, and the ADC pin differs. The sketch has not been changed or re-simulated for this board")
note("a second stock pad needs a second board (or a second 16 pin sense socket): only the palm has a 16 pin socket")
note("the sockets take a 0.3 mm thick ribbon end with contacts facing the board; whether the bought cables seat the right way up is an arrival check")
note("the stock pad's 12 pin tail must be pushed against one side wall of the 16 way extender slot")

(HERE / "taxel_map.json").write_text(json.dumps(dict(note="Glove pads on the glove board, each tail seated pin 1 to socket contact 1. A tail seated the other way "
     "round reverses its pad's lines; see pinmap.json.", taxels=default_map)))
print("\nopen items (not failures):"); [print("  -", x) for x in open_items]
print("\nFAILED:" if fails else "\nall checks passed", *fails, sep="\n  ")
sys.exit(1 if fails else 0)
