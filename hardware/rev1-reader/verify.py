#!/usr/bin/env python3
"""Independent audit of the saved board against the datasheet pin functions.

Reads touchy-rev1-reader.kicad_pcb back and checks every functional connection by pin
NAME (from the TI 74HC595 / CD74HC4067 pinouts and the WeAct header order), not by the
tables gen_board.py used. Also writes pinmap.json for the firmware.
Run with KiCad's bundled Python.
"""
import json, os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
b = pcbnew.LoadBoard(os.path.join(HERE, "touchy-rev1-reader.kicad_pcb"))
N = {}
for fp in b.GetFootprints():
    for p in fp.Pads():
        N.setdefault((fp.GetReference(), p.GetNumber()), set()).add(p.GetNetname())
def n(ref, pad):
    s = N[(ref, str(pad))]
    assert len(s) == 1, (ref, pad, s)
    return next(iter(s))
errs = []
def chk(cond, msg):
    if not cond: errs.append(msg)

HC595 = {"QA": 15, "QB": 1, "QC": 2, "QD": 3, "QE": 4, "QF": 5, "QG": 6, "QH": 7,
         "GND": 8, "QH'": 9, "SRCLR": 10, "SRCLK": 11, "RCLK": 12, "OE": 13, "SER": 14, "VCC": 16}
MUX_I = {0: 9, 1: 8, 2: 7, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 23, 9: 22, 10: 21, 11: 20, 12: 19, 13: 18, 14: 17, 15: 16}
MUX = {"COM": 1, "S0": 10, "S1": 11, "GND": 12, "S3": 13, "S2": 14, "E": 15, "VCC": 24}

# --- drive side
chk(n("U1", HC595["SER"]) == n("A1", "PB5") != "", "MOSI -> U1.SER")
for i in range(1, 5):
    u = f"U{i}"
    chk(n(u, HC595["SRCLK"]) == n("A1", "PB3") != "", f"{u} SRCLK = PB3")
    chk(n(u, HC595["RCLK"]) == n("A1", "PB7") != "", f"{u} RCLK = PB7")
    chk(n(u, HC595["OE"]) == n("A1", "PB9") != "", f"{u} OE = PB9")
    chk(n(u, HC595["SRCLR"]) == "+3V3" and n(u, HC595["VCC"]) == "+3V3" and n(u, HC595["GND"]) == "GND", f"{u} power")
    if i < 4:
        chk(n(u, HC595["QH'"]) == n(f"U{i+1}", HC595["SER"]) != "", f"{u} QH' -> U{i+1} SER")
chk(n("U1", HC595["RCLK"]) != n("U1", HC595["SRCLK"]), "RCLK separate from SRCLK")
drive = []
for sc in range(1, 33):
    chip, bit = (sc - 1) // 8, (sc - 1) % 8
    q = "QABCDEFGH"[0] + "ABCDEFGH"[bit]
    net = n(f"U{chip+1}", HC595[q])
    chk(net == n("J1", sc) != "", f"J1.{sc} = U{chip+1}.{q}")
    chk(net == n("J6", 33 - sc), f"J6.{33-sc} = SC{sc}")
    drive.append({"line": f"SC{sc}", "J1_pin": sc, "J6_pin": 33 - sc, "chip": f"U{chip+1}", "output": q,
                  "shift_bit": (sc - 1)})
chk(len({n("J1", p) for p in range(1, 33)}) == 32, "32 distinct drive nets")

# --- sense side
ADC = {"A": "PA2", "B": "PA3", "C": "PA6", "D": "PA7"}
gnd_r = {}
for fp in b.GetFootprints():
    r = fp.GetReference()
    if r.startswith("R"):
        a, c = n(r, 1), n(r, 2)
        gnd_r.setdefault(a, []).append((r, c, fp.GetValue()))
sense = []
allsns = set()
for k, L in enumerate("ABCD"):
    u, j = f"U{5+k}", f"J{2+k}"
    for ch in range(16):
        net = n(u, MUX_I[ch])
        chk(net == n(j, ch + 1) != "", f"{j}.{ch+1} = {u} I{ch}")
        rs = gnd_r.get(net, [])
        chk(len(rs) == 1 and rs[0][1] == "GND", f"{net} has exactly one pulldown to GND: {rs}")
        allsns.add(net)
        sense.append({"index": 16 * k + ch, "net": net, "connector": j, "pin": ch + 1, "mux": L,
                      "mux_ref": u, "channel": ch, "pulldown": rs[0][0] if rs else None})
    for s, pin in (("S0", "PA0"), ("S1", "PA1"), ("S2", "PA4"), ("S3", "PA5")):
        chk(n(u, MUX[s]) == n("A1", pin) != "", f"{u} {s} = {pin}")
    chk(n(u, MUX["E"]) == "GND" and n(u, MUX["GND"]) == "GND" and n(u, MUX["VCC"]) == "+3V3", f"{u} power/enable")
    com = n(u, MUX["COM"])
    series = [r for r in gnd_r.get(com, [])]
    chk(len(series) == 1 and series[0][1] == n("A1", ADC[L]), f"{u} COM -> series R -> {ADC[L]}: {series}")
chk(len(allsns) == 64, "64 distinct sense nets")
for s in ("3V3",):
    chk(N[("A1", s)] == {"+3V3"}, "A1 3V3 pins")
chk(N[("A1", "GND")] == {"GND"}, "A1 GND pins")
chk(N[("A1", "5V")] == {""}, "A1 5V pins not connected")
oe = n("A1", "PB9")
chk(any(c == "+3V3" for r, c, v in gnd_r.get(oe, [])), "OE pull-up to 3V3")

pinmap = {
    "mcu": {"MUX_A (ADC1_IN3)": "PA2", "MUX_B (ADC1_IN4)": "PA3", "MUX_C (ADC2_IN3)": "PA6", "MUX_D (ADC2_IN4)": "PA7",
            "MUX_S0": "PA0", "MUX_S1": "PA1", "MUX_S2": "PA4", "MUX_S3": "PA5",
            "SPI1_SCK -> SRCLK": "PB3", "SPI1_MOSI -> SER": "PB5", "RCLK (latch)": "PB7", "OE (active low, pulled up)": "PB9"},
    "drive": drive, "sense": sense,
    "notes": ["Shift 32 bits MSB-first so that the LAST bit clocked lands on QA of U1 = SC1; shift_bit k is the bit"
              " that ends up on that output when bit 0 is the last one clocked in.",
              "Mux channel c of mux X reads sense index 16*X + c. Stock pad SRn = J2 pin n = mux A channel n-1."],
}
json.dump(pinmap, open(os.path.join(HERE, "pinmap.json"), "w"), indent=1)
print("checks failed:" if errs else "all functional checks passed", *errs, sep="\n  ")
sys.exit(1 if errs else 0)
