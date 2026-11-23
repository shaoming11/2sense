#!/usr/bin/env python3
"""Generate the touchy rev 1 reader board (KiCad 10).

Run with KiCad's bundled Python:
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 gen_board.py

This script is the single source of truth for the netlist, placement and routing.
Coordinates in this file are (x, u) in mm: x from the left board edge, u UP from the
bottom board edge (the edge the FFC cables leave from).
"""
import json
import math
import os

import pcbnew
from pcbnew import VECTOR2I, FromMM, ToMM

HERE = os.path.dirname(os.path.abspath(__file__))
KLIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
OUT = os.path.join(HERE, "touchy-rev1-reader.kicad_pcb")

W, H = 99.0, 69.0
OX, OY = 30.0, 30.0
F, B = pcbnew.F_Cu, pcbnew.B_Cu

board = pcbnew.BOARD()
board.SetCopperLayerCount(4)

# ---------------------------------------------------------------- helpers
def pt(x, u):
    return VECTOR2I(FromMM(OX + x), FromMM(OY + H - u))


def xu(v):
    return (ToMM(v.x) - OX, H - (ToMM(v.y) - OY))


_nets = {}


def net(name):
    if name not in _nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        _nets[name] = ni
    return _nets[name]


def track(n, pts, w=0.2, layer=F):
    for a, b in zip(pts, pts[1:]):
        if abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6:
            continue
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(*a))
        t.SetEnd(pt(*b))
        t.SetWidth(FromMM(w))
        t.SetLayer(layer)
        t.SetNet(net(n))
        board.Add(t)


def via(n, x, u, dia=0.6, drill=0.3):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pt(x, u))
    v.SetLayerPair(F, B)
    v.SetWidth(F, FromMM(dia))
    v.SetDrill(FromMM(drill))
    v.SetNet(net(n))
    board.Add(v)
    return (x, u)


PADS = {}  # (ref, padnumber) -> list of (x,u)
NETLIST = {}  # netname -> list of "REF.pad"
BOM = []  # (ref, value, footprint, note)


def assign(fp, padnets):
    ref = fp.GetReference()
    for pad in fp.Pads():
        num = pad.GetNumber()
        PADS.setdefault((ref, num), []).append(xu(pad.GetPosition()))
        nn = padnets.get(num)
        if nn:
            pad.SetNet(net(nn))
            NETLIST.setdefault(nn, []).append(f"{ref}.{num}")


def place(lib, name, ref, value, x, u, rot, padnets, show_ref=True, note=""):
    fp = pcbnew.FootprintLoad(os.path.join(KLIB, lib + ".pretty"), name)
    assert fp is not None, name
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(pt(x, u))
    fp.SetOrientationDegrees(rot)
    fp.Reference().SetVisible(show_ref)
    board.Add(fp)
    assign(fp, padnets)
    BOM.append((ref, value, name, note))
    return fp


def pp(ref, num):
    return PADS[(ref, str(num))][0]


def two_pin(lib, name, ref, value, p1, p2, n1, n2, show_ref=False, note=""):
    """Place a 2-pad part so pad 1 sits at p1 and pad 2 at p2 (axis-aligned)."""
    cx, cu = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
    best = None
    for rot in (0, 90, 180, 270):
        fp = pcbnew.FootprintLoad(os.path.join(KLIB, lib + ".pretty"), name)
        fp.SetPosition(pt(cx, cu))
        fp.SetOrientationDegrees(rot)
        q = xu(fp.FindPadByNumber("1").GetPosition())
        d = math.hypot(q[0] - p1[0], q[1] - p1[1])
        if best is None or d < best[0]:
            best = (d, rot)
    assert best[0] < 0.12, (ref, best, p1, p2)
    return place(lib, name, ref, value, cx, cu, best[1], {"1": n1, "2": n2}, show_ref, note)


def custom_fp(ref, value, x, u, note="", fpname="custom"):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(pt(x, u))
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    board.Add(fp)
    BOM.append((ref, value, fpname, note))
    return fp


