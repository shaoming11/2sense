"""Placement for the forearm board: frames of every part (see geom.py and sym.py for the frame).

All positions are Proposed. Socket positions come from sym.py (glove model, [calc] from [est] inputs).
Sockets: R1..R4 finger rows down the arm, PA palm, TL TR thumb (a hand uses the one on its thumb side).
"""
import math, os
from geom import *

PADS = ("R1", "R2", "R3", "R4", "PA", "TL", "TR")
TWIN = {}; TWIN_GROUP = {}; TWIN_MUX = {}                      # nothing is routed as a mirror image on this board


def drive_frame(name):
    s = sym.SOCKETS[name]; u = unit(s["dir"]); return Frame(sub(s["tip"], mul(u, 0.4)), u)     # pad row centre: the tail tip stops 0.4 mm short of it

DRV = {p: drive_frame(p) for p in PADS}

# Sense sockets, underside. Local y of the sense pad row in its drive socket's frame (same direction: mouth toward the tail).
SENSE_AT = {"R1": -3.9, "R2": -3.9, "R3": -3.9, "R4": -3.4, "PA": -2.5, "TL": -2.9, "TR": -2.9}
SNS = {p: DRV[p].shifted(0, SENSE_AT[p]) for p in PADS}
SENSE_PINS = {p: 16 if p == "PA" else 8 for p in PADS}
FAN = {p: (1.0, 1.4) for p in PADS}                            # sense lines leave their socket spread by this factor, over this length
FAN["TL"] = FAN["TR"] = (1.6, 2.0)
FAN_SHIFT = {}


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
# Top face: the 32 lines pass straight through the pads of R1, R2, R3, R4 and PA, one socket to the next, and from R1 on to TL.
# Rows of vias under PA, TL and TR and beside the driver chips are joined by lanes on the two inner layers: see HOPS.
VIA_Y = (2.0, 2.6)                       # local y of the two staggered via rows under a drive socket body
VIA_SOCKETS = ("PA", "TL", "TR")
CHIPROW = Frame((CX - 4.0, sym.MCU_Y0 + 14.0), (-1, 0))        # the driver chips' own via row, under the module; lanes on its west side
CHIP_X = [-10.85 + 0.7 * k for k in range(32)]
CHIP_AT = [(-8.4 + 5.6 * k, -6.2) for k in range(4)]      # local (x, y) of the four 74HC595, on the row's -y (east) side
LANE = 0.32                              # pitch of the lanes
LANE0 = 0.5                              # nearest lane to its via row, centre to centre
HOPS = (dict(a="PA", sa=-1, ea=-1, b="chips", sb=+1, eb=+1, mids=[], lane=0.30),      # from behind the palm socket down beside the chips
        dict(a="PA", sa=+1, ea=-1, b="TR", sb=-1, eb=+1, mids=[((-20.2, -60.0), (0, 1))]),   # from in front of the palm socket, up the left side under the socket ends, to behind TR
        dict(a="TR", sa=+1, ea=+1, b="TL", sb=+1, eb=-1, mids=[]))                    # a V between the two thumb sockets
ROOT_ROW = "PA"
COLUMN = ("R1", "R2", "R3", "R4", "PA")                        # joined pad to pad by top-face ribbons, in this order down the arm
THUMB_RIBBON = ()
RIBBON_ROW = {"R1": "PA", "R2": "PA", "R3": "PA", "R4": "PA", "PA": "PA", "TL": "TL", "TR": "TR"}   # whose net order a socket follows
SAME_ORDER = {}

