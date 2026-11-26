"""Outline, header grid and module position of the hand-wired forearm board (Proposed).

Frame, mm: x across the arm (0 = the board's centre line), y along the arm, 0 = the edge toward the wrist, so the board is y < 0
and "down the arm" is -y. Top face = away from the arm. Nothing here comes from the glove model: wires can bend any way,
so the header positions are set by the board alone.
"""
CX = 0.0
HALF_W = 30.0
X0, X1, Y1, Y0 = -HALF_W, HALF_W, 0.0, -126.4          # Y1: the edge toward the wrist. Y0: toward the elbow
OUTLINE = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
MODEL = None
def mx(p): return (2 * CX - p[0], p[1])
def mv(v): return (-v[0], v[1])

# ---- seven identical 2 x 20 headers, 2.54 mm, long axis across the arm
PITCH = 2.54
NCOL, NHDR = 20, 7
ROW_PITCH = 10.16              # header to header. A shrouded (box) header is about 8.9 mm wide [est: typical drawing, no part chosen]
YA0 = -10.5                    # row a (odd pins) of the first header. Leaves room for a screw head and washer above a box header [calc]
def col_x(c): return -PITCH * (NCOL - 1) / 2 + PITCH * c
def row_y(k, r): return YA0 - ROW_PITCH * k - PITCH * r          # r = 0: row a (odd pins, toward the wrist), 1: row b
HDR_PAD, HDR_DRILL = 1.6, 1.0  # 0.64 mm square pins or a soldered wire

# ---- mounting holes (M3), in the four corners
HOLE_D = 3.2
HOLES = [(-26.5, -3.5), (26.5, -3.5), (-26.5, -121.5), (26.5, -121.5)]

# ---- STM32 module (top face, on sockets), USB-C toward the elbow
MCU_XC = CX
MCU_Y0 = -117.94               # header column j = 0 (the USB end)
MCU_ROW_DX = (-12.7, -10.16, 10.16, 12.7)            # A outer, A inner, B inner, B outer
MCU_BODY = (MCU_XC - 14.07, MCU_Y0 - 6.97, MCU_XC + 14.07, MCU_Y0 + 27.94 + 1.37)
