"""Placement for the two-handed glove board: frames of every part, in the back-of-hand frame (see geom.py and sym.py).

All positions are Proposed. Socket positions come from sym.py (glove model, [calc] from [est] inputs).
Sockets: PL PR palm (left, right corner), S1..S4 finger slots (left to right), TL TR thumb. A hand uses the palm and thumb
pair on its thumb side: right hand PL and TL, left hand PR and TR.
The left side cluster (PL, S1, TL with muxes A and B) and the right one (PR, S4, TR with muxes E and D) are mirror images.
"""
import math, os
from geom import *

PADS = ("PL", "PR", "S1", "S2", "S3", "S4", "TL", "TR")
TWIN = {"PL": "PR", "S1": "S4", "TL": "TR"}                    # left-cluster socket -> its mirror image


def drive_frame(name):
    s = sym.SOCKETS[name]; u = unit(s["dir"]); return Frame(sub(s["tip"], mul(u, 0.4)), u)     # pad row centre: the tail tip stops 0.4 mm short of it

DRV = {p: drive_frame(p) for p in PADS}

# Sense sockets, underside. Local y of the sense pad row in its drive socket's frame (same direction: mouth toward the tail).
SENSE_AT = {"PL": -2.5, "PR": -2.5, "S1": -3.9, "S4": -3.9, "S2": 0.0, "S3": -2.9, "TL": -2.9, "TR": -2.9}
SNS = {p: DRV[p].shifted(0, SENSE_AT[p]) for p in PADS}
SENSE_PINS = {"PL": 16, "PR": 16, "S1": 8, "S2": 8, "S3": 8, "S4": 8, "TL": 8, "TR": 8}
FAN = {p: (1.6, 2.6) for p in PADS}                            # sense lines leave their socket spread by this factor, over this length
FAN["TL"] = FAN["TR"] = FAN["S3"] = (1.6, 2.0)
FAN_SHIFT = {}                                        # the fan ends are moved sideways by this much (toward the comb)


# ---- THD0515-nnCL-SN land pattern, local frame: pads on y = 0, cable enters from +y.
# [src: THD drawing "THD0515-xxCL-xx" rev X2 for offsets; pad sizes as on the original FlexiTac board's 32 pin pattern]
def ffc_pads(n): return [(-0.25 * (n - 1) + 0.5 * i, 0.0) for i in range(n)]
FFC_SIG = (0.3, 1.2)
def ffc_mp(n): return [(-(0.25 * (n - 1) + 2.15), 2.7), (0.25 * (n - 1) + 2.15, 2.7)]
FFC_MP = (1.5, 1.8)
def ffc_body(n): return (0.25 * n + 2.05, -0.75, 4.5)          # half width, y0, y1 [src: drawing A = 0.5 n + 4.1; depth about 5]
FFC_HEIGHT = 1.5                                                # [src: drawing]
def tail_half(n): return 0.25 * (n + 1)