# ---- STM32 module socket: WeAct STM32G431CBU6 2x12 board, USB-C toward the elbow.
# Pin tables are rev 1's, which were checked against WeAct's own picture on 2026-11-23. Rows A are on the -x side.
A_OUT = ["3V3", "GND", "PB11", "VREF+", "PB1", "PC4", "PA6", "PA4", "PA2", "PA0", "PC15", "PC13"]
A_IN = ["3V3", "GND", "PB10", "PB2", "PB0", "PA7", "PA5", "PA3", "PA1", "NRST", "PC14", "VBAT"]
B_IN = ["5V", "GND", "PB13", "PB15", "PA8", "PA10", "PA12", "PC10", "PB3", "PB5", "PB7", "PB9"]
B_OUT = ["5V", "GND", "PB12", "PB14", "PC6", "PA9", "PA11", "PA15", "PC11", "PB4", "PB6", "PB8"]
MCU_BODY = sym.MCU_BODY
MCU_ROWX = [sym.MCU_XC + d for d in sym.MCU_ROW_DX]
# ADC inputs [src: stm32duino PeripheralPins.c for G431C(6-8-B)U, PinMap_ADC]: PA2 ADC1_IN3, PA6 ADC2_IN3, PB14 ADC1_IN5, PB15 ADC2_IN15.
# Two muxes on each ADC, so two can be converted at the same instant.
PINMAP = {"PA2": "MUX_A", "PA6": "MUX_B", "PB14": "MUX_C", "PB15": "MUX_D",
          "PA0": "MUX_S0", "PA1": "MUX_S1", "PA4": "MUX_S2", "PA5": "MUX_S3",
          "PB3": "SPI_SCK", "PB5": "SPI_MOSI", "PB7": "DRV_RCLK", "PB9": "DRV_OE", "3V3": "+3V3", "GND": "GND"}
def mcu_holes():
    out = []
    for names, x in zip((A_OUT, A_IN, B_IN, B_OUT), MCU_ROWX):
        for j, nm in enumerate(names): out.append((nm, (x, sym.MCU_Y0 + 2.54 * j)))
    return out

# ---- muxes (underside), two each side of the socket column. Each reads two groups of eight sense lines, one per side of the chip.
# Which mux channel a pad contact lands on is free: firmware reads it from pinmap.json.
GROUPS = {"R1": ("R1", range(8)), "R2": ("R2", range(8)), "R3": ("R3", range(8)), "R4": ("R4", range(8)),
          "PA_lo": ("PA", range(0, 8)), "PA_hi": ("PA", range(8, 16)), "TL": ("TL", range(8)), "TR": ("TR", range(8))}
def _f(name, default): return tuple(float(v) for v in os.environ.get(name, default).split(","))
LX, RX = -28.0, 2 * CX + 28.0             # x of the left and right mux columns
CL, CR = -22.3, 2 * CX + 22.3             # x of the pulldown combs beside them (left: its ground vias stay west of the inner-layer bus)
MUX = {"A": dict(groups=("R3", "PA_lo"), at=(LX, -76.5), axis=(1, 0)),
       "B": dict(groups=("TR", "R1"), at=(LX, -45.5), axis=(1, 0)),
       "C": dict(groups=("R4", "PA_hi"), at=(RX, -76.5), axis=(1, 0)),
       "D": dict(groups=("TL", "R2"), at=(RX, -45.5), axis=(1, 0))}
# Pulldown combs: eight 0402 resistors side by side; each sense line passes between two resistors and touches its own.
# frame: origin = centre, +y = the direction the lines travel through the comb.
COMB_PITCH = 1.10
COMB = {"R1": Frame((CL, -54.2), (-1, 0)), "R3": Frame((CL, -66.5), (-1, 0)),
        "R2": Frame((CR, -57.0), (1, 0)), "R4": Frame((CR, -66.2), (1, 0)),
        "PA_lo": Frame((LX, -83.4), (0, 1)), "PA_hi": Frame((RX, -83.4), (0, 1)),
        "TL": Frame(SNS["TL"].g(0, -5.6), mul(SNS["TL"].u, -1)), "TR": Frame(SNS["TR"].g(0, -5.6), mul(SNS["TR"].u, -1))}

FLIP = set(x for x in os.environ.get("FLIP", "R4_res,PA_lo_res,PA_hi_res").split(",") if x)     # groups whose lines meet their resistors in the other order
CAP_AT_END = ()
PLANE_STRAPS = (); STRAP_W = 0.5
PALM_XT = PALM_YG = PALM_PITCH = PALM_GAP = 0.0; MUXA_AT = (0.0, 0.0)      # (the hand board's palm corners do not exist here)

# The palm's sense lines stay out from under the module (driver chips, SPI) and from between its header pins: they pass above the header rows.
_UNDER_MODULE = (sym.MCU_BODY[0] + 0.3, sym.Y0, sym.MCU_BODY[2] - 0.3, sym.MCU_Y0 + 27.94 + 1.1)
KEEPOUT = {"PA_lo": [_UNDER_MODULE], "PA_hi": [_UNDER_MODULE]}