def add_pad(fp, num, x, u, w, h, nn=None, layer="F", drill=None, round_=False):
    pad = pcbnew.PAD(fp)
    pad.SetNumber(str(num))
    if drill:
        pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
        pad.SetLayerSet(pcbnew.PAD.PTHMask())
        pad.SetDrillSize(VECTOR2I(FromMM(drill), FromMM(drill)))
    else:
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        ls = pcbnew.LSET()
        for l in ((pcbnew.F_Cu, pcbnew.F_Paste, pcbnew.F_Mask) if layer == "F"
                  else (pcbnew.B_Cu, pcbnew.B_Paste, pcbnew.B_Mask)):
            ls.AddLayer(l)
        pad.SetLayerSet(ls)
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE if round_ else pcbnew.PAD_SHAPE_RECT)
    pad.SetSize(VECTOR2I(FromMM(w), FromMM(h)))
    pad.SetPosition(pt(x, u))
    fp.Add(pad)
    ref = fp.GetReference()
    PADS.setdefault((ref, str(num)), []).append((x, u))
    if nn:
        pad.SetNet(net(nn))
        NETLIST.setdefault(nn, []).append(f"{ref}.{num}")
    return pad


def silk_line(a, b, w=0.15, layer=pcbnew.F_SilkS):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pt(*a))
    s.SetEnd(pt(*b))
    s.SetLayer(layer)
    s.SetWidth(FromMM(w))
    board.Add(s)


def silk_rect(x0, u0, x1, u1, layer=pcbnew.F_SilkS):
    for a, b in (((x0, u0), (x1, u0)), ((x1, u0), (x1, u1)), ((x1, u1), (x0, u1)), ((x0, u1), (x0, u0))):
        silk_line(a, b, layer=layer)