# ---- drive wiring. 32 drive nets DRV0..DRV31, one set of four 74HC595 (underside, under the STM32 module).
# Top face: one ribbon of 32 traces that passes straight through the socket pads: S2 - S3.
# Eight rows of vias (under PL, PR, S1, S3, S4, TL and TR, and beside the driver chips) are joined by lanes: see HOPS.
VIA_Y = (2.0, 2.6)                       # local y of the two staggered via rows under a drive socket body
VIA_SOCKETS = ("PL", "PR", "S1", "S3", "S4", "TL", "TR")
CHIPROW = Frame((-8.3, 17.45), (-1, 0))  # the driver chips' own via row (runs along y at x = -7.8), one via every 0.7 mm; lanes on its west side
CHIP_X = [-10.85 + 0.7 * k for k in range(32)]
CHIP_AT = [(-8.4 + 5.6 * k, -6.2) for k in range(4)]      # local (x, y) of the four 74HC595, on the row's -y (east) side
LANE = 0.32                              # pitch of the lanes
LANE0 = 0.5                              # nearest lane to its via row, centre to centre
# Joins between via rows: 32 lanes, 16 on each layer of a pair. "I": the two inner layers. "FB": top face and underside
# (used along the left and right board edges, where nothing else is).
# Each: from row, its side (+1: local +y) and the end the lanes leave by (+1: local +x), to row, side, end entered,
# and any lines in between as (point, direction) for the lane nearest the first row. la / lb: first lane's distance from row a / b.
EDGE_X = -39.5
HOPS = (dict(a="S1", sa=+1, ea=-1, b="PL", sb=-1, eb=-1, mids=[], lane=0.30),
        dict(a="S1", sa=+1, ea=-1, b="TL", sb=+1, eb=-1, mids=[((EDGE_X, 30.0), (0, -1))], layers="FB", la=1.25, lb=1.25, lane=0.30),
        dict(a="S1", sa=-1, ea=+1, b="S3", sb=+1, eb=-1, mids=[((-10.1, 44.3), (0, 1))]),
        dict(a="S3", sa=-1, ea=+1, b="S4", sb=+1, eb=-1, mids=[((12.6, 49.0), (0, -1))]),
        dict(a="S4", sa=-1, ea=+1, b="PR", sb=-1, eb=+1, mids=[], lane=0.30),
        dict(a="S4", sa=+1, ea=+1, b="TR", sb=+1, eb=+1, mids=[(mx((EDGE_X, 30.0)), (0, -1))], layers="FB", la=1.25, lb=1.25, lane=0.30, par=1),
        # drivers: from the mouth side of TL, down the left edge, along the bottom edge, up beside the chips
        dict(a="TL", sa=+1, ea=-1, b="chips", sb=+1, eb=-1, mids=[((EDGE_X, 10.0), (0, -1)), ((-30.0, 5.95), (1, 0))], lane=0.30))
ROOT_ROW = "S1"
RIBBON_ROW = {"PL": "PL", "PR": "PR", "S1": "S1", "TL": "TL", "S2": "S3", "S3": "S3", "S4": "S4", "TR": "TR"}   # whose net order a socket follows

# ---- STM32 module socket: WeAct STM32G431CBU6 2x12 board, turned a quarter turn from the rev 1 reader board: USB-C toward the wrist.
# Pin tables are rev 1's, which were checked against WeAct's own picture on 2026-11-23. Rows A are on the -x side.
A_OUT = ["3V3", "GND", "PB11", "VREF+", "PB1", "PC4", "PA6", "PA4", "PA2", "PA0", "PC15", "PC13"]
A_IN = ["3V3", "GND", "PB10", "PB2", "PB0", "PA7", "PA5", "PA3", "PA1", "NRST", "PC14", "VBAT"]
B_IN = ["5V", "GND", "PB13", "PB15", "PA8", "PA10", "PA12", "PC10", "PB3", "PB5", "PB7", "PB9"]
B_OUT = ["5V", "GND", "PB12", "PB14", "PC6", "PA9", "PA11", "PA15", "PC11", "PB4", "PB6", "PB8"]
MCU_BODY = sym.MCU_BODY
MCU_ROWX = [sym.MCU_XC + d for d in sym.MCU_ROW_DX]
# ADC inputs [src: stm32duino PeripheralPins.c for G431C(6-8-B)U, PinMap_ADC, read 2026-11-24]:
# PA2 ADC1_IN3, PA3 ADC1_IN4, PA6 ADC2_IN3, PB15 ADC2_IN15, PB14 ADC1_IN5. Muxes A and E (the two palm sockets) are never both in use.
PINMAP = {"PA2": "MUX_A", "PA3": "MUX_B", "PA6": "MUX_C", "PB15": "MUX_D", "PB14": "MUX_E",
          "PA0": "MUX_S0", "PA1": "MUX_S1", "PA4": "MUX_S2", "PA5": "MUX_S3",
          "PB3": "SPI_SCK", "PB5": "SPI_MOSI", "PB7": "DRV_RCLK", "PB9": "DRV_OE", "3V3": "+3V3", "GND": "GND"}
def mcu_holes():
    out = []
    for names, x in zip((A_OUT, A_IN, B_IN, B_OUT), MCU_ROWX):
        for j, nm in enumerate(names): out.append((nm, (x, sym.MCU_Y0 + 2.54 * j)))
    return out

