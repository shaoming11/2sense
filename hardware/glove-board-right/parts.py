"""Placement for the glove board: frames of every part, in the back-of-hand frame (see geom.py).

All positions are Proposed and come from the glove model (hardware/glove-model), which is [calc] from [est] inputs.
"""
import math
from geom import *

S = {(s["pad"], s["kind"]): s for s in MODEL["sockets"]}
DIGITS = ("thumb", "index", "middle", "ring", "little")
PADS = ("palm",) + DIGITS


def drive_frame(pad):
    s = S[(pad, "drive")]; u = unit(s["dir"]); P = sub(s["tip"], mul(u, 0.4))     # pad row centre: the tail tip stops 0.4 mm short of it
    if pad == "palm": P = (P[0] - 1.5, P[1])        # 1.5 mm toward the thumb
    if pad == "little": P = add(P, mul(u, 0.6))     # 0.6 mm toward the knuckle: room behind it for its sense lines
    return Frame(P, u)

DRV = {p: drive_frame(p) for p in PADS}

# Sense sockets, underside. Local y of the sense pad row in its drive socket's frame (same direction: mouth toward the tail).
SENSE_AT = {"palm": -2.5, "thumb": -3.5, "index": -3.9, "middle": 1.0, "ring": -3.9, "little": -3.1}
SNS = {p: DRV[p].shifted(0, SENSE_AT[p]) for p in PADS}
SENSE_PINS = {"palm": 16, "thumb": 8, "index": 8, "middle": 8, "ring": 8, "little": 8}


# ---- THD0515-nnCL-SN land pattern, local frame: pads on y = 0, cable enters from +y.
# [src: THD drawing "THD0515-xxCL-xx" rev X2 for offsets; pad sizes as on the original FlexiTac board's 32 pin pattern]
def ffc_pads(n): return [(-0.25 * (n - 1) + 0.5 * i, 0.0) for i in range(n)]
FFC_SIG = (0.3, 1.2)
def ffc_mp(n): return [(-(0.25 * (n - 1) + 2.15), 2.7), (0.25 * (n - 1) + 2.15, 2.7)]
FFC_MP = (1.5, 1.8)
def ffc_body(n): return (0.25 * n + 2.05, -0.75, 4.5)          # half width, y0, y1 [src: drawing A = 0.5 n + 4.1; depth about 5]
FFC_HEIGHT = 1.5                                                # [src: drawing]
def tail_half(n): return 0.25 * (n + 1)


# ---- drive wiring. 32 drive nets DRV0..DRV31, one set of four 74HC595 (underside, under the MCU module).
# Top face: two ribbons of 32 traces that pass straight through the socket pads: index - thumb and middle - ring.
# Five rows of vias (under the palm, index, ring and little sockets, and beside the driver chips) are joined by traces on the two inner layers.
VIA_Y = (2.0, 2.6)                       # local y of the two staggered via rows under a drive socket body
VIA_SOCKETS = ("palm", "index", "ring", "little")
CHIPROW = Frame((30.2, 14.0), (1, 0))    # the driver chips' own via row (runs along y at x = 30.2), one via every 0.7 mm
CHIP_X = [-10.85 + 0.7 * k for k in range(32)]
CHIP_AT = [(-8.4 + 5.6 * k, -6.2) for k in range(4)]      # local (x, y) of the four 74HC595, on the row's -y (west) side
LANE = 0.32                              # pitch of the inner-layer lanes
LANE0 = 0.5                              # nearest lane to its via row, centre to centre
# Inner-layer joins. Each: from row, its side (+1: local +y) and the end the lanes leave by (+1: local +x), to row, side, end entered,
# and any lines in between as (point, direction) for the lane nearest the first row.
HOPS = (dict(a="index", sa=+1, ea=-1, b="palm", sb=-1, eb=-1, mids=[]),
        dict(a="index", sa=-1, ea=+1, b="ring", sb=+1, eb=-1, mids=[((-9.4, 44.3), (0, 1))]),
        dict(a="ring", sa=-1, ea=+1, b="little", sb=+1, eb=-1, mids=[((12.2, 47.2), (0, -1))]),
        dict(a="little", sa=-1, ea=+1, b="chips", sb=+1, eb=-1, mids=[]))