def text(s, x, u, size=1.0, layer=pcbnew.F_SilkS, rot=0, mirror=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(pt(x, u))
    t.SetLayer(layer)
    t.SetTextSize(VECTOR2I(FromMM(size), FromMM(size)))
    t.SetTextThickness(FromMM(max(0.15, size * 0.15)))
    t.SetTextAngleDegrees(rot)
    if mirror:
        t.SetMirrored(True)
    board.Add(t)


R_LIB, R_STD, R_HS = "Resistor_SMD", "R_0603_1608Metric", "R_0603_1608Metric_Pad0.98x0.95mm_HandSolder"
C_LIB, C_HS = "Capacitor_SMD", "C_0603_1608Metric_Pad1.08x0.95mm_HandSolder"

# ---------------------------------------------------------------- FFC connectors
# Land patterns copied from the original FlexiTac reading board Gerbers
# (Gerber_16_32.zip, top copper): pad sizes, pitch, mounting-pad offsets and pin-1 end.
# Local frame: cable opening toward the bottom board edge, pin 1 on the LEFT.

def ffc16(ref, cx, usig, nets_by_pin, label):
    fp = custom_fp(ref, "FFC05001-16SBB124W5M", cx, usig,
                   "16P 0.5 mm FFC, LCSC C2856801", "FFC-SMD_FFC05001-16SBB124W5M")
    for n in range(1, 17):
        add_pad(fp, n, cx - 3.75 + 0.5 * (n - 1), usig, 0.3, 1.3, nets_by_pin.get(n))
    add_pad(fp, "MP", cx - 5.725, usig - 2.350, 2.4, 3.0)
    add_pad(fp, "MP", cx + 5.725, usig - 2.425, 2.4, 3.0)
    silk_line((cx - 6.75, usig - 4.1), (cx - 6.75, usig - 5.67))
    silk_line((cx + 6.75, usig - 4.1), (cx + 6.75, usig - 5.67))
    silk_line((cx - 6.75, usig - 5.67), (cx + 6.75, usig - 5.67))
    silk_line((cx - 4.35, usig + 0.3), (cx - 4.35, usig + 1.1))  # pin 1 mark
    text("1", cx - 4.9, usig + 1.5, 0.7)
    text(label, cx, usig + 2.2, 0.8)
    return fp


def ffc32(ref, cx, usig, nets_by_pin, back=False):
    fp = custom_fp(ref, "THD0515-32CL-SN", cx, usig,
                   "32P 0.5 mm FFC, LCSC C283153" + (" (bottom side, optional)" if back else ""),
                   "FFC-SMD_32P-P0.50_THD0515-32CL-SN")
    layer = "B" if back else "F"
    for n in range(1, 33):
        x = cx - 7.75 + 0.5 * (n - 1)
        if back:
            x = cx + 7.75 - 0.5 * (n - 1)  # mirrored: the part is seen from the other side
        add_pad(fp, n, x, usig, 0.3, 1.2, nets_by_pin.get(n), layer)
    add_pad(fp, "MP", cx - 9.9, usig - 2.70, 1.5, 1.8, None, layer)
    add_pad(fp, "MP", cx + 9.9, usig - 2.70, 1.5, 1.8, None, layer)
    sl = pcbnew.B_SilkS if back else pcbnew.F_SilkS
    silk_line((cx - 10.05, usig - 3.9), (cx - 10.05, usig - 5.0), layer=sl)
    silk_line((cx + 10.05, usig - 3.9), (cx + 10.05, usig - 5.0), layer=sl)
    silk_line((cx - 10.05, usig - 5.0), (cx + 10.05, usig - 5.0), layer=sl)
    p1x = cx + 8.35 if back else cx - 8.35
    silk_line((p1x, usig + 0.3), (p1x, usig + 1.1), layer=sl)
    return fp


# ================================================================ DRIVE BLOCK
XC = 6.0  # 595 column centre
UC = [20.0, 33.3, 46.6, 59.9]  # chip centres, U1 (bottom) .. U4 (top)
XT = [10.9 + 0.6 * i for i in range(32)]  # channel track x, index i = DRV(i+1) = SC(i+1)
XJ = (XT[0] + XT[-1]) / 2  # drive connector centre
U_JDRV = 5.4
LANE = {"SPI_SCK": XC - 1.6, "DRV_RCLK": XC - 0.8, "DRV_OE": XC + 0.0, "SPI_MOSI": XC + 0.8}


def drv(i):
    return f"DRV{i + 1}"


for n, uc in enumerate(UC):
    ref = f"U{n + 1}"
    ser_in = "SPI_MOSI" if n == 0 else f"SER{n}"
    ser_out = f"SER{n + 1}" if n < 3 else None
    padnets = {"8": "GND", "16": "+3V3", "10": "+3V3", "11": "SPI_SCK", "12": "DRV_RCLK",
               "13": "DRV_OE", "14": ser_in, "15": drv(8 * n)}
    if ser_out:
        padnets["9"] = ser_out
    for p in range(1, 8):
        padnets[str(p)] = drv(8 * n + p)
    place("Package_SO", "SO-16_5.3x10.2mm_P1.27mm", ref, "SN74HC595NSR", XC, uc, 180, padnets,
          note="TI NS package (5.3 mm body), LCSC C191873")
    # orientation check: outputs face the channel (right), pin 1 at the bottom
    assert pp(ref, 1)[0] > XC and pp(ref, 1)[1] < uc and pp(ref, 16)[0] < XC and pp(ref, 9)[1] > uc
    # QB..QH (pins 1..7) -> channel
    for p in range(1, 8):
        px, pu = pp(ref, p)
        i = 8 * n + p
        track(drv(i), [(px, pu), (XT[i], pu), (XT[i], 8.6)])
    # QA (pin 15) wraps under the body and below pin 1
    px, pu = pp(ref, 15)
    i = 8 * n
    track(drv(i), [(px, pu), (XC + 1.75, pu), (XC + 1.75, uc - 5.595), (XT[i], uc - 5.595), (XT[i], 8.6)])
    # GND pin 8, +3V3 pin 10 (SRCLR)
    px, pu = pp(ref, 8)
    track("GND", [(px, pu), (XC + 1.65, pu)], 0.3)
    via("GND", XC + 1.65, pu)
    px, pu = pp(ref, 10)
    track("+3V3", [(px, pu), (XC + 1.65, pu)])
    via("+3V3", XC + 1.65, pu)
    # control vias onto the B.Cu lanes
    for pin, nn in ((11, "SPI_SCK"), (12, "DRV_RCLK"), (13, "DRV_OE")):
        px, pu = pp(ref, pin)
        track(nn, [(px, pu), (LANE[nn], pu)])
        via(nn, LANE[nn], pu)
    px, pu = pp(ref, 14)
    if n == 0:
        track("SPI_MOSI", [(px, pu), (LANE["SPI_MOSI"], pu)])
        via("SPI_MOSI", LANE["SPI_MOSI"], pu)
    # serial chain to the chip above
    if ser_out:
        px, pu = pp(ref, 9)
        qx, qu = XC - 3.4625, UC[n + 1] - 1.905
        track(ser_out, [(px, pu), (XC - 5.15, pu), (XC - 5.15, qu), (qx, qu)])
    # decoupling cap below the chip
    cref = f"C{n + 1}"
    two_pin(C_LIB, C_HS, cref, "100n", (XC - 2.5, uc - 6.9), (XC - 4.225, uc - 6.9), "+3V3", "GND")
    px, pu = pp(ref, 16)
    track("+3V3", [(px, pu), (XC - 2.6, pu), (XC - 2.6, uc - 6.9)], 0.3)
    track("+3V3", [(XC - 2.5, uc - 6.9), (XC - 2.5, uc - 8.0)], 0.3)
    via("+3V3", XC - 2.5, uc - 8.0)
    track("GND", [(XC - 4.225, uc - 6.9), (XC - 4.225, uc - 8.0)], 0.3)
    via("GND", XC - 4.225, uc - 8.0)

# B.Cu control lanes under the 595 column
track("SPI_SCK", [(LANE["SPI_SCK"], UC[0] + 1.905), (LANE["SPI_SCK"], UC[3] + 1.905)], layer=B)
track("DRV_RCLK", [(LANE["DRV_RCLK"], UC[0] + 0.635), (LANE["DRV_RCLK"], UC[3] + 0.635)], layer=B)
track("DRV_OE", [(LANE["DRV_OE"], UC[0] - 0.635), (LANE["DRV_OE"], UC[3] - 0.635)], layer=B)

# drive connectors: front (stock-pad port, original pinout pin n = SCn) and a mirrored
# copy on the back that shares the same 32 lines through vias.
j1 = ffc32("J1", XJ, U_JDRV, {n: drv(n - 1) for n in range(1, 33)})
j6 = ffc32("J6", XJ, U_JDRV, {32 - i: drv(i) for i in range(32)}, back=True)
text("J1 DRIVE  pin n = SC n", XJ + 1.0, 14.0, 0.8)
text("1", XJ - 9.0, U_JDRV + 1.6, 0.7)
text("J6 DRIVE (back)  pin n = SC(33-n)", XJ, U_JDRV + 3.0, 0.8, pcbnew.B_SilkS, mirror=True)
for i in range(32):
    xp = XJ - 7.75 + 0.5 * i
    uv = 9.4 + 1.0 * (i % 4)
    track(drv(i), [(XT[i], 8.6), (xp, 6.2), (xp, U_JDRV)])
    via(drv(i), XT[i], uv)
    track(drv(i), [(XT[i], uv), (XT[i], 8.6), (xp, 6.2), (xp, U_JDRV)], layer=B)

# drive-line test point on SC32 (QH of U4) for the droop measurement
px, pu = pp("U4", 7)
tp = custom_fp("TP5", "TP SC32", 31.8, pu, "test pad", "TestPad_D1.5")
add_pad(tp, 1, 31.8, pu, 1.5, 1.5, drv(31), round_=True)
track(drv(31), [(XT[31], pu), (31.8, pu)])
text("SC32", 34.6, pu, 0.8)

# ================================================================ SENSE CELLS
PITCH = 16.95
CX = [38.625 + PITCH * k for k in range(4)]
UM = 18.0 + 6.985  # mux centre; row 11 at u = 18.0
U_JSNS = 6.0
LEVEL = {"MUX_S0": 13.4, "MUX_S1": 14.2, "MUX_S2": 15.0, "MUX_S3": 15.8}  # B.Cu select buses
RAIL_BOT, RAIL_TOP = 18.3, 35.9
# 4067 pinout: 1 COM, 2..9 = I7..I0, 10 S0, 11 S1, 12 GND, 13 S3, 14 S2, 15 E#, 16..23 = I15..I8, 24 VCC
CH_PIN = {**{c: 9 - c for c in range(8)}, **{c: 31 - c for c in range(8, 16)}}
rnum = 1
for k, cx in enumerate(CX):
    L = "ABCD"[k]
    uref = f"U{5 + k}"
    sns = lambda c, k=k: f"SNS{16 * k + c}"
    padnets = {"1": f"MUX_{L}_RAW", "10": "MUX_S0", "11": "MUX_S1", "12": "GND", "13": "MUX_S3",
               "14": "MUX_S2", "15": "GND", "24": "+3V3"}
    for c in range(16):
        padnets[str(CH_PIN[c])] = sns(c)
    place("Package_SO", "SOIC-24W_7.5x15.4mm_P1.27mm", uref, "CD74HC4067M96", cx, UM, 0, padnets,
          note="SOIC-24 wide, LCSC C496123")
    assert pp(uref, 1)[0] < cx and pp(uref, 1)[1] > UM and pp(uref, 24)[0] > cx
    jref = f"J{2 + k}"
    lab = f"J{2 + k} SNS {L} {16 * k}-{16 * k + 15}"
    ffc16(jref, cx, U_JSNS, {c + 1: sns(c) for c in range(16)}, "")
    text(lab, cx, 8.9, 0.7)
    text(f"R{16 * k + 1}-{16 * k + 16}", cx, 22.0, 0.7)
    for c in range(16):
        xp = cx - 3.75 + 0.5 * c
        xb = cx + (c - 7.5) * 0.42
        px, pu = pp(uref, CH_PIN[c])
        side = -1 if c < 8 else 1
        r1 = (cx + side * 6.325, pu)
        r2 = (cx + side * 7.975, pu)
        track(sns(c), [(xp, U_JSNS), (xp, 7.2), (xb, 10.5), (xb, pu), r1])
        two_pin(R_LIB, R_STD, f"R{rnum}", "10k", r1, r2, sns(c), "GND",
                note="sense pulldown, value TBD after Velostat measurement")
        rnum += 1
    # GND rails beside the resistor columns (shared with the neighbouring cell)
    for side in ((-1, 1) if k == 0 else (1,)):
        xr = cx + side * 8.475
        track("GND", [(xr, RAIL_BOT), (xr, RAIL_TOP)], 0.6)
        for uv in (RAIL_BOT, RAIL_TOP, 26.9):
            pass
        via("GND", xr, RAIL_BOT)
        via("GND", xr, RAIL_TOP)
    # select pins -> vias on the B.Cu buses
    for pin, nn, dx in ((10, "MUX_S0", -7.3), (11, "MUX_S1", -6.4), (14, "MUX_S2", 7.3), (13, "MUX_S3", 6.4)):
        px, pu = pp(uref, pin)
        track(nn, [(px, pu), (cx + dx, pu), (cx + dx, LEVEL[nn])])
        via(nn, cx + dx, LEVEL[nn])
    # GND pin 12 -> via below the pad; E# pin 15 -> right rail
    px, pu = pp(uref, 12)
    track("GND", [(px, pu), (px, pu - 0.95)], 0.3)
    via("GND", px, pu - 0.95)
    px, pu = pp(uref, 15)
    track("GND", [(px, pu), (cx + 8.475, pu)], 0.3)
    # VCC pin 24 + decoupling cap above it
    px, pu = pp(uref, 24)
    two_pin(C_LIB, C_HS, f"C{5 + k}", "100n", (px, pu + 0.98), (px, pu + 2.705), "+3V3", "GND")
    track("+3V3", [(px, pu), (px, pu + 0.98), (cx + 3.4, pu + 0.98)], 0.3)
    via("+3V3", cx + 3.4, pu + 0.98)
    track("GND", [(px, pu + 2.705), (cx + 8.475, pu + 2.705)], 0.3)
    # COM pin 1 -> series R (0R link) -> shunt C (not fitted) -> test pad -> ADC
    px, pu = pp(uref, 1)
    ra, rb = (px, pu + 1.33), (px, pu + 3.155)
    two_pin(R_LIB, R_HS, f"R{65 + k}", "0R", ra, rb, f"MUX_{L}_RAW", f"MUX_{L}", note="ADC filter series R, 0R link by default")
    track(f"MUX_{L}_RAW", [(px, pu), ra])
    c1, c2 = (px - 1.4, rb[1]), (px - 3.125, rb[1])
    two_pin(C_LIB, C_HS, f"C{9 + k}", "DNP", c1, c2, f"MUX_{L}", "GND", note="ADC filter shunt C, leave empty at first")
    track(f"MUX_{L}", [rb, c1])
    track("GND", [c2, (cx - 8.475, rb[1])], 0.3)
    tpu = pu + 4.93
    tp = custom_fp(f"TP{1 + k}", f"TP MUX_{L}", px, tpu, "test pad", "TestPad_D1.5")
    add_pad(tp, 1, px, tpu, 1.5, 1.5, f"MUX_{L}", round_=True)
    track(f"MUX_{L}", [rb, (px, tpu)])
    text(f"MUX {L}", px + 3.6, tpu - 0.2, 0.8)

# select buses (B.Cu): horizontals under the cells, verticals up the left, lanes to the MCU
XV = {"MUX_S3": 29.2, "MUX_S2": 28.4, "MUX_S1": 27.6, "MUX_S0": 26.8}
ENDX = {"MUX_S0": CX[3] - 7.3, "MUX_S1": CX[3] - 6.4, "MUX_S2": CX[3] + 7.3, "MUX_S3": CX[3] + 6.4}

# ================================================================ MCU SOCKET
# WeAct STM32G431CBU6 "mini" core board (36.28 x 28.14 mm, two 2x12 headers), top view,
# rotated 180 deg so the ADC header faces the muxes and USB-C points right.
# Pin order and hole positions from WeAct's SchDoc and board-shape PDFs.
X0 = 77.8  # column j = 0 (USB end)
UA_O, UA_I, UB_I, UB_O = 41.0, 43.54, 63.86, 66.4
A_OUT = ["3V3", "GND", "PB11", "VREF+", "PB1", "PC4", "PA6", "PA4", "PA2", "PA0", "PC15", "PC13"]
A_IN = ["3V3", "GND", "PB10", "PB2", "PB0", "PA7", "PA5", "PA3", "PA1", "NRST", "PC14", "VBAT"]
B_IN = ["5V", "GND", "PB13", "PB15", "PA8", "PA10", "PA12", "PC10", "PB3", "PB5", "PB7", "PB9"]
B_OUT = ["5V", "GND", "PB12", "PB14", "PC6", "PA9", "PA11", "PA15", "PC11", "PB4", "PB6", "PB8"]
PINMAP = {"PA2": "MUX_A", "PA3": "MUX_B", "PA6": "MUX_C", "PA7": "MUX_D",
          "PA0": "MUX_S0", "PA1": "MUX_S1", "PA4": "MUX_S2", "PA5": "MUX_S3",
          "PB3": "SPI_SCK", "PB5": "SPI_MOSI", "PB7": "DRV_RCLK", "PB9": "DRV_OE",
          "3V3": "+3V3", "GND": "GND"}
mcu = custom_fp("A1", "WeAct STM32G431CBU6 core board", X0 - 13.97, 53.7,
                "plugs into 2x 2x12 2.54 mm female sockets", "WeAct_G431_mini_socket")
HOLE = {}
for names, u in ((A_OUT, UA_O), (A_IN, UA_I), (B_IN, UB_I), (B_OUT, UB_O)):
    for j, nm in enumerate(names):
        x = X0 - 2.54 * j
        add_pad(mcu, nm, x, u, 1.7, 1.7, PINMAP.get(nm), drill=1.0, round_=True)
        HOLE.setdefault(nm, []).append((x, u))
silk_rect(X0 - 27.94 - 1.37, UA_O - 1.37, X0 + 6.97, UB_O + 1.37)
text("A1  WeAct STM32G431 mini", X0 - 14.0, 55.5, 1.0)
text("USB-C this end >", X0 - 3.0, 52.5, 0.8)
text("ADC header (A pins) this side", X0 - 14.0, 46.0, 0.7)


def xj(j):
    return X0 - 2.54 * j


# --- select nets on B.Cu
SEL = {"MUX_S0": ("PA0", 39.4, None), "MUX_S1": ("PA1", 38.6, xj(9) + 1.27),
       "MUX_S2": ("PA4", 37.8, None), "MUX_S3": ("PA5", 37.0, xj(7) + 1.27)}
for nn, (pin, lane_u, gapx) in SEL.items():
    hx, hu = HOLE[pin][0]
    pts = [(ENDX[nn], LEVEL[nn]), (XV[nn], LEVEL[nn]), (XV[nn], lane_u)]
    if gapx is None:
        pts += [(hx, lane_u), (hx, hu)]
    else:
        pts += [(gapx, lane_u), (gapx, hu - 1.27), (hx, hu)]
    track(nn, pts, layer=B)

# --- analog nets on F.Cu (two lanes; A and D on the upper, B and C on the lower)
ANA = {"MUX_A": ("PA2", 39.0, None), "MUX_B": ("PA3", 38.2, xj(8) + 1.27),
       "MUX_C": ("PA6", 38.2, None), "MUX_D": ("PA7", 39.0, xj(6) + 1.27)}
for k, L in enumerate("ABCD"):
    nn = f"MUX_{L}"
    pin, lane_u, gapx = ANA[nn]
    hx, hu = HOLE[pin][0]
    tx, tu = pp(f"TP{1 + k}", 1)
    pts = [(tx, tu), (tx, lane_u)]
    if gapx is None:
        pts += [(hx, lane_u), (hx, hu)]
    else:
        pts += [(gapx, lane_u), (gapx, hu - 1.27), (hx, hu)]
    track(nn, pts)

# --- SPI / latch / OE feeders
hx, hu = HOLE["PB3"][0]
track("SPI_SCK", [(hx, hu), (hx, UC[3] + 1.905), (LANE["SPI_SCK"], UC[3] + 1.905)], layer=B)
hx, hu = HOLE["PB7"][0]
track("DRV_RCLK", [(hx, hu), (hx, UC[3] + 0.635)])
via("DRV_RCLK", hx, UC[3] + 0.635)
track("DRV_RCLK", [(hx, UC[3] + 0.635), (LANE["DRV_RCLK"], UC[3] + 0.635)], layer=B)
hx, hu = HOLE["PB9"][0]
track("DRV_OE", [(hx, hu), (hx, UC[3] - 0.635), (hx, 57.6), (hx - 1.16, 57.6)])
via("DRV_OE", hx, UC[3] - 0.635)
track("DRV_OE", [(hx, UC[3] - 0.635), (LANE["DRV_OE"], UC[3] - 0.635)], layer=B)
two_pin(R_LIB, R_HS, "R69", "10k", (hx - 1.16, 57.6), (hx - 2.985, 57.6), "DRV_OE", "+3V3",
        note="OE pull-up: drive outputs off until firmware enables them")
track("+3V3", [(hx - 2.985, 57.6), (hx - 4.2, 57.6)], 0.3)
via("+3V3", hx - 4.2, 57.6)
text("R69", hx - 2.1, 56.2, 0.7)
hx, hu = HOLE["PB5"][0]
track("SPI_MOSI", [(hx, hu), (hx, 56.0)])
via("SPI_MOSI", hx, 56.0)
track("SPI_MOSI", [(hx, 56.0), (LANE["SPI_MOSI"], 56.0), (LANE["SPI_MOSI"], UC[0] - 1.905)], layer=B)

# --- bulk cap, power test points
two_pin(C_LIB, "C_0805_2012Metric_Pad1.18x1.45mm_HandSolder", "C13", "10u", (81.2, 43.54), (81.2, 41.465),
        "+3V3", "GND", show_ref=False, note="bulk cap on the 3.3 V rail")
track("+3V3", [HOLE["3V3"][1], (81.2, 43.54)], 0.4)
track("+3V3", [(81.2, 43.54), (82.9, 43.54)], 0.4)
via("+3V3", 82.9, 43.54)
track("GND", [(81.2, 41.465), (82.9, 41.465)], 0.4)
via("GND", 82.9, 41.465)
text("C13", 81.2, 45.6, 0.7)
# kept clear of the USB-C plug, which leaves the dev board at u ~ 47..60
for ref, nn, u, lu in (("TP6", "GND", 62.5, 60.2), ("TP7", "+3V3", 45.0, 47.3)):
    tp = custom_fp(ref, f"TP {nn}", 88.5, u, "1.0 mm hole for a wire loop", "TestPoint_THT_D2.0_Drill1.0")
    add_pad(tp, 1, 88.5, u, 2.0, 2.0, nn, drill=1.0, round_=True)
    text(nn.replace("+", ""), 88.5, lu, 0.9)

# ================================================================ mechanics, silk, zones
for i, (x, u) in enumerate(((4.5, 5.0), (38.0, 49.0), (94.0, 44.0), (94.0, 64.5))):
    place("MountingHole", "MountingHole_3.2mm_M3", f"H{i + 1}", "M3", x, u, 0, {}, show_ref=False)

e = pcbnew.PCB_SHAPE(board)
e.SetShape(pcbnew.SHAPE_T_RECT)
e.SetStart(pt(0, 0))
e.SetEnd(pt(W, H))
e.SetLayer(pcbnew.Edge_Cuts)
e.SetWidth(FromMM(0.1))
board.Add(e)

text("touchy reader", 39.0, 55.4, 1.2)
text("rev 1  2026-11", 39.0, 53.4, 0.9)
text("32 drive x 64 sense", 39.0, 44.5, 0.8)


def zone(nn, layer, clearance=0.25):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net(nn))
    o = z.Outline()
    o.NewOutline()
    for x, u in ((0, 0), (W, 0), (W, H), (0, H)):
        o.Append(pt(x, u).x, pt(x, u).y)
    z.SetLocalClearance(FromMM(clearance))
    z.SetMinThickness(FromMM(0.2))
    z.SetThermalReliefGap(FromMM(0.25))
    z.SetThermalReliefSpokeWidth(FromMM(0.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetZoneName(f"{nn}_{board.GetLayerName(layer)}")
    board.Add(z)


zone("GND", pcbnew.In1_Cu)
zone("+3V3", pcbnew.In2_Cu)
zone("GND", F)
zone("GND", B)

ds = board.GetDesignSettings()
ds.m_MinClearance = FromMM(0.15)
ds.m_TrackMinWidth = FromMM(0.15)
ds.m_ViasMinSize = FromMM(0.5)
ds.m_MinThroughDrill = FromMM(0.3)
ds.m_ViasMinAnnularWidth = FromMM(0.13)
ds.m_HoleClearance = FromMM(0.2)
ds.m_HoleToHoleMin = FromMM(0.25)
ds.m_CopperEdgeClearance = FromMM(0.3)
ds.SetBoardThickness(FromMM(1.6))
nc = ds.m_NetSettings.GetDefaultNetclass()
nc.SetClearance(FromMM(0.15))
nc.SetTrackWidth(FromMM(0.2))
nc.SetViaDiameter(FromMM(0.6))
nc.SetViaDrill(FromMM(0.3))

pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.BuildConnectivity()
pcbnew.SaveBoard(OUT, board)

# ---------------------------------------------------------------- side outputs
with open(os.path.join(HERE, "netlist.json"), "w") as f:
    json.dump({k: sorted(v) for k, v in sorted(NETLIST.items())}, f, indent=1)
with open(os.path.join(HERE, "bom_raw.json"), "w") as f:
    json.dump(BOM, f, indent=1)
print("saved", OUT, "nets", len(NETLIST), "parts", len(BOM))