# ---- muxes (underside). Each reads two groups of eight sense lines, one group per side of the chip.
# Which mux channel a pad contact lands on is free: firmware reads it from pinmap.json.
GROUPS = {"PL_lo": ("PL", range(0, 8)), "PL_hi": ("PL", range(8, 16)), "PR_lo": ("PR", range(0, 8)), "PR_hi": ("PR", range(8, 16)),
          "S1": ("S1", range(8)), "S2": ("S2", range(8)), "S3": ("S3", range(8)), "S4": ("S4", range(8)), "TL": ("TL", range(8)), "TR": ("TR", range(8))}
TWIN_GROUP = {"PL_lo": "PR_hi", "PL_hi": "PR_lo", "S1": "S4", "TL": "TR"}      # contact i of a socket mirrors to contact n - 1 - i of its twin
TWIN_MUX = {"A": "E", "B": "D"}
def _f(name, default): return tuple(float(v) for v in os.environ.get(name, default).split(","))
# The palm corner (top face): the 16 palm lines come up through a column of vias ("taps") at x = PALM_XT, 8 below and 8 above a gap
# centred on y = PALM_YG. West of the taps: the mux. East of each tap: its pulldown, then a ground bar. The mux's eight other pins
# leave through the gap. All of it is drawn by plan.py as fixed geometry and mirrored for the other corner.
PALM_XT, PALM_YG, PALM_PITCH, PALM_GAP = -25.5, 58.1, 0.95, 1.7
MUXA_AT, MUXB_AT, MUXC_AT = (-32.8, PALM_YG - 0.8), _f("MUXB", "-21.9,22.7"), _f("MUXC", "-2.2,33.0")
MUX = {"A": dict(groups=("PL_lo", "PL_hi"), at=MUXA_AT, axis=(1, 0), face="F"),      # top face: the underside there is full. Inputs on its east two thirds
       "B": dict(groups=("S1", "TL"), at=MUXB_AT, axis=(1, 0)),
       "C": dict(groups=("S2", "S3"), at=MUXC_AT, axis=(0, 1))}
for _L, _R in TWIN_MUX.items():
    MUX[_R] = dict(groups=tuple(TWIN_GROUP[g] for g in MUX[_L]["groups"]), at=mx(MUX[_L]["at"]), axis=mv(MUX[_L]["axis"]), face=MUX[_L].get("face", "B"))
# Pulldown combs: eight 0402 resistors side by side; each sense line passes between two resistors and touches its own.
# frame: origin = centre, +y = the direction the lines travel through the comb.
COMB_PITCH = 1.10
COMB = {"S1": Frame(_f("CS1", "-24.5,30.9"), (0, -1)), "TL": Frame(SNS["TL"].g(0, -5.6), mul(SNS["TL"].u, -1)),
        "S2": Frame(_f("CS2", "-14.4,49.6"), (0, -1), flip=True), "S3": Frame(_f("CS3", "3.4,41.0"), (0, -1))}
for _g, _t in TWIN_GROUP.items():
    if _g in COMB: COMB[_t] = COMB[_g].mirrored()

# Groups whose eight lines meet their mux pins in the opposite order to the nearest-pin guess (found by routing).
FLIP = set(x for x in os.environ.get("FLIP", "").split(",") if x)

CAP_AT_END = ()                          # muxes whose supply capacitor sits beyond the chip end instead of beside pin 24

# The drive lanes and via rows form walls across both inner planes. Two regions would hang on slivers: everything above the
# S1 - S3 - S4 lanes (palm corners, S2), and the lower left zone (which holds the module's 3.3 V pins) behind the lanes along
# the bottom edge. Each plane gets a 0.5 mm strap on the top face across each wall, with a via at each end.
STRAP_W = 0.5
PLANE_STRAPS = (("GND", [(-14.4, 45.4), (-14.4, 39.5), (-12.4, 37.5), (-12.4, 35.2)]),
                ("+3V3", [(-13.4, 45.4), (-13.4, 39.9), (-11.4, 37.9), (-11.4, 35.2)]),
                ("+3V3", [(-19.5, 7.0), (-19.5, 4.0), (-8.6, 4.0), (-7.2, 2.6)]),
                ("GND", [(-20.5, 7.0), (-20.5, 3.1), (-8.9, 3.1), (-8.0, 2.2)]))

KEEPOUT = {}