# ---- MCU module socket: WeAct STM32G431CBU6 2x12 board, same orientation as on the rev 1 reader board (USB-C toward +x),
# moved, not turned or mirrored. Pin tables are rev 1's, which were checked against WeAct's own picture on 2026-11-23.
MCU_X0 = 18.31            # header column j = 0 (USB end)
MCU_ROWS = (3.37, 5.91, 26.23, 28.77)      # A outer, A inner, B inner, B outer
A_OUT = ["3V3", "GND", "PB11", "VREF+", "PB1", "PC4", "PA6", "PA4", "PA2", "PA0", "PC15", "PC13"]
A_IN = ["3V3", "GND", "PB10", "PB2", "PB0", "PA7", "PA5", "PA3", "PA1", "NRST", "PC14", "VBAT"]
B_IN = ["5V", "GND", "PB13", "PB15", "PA8", "PA10", "PA12", "PC10", "PB3", "PB5", "PB7", "PB9"]
B_OUT = ["5V", "GND", "PB12", "PB14", "PC6", "PA9", "PA11", "PA15", "PC11", "PB4", "PB6", "PB8"]
MCU_BODY = (MCU_X0 - 27.94 - 1.37, MCU_ROWS[0] - 1.37, MCU_X0 + 6.97, MCU_ROWS[3] + 1.37)
PINMAP = {"PA2": "MUX_A", "PA3": "MUX_B", "PA6": "MUX_C", "PA7": "MUX_D", "PA0": "MUX_S0", "PA1": "MUX_S1", "PA4": "MUX_S2", "PA5": "MUX_S3",
          "PB3": "SPI_SCK", "PB5": "SPI_MOSI", "PB7": "DRV_RCLK", "PB9": "DRV_OE", "3V3": "+3V3", "GND": "GND"}
def mcu_holes():
    out = []
    for names, y in zip((A_OUT, A_IN, B_IN, B_OUT), MCU_ROWS):
        for j, nm in enumerate(names): out.append((nm, (MCU_X0 - 2.54 * j, y)))
    return out

# ---- muxes (underside). Each reads up to two groups of eight sense lines, one group per side of the chip.
# Which mux channel a pad contact lands on is free: firmware reads it from pinmap.json.
GROUPS = {"palm_lo": ("palm", range(0, 8)), "palm_hi": ("palm", range(8, 16)), "thumb": ("thumb", range(8)), "index": ("index", range(8)),
          "middle": ("middle", range(8)), "ring": ("ring", range(8)), "little": ("little", range(8))}
import os
MUXA_AT = tuple(float(v) for v in os.environ.get("MUXA", "-14.4,48.3").split(","))
MUX = {"A": dict(groups=("palm_lo", "palm_hi"), at=MUXA_AT, axis=(0, 1)),
       "B": dict(groups=("index", "thumb"), at=(-16.5, 21.0), axis=(1, 0)),
       "C": dict(groups=("middle", "ring"), at=(-4.0, 13.6), axis=(0, 1)),
       "D": dict(groups=("little",), at=(10.5, 11.6), axis=(1, 0))}
# Pulldown combs: eight 0402 resistors side by side; each sense line passes between two resistors and touches its own.
# frame: origin = centre, +y = the direction the lines travel through the comb.
COMB_PITCH = 1.14
COMB = {"palm_lo": Frame((-22.9, 54.5), (1, 0)), "palm_hi": Frame((-24.4, 63.8), (1, 0)),
        "index": Frame((-16.5, 29.0), (0, -1)), "thumb": Frame(DRV["thumb"].g(0, -10.6), mul(DRV["thumb"].u, -1)),
        "middle": Frame((-6.2, 36.2), (0, -1)), "ring": Frame((3.6, 35.4), (0, -1)), "little": Frame((10.5, 19.4), (0, -1))}

# Groups whose eight lines meet their mux pins in the opposite order to the nearest-pin guess (found by routing).
FLIP = {"palm_hi"}

KEEPOUT = {}
