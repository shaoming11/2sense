#!/usr/bin/env python3
"""Read the saved hand-wired forearm board back and check every functional connection by datasheet pin name. Writes pinmap.json.

Run with KiCad's bundled Python. The nets are read from the .kicad_pcb; the pin functions are typed in below from the 74HC595 and
74HC4067 pin tables; the MCU header order is taken from the rev 1 reader board's script; and the chip footprints, which plan.py
draws from its own model, are compared pad by pad with KiCad's library footprints (flipped for the underside ones) (section 5).
Hand-wired forearm board: seven 2 x 20 headers J1..J7; a pad is wired to one header, the palm to J6 plus the sense pins of J7; four muxes.
"""
import json, os, re, sys
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__))
b = pcbnew.LoadBoard(os.path.join(HERE, "touchy-forearm-board-wired.kicad_pcb"))
N = {}; POS = {}; VAL = {}
for fp in b.GetFootprints():
    VAL[fp.GetReference()] = fp.GetValue()
    for p in fp.Pads():
        N.setdefault((fp.GetReference(), p.GetNumber()), set()).add(p.GetNetname())
        POS.setdefault((fp.GetReference(), p.GetNumber()), []).append((pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
def n(ref, pad):
    s = N[(ref, str(pad))]; assert len(s) == 1, (ref, pad, s); return next(iter(s))
errs = []; notes = []
def chk(c, msg):
    print(("  ok   " if c else "  FAIL ") + msg)
    if not c: errs.append(msg)

HC595 = {"QA": 15, "QB": 1, "QC": 2, "QD": 3, "QE": 4, "QF": 5, "QG": 6, "QH": 7, "GND": 8, "QH'": 9, "SRCLR": 10, "SRCLK": 11, "RCLK": 12, "OE": 13, "SER": 14, "VCC": 16}
MUX_I = {0: 9, 1: 8, 2: 7, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 23, 9: 22, 10: 21, 11: 20, 12: 19, 13: 18, 14: 17, 15: 16}
MUX = {"COM": 1, "S0": 10, "S1": 11, "GND": 12, "S3": 13, "S2": 14, "E": 15, "VCC": 24}
# Logical sockets, so the firmware's tables keep their shape: a name, 32 drive contacts, 8 or 16 sense contacts.
PADS = ["TH", "IX", "MD", "RG", "LT", "PA"]                      # thumb, index, middle, ring, little, palm
HDR = {p: f"J{i + 1}" for i, p in enumerate(PADS)}
HEADERS = [f"J{i}" for i in range(1, 8)]
SENSE_PINS = (1, 2, 3, 4, 37, 38, 39, 40)                         # S1..S8 of a header
DRIVE_AT = {p: [(HDR[p], k + 4) for k in range(1, 33)] for p in PADS}          # drive contact k (D k) = header pin k + 4
SENSE_AT = {p: [(HDR[p], q) for q in SENSE_PINS] for p in PADS}
SENSE_AT["PA"] += [("J7", q) for q in SENSE_PINS]                 # palm sense 9..16 are S1..S8 of J7
SPINS = {p: len(SENSE_AT[p]) for p in PADS}
_same = dict(palm="PA", thumb="TH", index="IX", middle="MD", ring="RG", little="LT")
HANDS = {"right": dict(_same), "left": dict(_same)}              # wires go where they are soldered: both hands use the same headers
ADC_PINS = ("PA2", "PA6", "PB14", "PB15")

print("1. Driver chain (four 74HC595)")
chips = [r for r in VAL if VAL[r].startswith("74HC595")]
chk(len(chips) == 4, f"four 74HC595 found: {sorted(chips)}")
first = [u for u in chips if n(u, HC595["SER"]) == n("A1", "PB5")]
chk(len(first) == 1, "exactly one chip has SER on PB5 (SPI data)")
chain = first[:1]
while len(chain) < 4:
    nxt = [u for u in chips if u not in chain and n(u, HC595["SER"]) == n(chain[-1], HC595["QH'"]) != ""]
    if len(nxt) != 1: break
    chain.append(nxt[0])
chk(len(chain) == 4, f"the four chips form one chain QH' -> SER: {chain}")
for u in chips:
    chk(n(u, HC595["SRCLK"]) == n("A1", "PB3") != "" and n(u, HC595["RCLK"]) == n("A1", "PB7") != "" and n(u, HC595["OE"]) == n("A1", "PB9") != "", f"{u}: shift clock PB3, latch PB7, output enable PB9")
    chk(n(u, HC595["SRCLR"]) == "+3V3" and n(u, HC595["VCC"]) == "+3V3" and n(u, HC595["GND"]) == "GND", f"{u}: SRCLR and VCC on 3.3 V, GND on GND")
chk(len({n("A1", x) for x in ("PB3", "PB5", "PB7", "PB9")}) == 4, "the four driver control nets are different nets")
BIT = {}       # drive net -> shift bit (bit 0 = the last bit clocked in = QA of the first chip)
for k, u in enumerate(chain):
    for q, name in enumerate(["QA", "QB", "QC", "QD", "QE", "QF", "QG", "QH"]):
        net = n(u, HC595[name]); chk(net not in BIT and net != "", f"{u}.{name} drives its own net ({net})") if (net in BIT or net == "") else None; BIT[net] = 8 * k + q
chk(len(BIT) == 32, f"32 different drive nets, one per 74HC595 output")
oe = n("A1", "PB9"); pull = [r for r in VAL if r.startswith("R") and {n(r, 1), n(r, 2)} == {oe, "+3V3"}]
chk(len(pull) == 1, f"output enable has one pull-up to 3.3 V: {pull}")

print("2. Drive pins of the headers (pins 5 to 36 = D1 to D32)")
drive = {}
for p in PADS:
    nets = [n(*hp) for hp in DRIVE_AT[p]]
    chk(sorted(BIT[x] for x in nets if x in BIT) == list(range(32)), f"{p}: its 32 contacts reach all 32 driver outputs, one each")
    drive[p] = {str(i + 1): dict(net=nets[i], shift_bit=BIT.get(nets[i]), header=DRIVE_AT[p][i][0], pin=DRIVE_AT[p][i][1]) for i in range(32)}
ref = [n("J1", q) for q in range(5, 37)]
for h in HEADERS: chk([n(h, q) for q in range(5, 37)] == ref, f"{h}: pins 5 to 36 carry the same 32 drive nets as J1, pin for pin")
for h in HEADERS:
    chk(all(len(POS[(h, str(q))]) == 1 for q in range(1, 41)) and len([k for k in POS if k[0] == h]) == 40, f"{h}: 40 holes")
    xy = {q: POS[(h, str(q))][0] for q in range(1, 41)}
    ok = all(abs(xy[q + 2][0] - xy[q][0] - 2.54) < 1e-3 and abs(xy[q + 2][1] - xy[q][1]) < 1e-3 for q in range(1, 39)) and all(abs(xy[q + 1][0] - xy[q][0]) < 1e-3 and abs(xy[q + 1][1] - xy[q][1] - 2.54) < 1e-3 for q in range(1, 40, 2))
    chk(ok, f"{h}: a 2 x 20 grid at 2.54 mm, odd pins in the row toward the wrist, numbered as a ribbon-cable header is")

print("3. Sense pins (1 to 4 and 37 to 40 of each header), pulldowns and muxes (four 74HC4067)")
muxes = sorted(r for r in VAL if VAL[r].startswith("74HC4067"))
chk(len(muxes) == 4, f"four 74HC4067 found: {muxes}")
ADC = {}
for u in muxes:
    com = n(u, MUX["COM"]); pin = [x for x in ADC_PINS if n("A1", x) == com]
    chk(len(pin) == 1, f"{u}: common pin goes to one ADC pin: {pin}"); ADC[u] = pin[0] if pin else None
    for s, mp in (("S0", "PA0"), ("S1", "PA1"), ("S2", "PA4"), ("S3", "PA5")):
        chk(n(u, MUX[s]) == n("A1", mp) != "", f"{u}: {s} on {mp}") if n(u, MUX[s]) != n("A1", mp) else None
    chk(all(n(u, MUX[s]) == n("A1", mp) != "" for s, mp in (("S0", "PA0"), ("S1", "PA1"), ("S2", "PA4"), ("S3", "PA5"))), f"{u}: select pins S0..S3 on PA0, PA1, PA4, PA5")
    chk(n(u, MUX["E"]) == "GND" and n(u, MUX["GND"]) == "GND" and n(u, MUX["VCC"]) == "+3V3", f"{u}: enable and GND on GND, VCC on 3.3 V")
chk(len(set(ADC.values())) == 4, f"each mux has its own ADC pin: {ADC}")
chan = {}      # sense net -> (mux, channel)
for u in muxes:
    for c, pin in MUX_I.items():
        net = n(u, pin)
        if net: chk(net not in chan, f"{net} is on one mux input only") if net in chan else None; chan[net] = (u, c)
pulld = {}
for r in VAL:
    if r.startswith("R"):
        a, c = n(r, 1), n(r, 2)
        for x, y in ((a, c), (c, a)):
            if y == "GND": pulld.setdefault(x, []).append(r)
sense = {}
for p in PADS:
    nets = [n(*hp) for hp in SENSE_AT[p]]
    chk(len(set(nets)) == len(nets) and all(nets), f"{p}: {len(nets)} sense contacts, each on its own net")
    chk(all(x in chan for x in nets), f"{p}: every sense contact reaches a mux input")
    chk(all(len(pulld.get(x, [])) == 1 for x in nets), f"{p}: every sense line has exactly one pulldown to GND")
    sense[p] = {str(i + 1): dict(net=x, mux=chan.get(x, (None, None))[0], adc_pin=ADC.get(chan.get(x, (None, None))[0]), channel=chan.get(x, (None, None))[1], pulldown=(pulld.get(x) or [None])[0], header=SENSE_AT[p][i][0], pin=SENSE_AT[p][i][1]) for i, x in enumerate(nets)}
used = {(v["mux"], v["channel"]) for p in sense.values() for v in p.values()}
chk(len(used) == 56, f"56 sense lines (7 headers x 8) on 56 different mux inputs")
spare = sorted((u, c) for u in muxes for c, pin in MUX_I.items() if not n(u, pin))
chk(len(spare) == 8 and len(chan) == 56, f"the other 8 mux inputs have no copper on them: {spare}")
for u in muxes: chk(b.FindFootprintByReference(u).GetLayer() == pcbnew.B_Cu, f"{u} is on the underside") if b.FindFootprintByReference(u).GetLayer() != pcbnew.B_Cu else None
chk(all(fp.GetLayer() == pcbnew.B_Cu for fp in b.GetFootprints() if fp.GetReference()[0] in "URC"), "every chip, resistor and capacitor is on the underside (one face to assemble)")
for hand, m in HANDS.items():
    mx_of = {k: {v["mux"] for v in sense[s].values()} for k, s in m.items()}
    chk(len(set().union(*mx_of.values())) == 4, f"{hand} hand: its six pads use four muxes ({ {k: sorted(v) for k, v in mx_of.items()} })")
    chk(len({ADC[u] for v in mx_of.values() for u in v}) == 4, f"{hand} hand: those four muxes are on four different ADC pins")

print("4. MCU module socket against the rev 1 reader board's (checked against WeAct's picture), turned a quarter turn, USB toward the elbow")
src = open(os.path.join(HERE, "..", "rev1-reader", "gen_board.py")).read()
rows = {k: json.loads(re.search(k + r" = (\[.*?\])", src).group(1).replace("'", '"')) for k in ("A_OUT", "A_IN", "B_IN", "B_OUT")}
# rev 1, y up: column j at x = -2.54 j (USB toward +x), rows at y = 0, 2.54, 22.86, 25.4. Turned a quarter turn clockwise
# (USB toward -y, the elbow): (x, y) -> (y, -x). A mirrored socket cannot satisfy this.
ok = True; base = None; cnt = 0
for (k, names), u in zip(rows.items(), (0.0, 2.54, 22.86, 25.4)):
    byname = {}
    for j, nm in enumerate(names): byname.setdefault(nm, []).append((u, 2.54 * j))
    for nm, want in byname.items():
        got = [(x, -y) for x, y in POS[("A1", nm)]]
        for w in want:
            cand = [(g[0] - w[0], g[1] - w[1]) for g in got]
            if base is None and len(got) == 1: base = cand[0]
            if base is not None:
                cnt += 1
                if not any(abs(c[0] - base[0]) < 0.01 and abs(c[1] - base[1]) < 0.01 for c in cand): ok = False
chk(ok and cnt >= 40, f"the header holes sit where rev 1 has them after a quarter turn, not mirrored ({cnt} holes compared)")
usb_down = min(y for _, y in [(x, -y) for x, y in POS[("A1", "3V3")]]) < min(y for _, y in [(x, -y) for x, y in POS[("A1", "PC13")]])
chk(usb_down, "the USB end of the module (3V3 / 5V pins) is the end nearest the elbow")
chk(N[("A1", "3V3")] == {"+3V3"} and N[("A1", "GND")] == {"GND"} and N[("A1", "5V")] == {""} and N[("A1", "VREF+")] == {""}, "3V3 and GND pins on their planes; 5V and VREF+ left alone")

print("5. Chip footprints against KiCad's library footprints, flipped to the underside")
KLIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/Package_SO.pretty"
import math
def lib_match(ref, name, npins):
    tmp = pcbnew.BOARD(); fp = pcbnew.FootprintLoad(KLIB, name); tmp.Add(fp); fp.SetPosition(pcbnew.VECTOR2I(0, 0))
    under = b.FindFootprintByReference(ref).GetLayer() == pcbnew.B_Cu
    if under: fp.Flip(pcbnew.VECTOR2I(0, 0), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    L = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp.Pads()}
    Bp = {str(k): POS[(ref, str(k))][0] for k in range(1, npins + 1)}
    a = math.atan2(Bp[str(npins)][1] - Bp["1"][1], Bp[str(npins)][0] - Bp["1"][0]) - math.atan2(L[str(npins)][1] - L["1"][1], L[str(npins)][0] - L["1"][0])
    worst = 0.0
    for k in Bp:                                              # turn (never mirror) the library footprint onto the board's
        dx, dy = L[k][0] - L["1"][0], L[k][1] - L["1"][1]
        x = Bp["1"][0] + dx * math.cos(a) - dy * math.sin(a); y = Bp["1"][1] + dx * math.sin(a) + dy * math.cos(a)
        worst = max(worst, math.hypot(x - Bp[k][0], y - Bp[k][1]))
    return worst, "underside" if under else "top face"
for u in sorted(chips): w, f = lib_match(u, "TSSOP-16_4.4x5mm_P0.65mm", 16); chk(w < 0.03, f"{u}: all 16 pads where the library TSSOP-16 has them on the {f} (worst {w:.3f} mm)")
for u in muxes: w, f = lib_match(u, "TSSOP-24_4.4x7.8mm_P0.65mm", 24); chk(w < 0.03, f"{u}: all 24 pads where the library TSSOP-24 has them on the {f} (worst {w:.3f} mm)")

pinmap = dict(note="Hand-wired forearm board, generated. shift_bit b: shift a 32 bit word MSB first, bit b high drives that contact. A 'socket' here is a "
              "logical one: drive contact k is pin k + 4 (D k) of its header, sense contact k is S k (pins 1-4, 37-40); the palm's sense 9-16 are S1-S8 of J7.",
              mcu={"SPI clock": "PB3", "SPI data": "PB5", "latch": "PB7", "output enable (active low, pulled up)": "PB9", "mux select S0..S3": ["PA0", "PA1", "PA4", "PA5"]},
              chain=chain, adc=ADC, drive={p: drive[p] for p in PADS}, sense={p: sense[p] for p in PADS}, drive_socket=HDR, sense_socket={p: HDR[p] + ("+J7" if p == "PA" else "") for p in PADS}, spare_mux_inputs=spare,
              hands=HANDS, mux_face={u: ("underside" if b.FindFootprintByReference(u).GetLayer() == pcbnew.B_Cu else "top face") for u in muxes})
json.dump(pinmap, open(os.path.join(HERE, "pinmap.json"), "w"), indent=1)
print("\nFAILED:" if errs else "\nall connection checks passed", *errs, sep="\n  ")
sys.exit(1 if errs else 0)
