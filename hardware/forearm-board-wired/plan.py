#!/usr/bin/env python3
"""Plan the hand-wired forearm board: every pad, track and via, in plain Python. Writes plan.json, which gen_board.py turns into a KiCad board.

Usage: python3 plan.py [picture.png]

Same circuit as hardware/forearm-board (four 74HC595 drive 32 lines, four 74HC4067 read the sense lines, one pulldown per sense
line). The flat-cable sockets are replaced by seven identical 2 x 20 rows of 2.54 mm holes, J1 (wrist end) to J7:
  pins 1-4 and 37-40: eight sense lines of that header;  pins 5-36: the 32 drive lines D1..D32, the same on every header.
Almost everything is drawn at fixed positions; only the few control nets are found by the grid router. Nothing here is measured.
"""
import json, sys, time
from geom import *
import sym
from sym import col_x, row_y, NCOL, NHDR

T0 = time.time()
grid = Grid()
PADS_OUT = []        # dict(ref, num, net, at, u (long axis), size (short, long), face, kind)
PARTS = []           # dict(ref, value, lib, name, at, face, pads={num: at})
TRACKS = []          # (net, layer, a, b, width)
VIAS = []            # (net, at)
SILK = []            # dict(text, at, size, face)
LOG = []
FAILED = []
LAYERS = {"F": F, "B": B}


def log(*a):
    s = " ".join(str(x) for x in a); LOG.append(s); print(s, flush=True)


def pad(ref, num, net, at, u, size, face, kind="smd", value="", drill=1.0):
    """size = (across, along u). face: "F", "B" or "TH" (through hole, round, size[0] = diameter)."""
    PADS_OUT.append(dict(ref=ref, num=str(num), net=net or "", at=at, u=u, size=size, face=face, kind=kind, value=value, drill=drill))
    layers = (F, I1, I2, B) if face == "TH" else (LAYERS[face],)
    shape = ("disc", at, size[0] / 2) if face == "TH" else ("box", Frame(at, u), size[0] / 2, size[1] / 2)
    grid.stamp(shape, layers, net or None)


def track(net, layer, pts, w=TRACE):
    for a, b in zip(pts, pts[1:]):
        if norm(sub(a, b)) < 1e-6: continue
        TRACKS.append((net, layer, a, b, w)); grid.stamp(("seg", a, b, w / 2), (layer,), net)


def via(net, p):
    if any(n == net and norm(sub(p, q)) < 1e-6 for n, q in VIAS): return
    VIAS.append((net, p)); grid.stamp_via(p, net)


def tssop_pos(n, fr, face="B"):
    """Pad centres of a TSSOP. On the underside (seen through the board) local x points at the pin 1..n/2 side.
    Local y runs from the pin n/2 end to the pin 1 end."""
    h = n // 2; sx = 1.0 if face == "B" else -1.0; out = {}
    for k in range(1, n + 1):
        if k <= h: a, b = 2.8625, (h / 2 - 0.5 - (k - 1)) * 0.65
        else: a, b = -2.8625, -(h / 2 - 0.5 - (k - h - 1)) * 0.65
        out[k] = fr.g(sx * a, b)
    return out


def tssop(ref, value, n, fr, nets, face="B"):
    pos = tssop_pos(n, fr, face)
    for k in range(1, n + 1): pad(ref, k, nets.get(k), pos[k], fr.e, (0.4, 1.475), face, kind="lib")
    PARTS.append(dict(ref=ref, value=value, lib="Package_SO", name=f"TSSOP-{n}_4.4x{'5' if n == 16 else '7.8'}mm_P0.65mm", at=fr.P, face=face, pads={str(k): pos[k] for k in pos}))
    return pos


def two_pad(ref, value, kind, c, u, n1, n2, face="B"):
    """0402 / 0603 part on the underside: pad 1 at c - d u, pad 2 at c + d u."""
    d, size, name, lib = {"R0402": (0.51, (0.64, 0.54), "R_0402_1005Metric", "Resistor_SMD"),
                          "C0402": (0.48, (0.62, 0.56), "C_0402_1005Metric", "Capacitor_SMD"),
                          "C0603": (0.775, (0.95, 0.9), "C_0603_1608Metric", "Capacitor_SMD")}[kind]
    u = unit(u); p1, p2 = sub(c, mul(u, d)), add(c, mul(u, d))
    pad(ref, 1, n1, p1, u, size, face, kind="lib"); pad(ref, 2, n2, p2, u, size, face, kind="lib")
    PARTS.append(dict(ref=ref, value=value, lib=lib, name=name, at=c, face=face, pads={"1": p1, "2": p2}))
    return p1, p2


drv = lambda d: f"DRV{d}"
sns = lambda k, i: f"SNS_J{k + 1}_{i}"

# ================================================================ mounting holes: nothing within 0.45 mm of the hole edge on any layer
for h in sym.HOLES: grid.stamp(("disc", h, sym.HOLE_D / 2 + 0.45), (F, I1, I2, B), None)

# ================================================================ MCU module socket (WeAct STM32G431CBU6, 2 x 2x12). Pin tables as on the flat-cable board.
A_OUT = ["3V3", "GND", "PB11", "VREF+", "PB1", "PC4", "PA6", "PA4", "PA2", "PA0", "PC15", "PC13"]
A_IN = ["3V3", "GND", "PB10", "PB2", "PB0", "PA7", "PA5", "PA3", "PA1", "NRST", "PC14", "VBAT"]
B_IN = ["5V", "GND", "PB13", "PB15", "PA8", "PA10", "PA12", "PC10", "PB3", "PB5", "PB7", "PB9"]
B_OUT = ["5V", "GND", "PB12", "PB14", "PC6", "PA9", "PA11", "PA15", "PC11", "PB4", "PB6", "PB8"]
# ADC inputs [src: stm32duino PeripheralPins.c, as on the flat-cable board]: PA2 ADC1_IN3, PA6 ADC2_IN3, PB14 ADC1_IN5, PB15 ADC2_IN15
PINMAP = {"PA2": "MUX_A", "PA6": "MUX_B", "PB14": "MUX_C", "PB15": "MUX_D",
          "PA0": "MUX_S0", "PA1": "MUX_S1", "PA4": "MUX_S2", "PA5": "MUX_S3",
          "PB3": "SPI_SCK", "PB5": "SPI_MOSI", "PB7": "DRV_RCLK", "PB9": "DRV_OE", "3V3": "+3V3", "GND": "GND"}
MCU = {}
for names, dx in zip((A_OUT, A_IN, B_IN, B_OUT), sym.MCU_ROW_DX):
    for j, nm in enumerate(names):
        at = (sym.MCU_XC + dx, sym.MCU_Y0 + 2.54 * j); MCU.setdefault(nm, []).append(at)
        pad("A1", nm, PINMAP.get(nm), at, (0, 1), (1.7, 1.7), "TH", kind="th")

# ================================================================ the seven headers
def hdr_net(k, c, r):
    if c <= 1: return sns(k, 2 * c + r)
    if c >= NCOL - 2: return sns(k, 4 + 2 * (c - (NCOL - 2)) + r)
    return drv(2 * (c - 2) + r)
PIN = {}             # (header, column, row) -> point
for k in range(NHDR):
    for c in range(NCOL):
        for r in (0, 1):
            at = (col_x(c), row_y(k, r)); PIN[(k, c, r)] = at
            pad(f"J{k + 1}", 2 * c + 1 + r, hdr_net(k, c, r), at, (0, 1), (sym.HDR_PAD, sym.HDR_PAD), "TH", kind="th", value="2x20 pin header 2.54 mm", drill=sym.HDR_DRILL)

# ---- drive bus, top face: two lines in each gap between pin columns, straight from J1 to J7
OFF = 1.27 - 0.175
for c in range(2, NCOL - 2):
    for r, x in ((0, col_x(c) + OFF), (1, col_x(c) - OFF)):
        net = drv(2 * (c - 2) + r)
        track(net, F, [(x, row_y(k, r)) for k in range(NHDR)])
        for k in range(NHDR): track(net, F, [PIN[(k, c, r)], (x, row_y(k, r))])

# ---- sense lines: off each end of each header into the margin, two on the underside and two on the top face, then down the arm
LANE0, LANE_P, NLANE = 29.45, 0.30, 2 * NHDR
def lane_x(s, j): return s * (LANE0 - LANE_P * j)
LANE = {}            # (side, layer, lane) -> (net, y where the lane starts)
NRES = 0
GNDV = set()
for s in (-1, 1):
    co, ci = (0, 1) if s < 0 else (NCOL - 1, NCOL - 2)
    for k in range(NHDR):
        for r in (0, 1):
            o = 1 if r == 0 else -1; j = 2 * k + r
            # outer column: straight out, underside
            p = PIN[(k, co, r)]; net = hdr_net(k, co, r)
            track(net, B, [p, (lane_x(s, j), p[1])]); LANE[(s, B, j)] = (net, p[1])
            # inner column: 1.3 mm beyond its row, then out over the outer pin, top face
            p = PIN[(k, ci, r)]; net = hdr_net(k, ci, r); y = p[1] + 1.3 * o
            track(net, F, [p, (p[0], y), (lane_x(s, j), y)]); LANE[(s, F, j)] = (net, y)
            # pulldowns, underside, standing off the pin away from the header; facing headers share a ground via
            for c in (co, ci):
                p = PIN[(k, c, r)]; net = hdr_net(k, c, r); NRES += 1
                p1, p2 = two_pad(f"R{NRES}", "10k (value open)", "R0402", (p[0], p[1] + 2.61 * o), (0, o), net, "GND")
                track(net, B, [p, p1]); gv = (p[0], round(p[1] + 3.81 * o, 4)); track("GND", B, [p2, gv]); GNDV.add(gv)
for gv in sorted(GNDV): via("GND", gv)

# ================================================================ driver chips, underside, in a row below J7, outputs up into J7's pins
# 74HC595 TSSOP-16: 1 QB .. 7 QH, 8 GND, 9 QH', 10 SRCLR#, 11 SRCLK, 12 RCLK, 13 OE#, 14 SER, 15 QA, 16 VCC
K7 = NHDR - 1
YB7, YA7 = row_y(K7, 1), row_y(K7, 0)
YC = YB7 - 7.3
CTL_Y = {13: YC - 4.3, 12: YC - 5.0, 11: YC - 5.7}          # where each control pin drops through to its top-face line
CTL_NET = {13: "DRV_OE", 12: "DRV_RCLK", 11: "SPI_SCK"}
CTL_X = {13: [], 12: [], 11: []}
NCAP = 0
CHIP = []
for m in range(4):
    c0 = 2 + 4 * m; x0 = col_x(c0) + 3.81
    fr = Frame((x0, YC), (-1, 0))                             # pins 1..8 along the side toward J7, left to right
    # targets left to right: (x, None = a row b pin / the row a pin it turns to)
    tg = [(col_x(c0), None, (c0, 1)), (col_x(c0) + OFF, col_x(c0), (c0, 0)), (col_x(c0 + 1) - OFF, col_x(c0 + 1), (c0 + 1, 0)), (col_x(c0 + 1), None, (c0 + 1, 1)),
          (col_x(c0 + 2), None, (c0 + 2, 1)), (col_x(c0 + 2) + OFF, col_x(c0 + 2), (c0 + 2, 0)), (col_x(c0 + 3) - OFF, col_x(c0 + 3), (c0 + 3, 0)), (col_x(c0 + 3), None, (c0 + 3, 1))]
    order = [15, 1, 2, 3, 4, 5, 6, 7]                          # QA comes round the end and is the leftmost source
    nets = {8: "GND", 16: "+3V3", 10: "+3V3", 11: "SPI_SCK", 12: "DRV_RCLK", 13: "DRV_OE", 14: "SPI_MOSI" if m == 0 else f"SER{m}"}
    if m < 3: nets[9] = f"SER{m + 1}"
    for q, (tx, turn, (c, r)) in zip(order, tg): nets[q] = drv(2 * (c - 2) + r)
    P = tssop(f"U{m + 1}", "74HC595 TSSOP-16", 16, fr, nets); CHIP.append((x0, P, nets))
    y1 = YC + 3.9
    for q, (tx, turn, (c, r)) in zip(order, tg):
        if q == 15: pts = [P[15], (P[15][0], YC), (x0 - 3.1, YC), (x0 - 3.1, y1)]
        else: pts = [P[q], (P[q][0], y1)]
        sx = pts[-1][0]; pts.append((tx, y1 + abs(tx - sx)))
        pts += [(tx, YB7)] if turn is None else [(tx, YA7), (turn, YA7)]
        track(nets[q], B, pts)
    # supply: capacitor beside the VCC end, vias to the planes; SRCLR# tied high and GND under the body
    NCAP += 1; cc = (x0 - 4.3, P[16][1] + 0.48)
    p1, p2 = two_pad(f"C{NCAP}", "100n", "C0402", cc, (0, 1), "+3V3", "GND"); track("+3V3", B, [P[16], p1])
    v = (x0 - 5.2, p1[1]); track("+3V3", B, [p1, v]); via("+3V3", v)
    v = (p2[0], p2[1] + 0.95); track("GND", B, [p2, v]); via("GND", v)
    v = (P[10][0], YC - 1.4); track("+3V3", B, [P[10], v]); via("+3V3", v)
    v = (P[8][0], YC + 1.4); track("GND", B, [P[8], v]); via("GND", v)
    for q in (13, 12, 11):
        v = (P[q][0], CTL_Y[q]); track(CTL_NET[q], B, [P[q], v]); via(CTL_NET[q], v); CTL_X[q].append(v[0])
    if m > 0:                                                  # the chain: the chip before's QH' to this chip's SER, underside
        a = CHIP[m - 1][1][9]; track(f"SER{m}", B, [a, (a[0], YC - 4.2), (P[14][0], YC - 4.2), P[14]])
CTL_LINE = {}
for q in (13, 12, 11):
    pts = [(x, CTL_Y[q]) for x in CTL_X[q]]; track(CTL_NET[q], F, pts); CTL_LINE[CTL_NET[q]] = pts

# ================================================================ muxes, underside, two each side of the module
# 74HC4067 TSSOP-24: 1 COM, 2..9 = I7..I0, 10 S0, 11 S1, 12 GND, 13 S3, 14 S2, 15 E#, 16..23 = I15..I8, 24 VCC
MUX_X, M1_Y, M2_Y = 21.3, -89.2, -102.0
CH_OF_PIN = {**{k: 9 - k for k in range(2, 10)}, **{k: 31 - k for k in range(16, 24)}}
FIXED = {10: "MUX_S0", 11: "MUX_S1", 12: "GND", 13: "MUX_S3", 14: "MUX_S2", 15: "GND", 24: "+3V3"}
MUXES = [("U5", -1, 1, "MUX_A"), ("U6", -1, 2, "MUX_B"), ("U7", 1, 2, "MUX_C"), ("U8", 1, 1, "MUX_D")]      # ref, side, which of the pair, its ADC net
START = {}           # net -> [(layer, point)] where the router may start
for ref, s, which, com in MUXES:
    mxc = s * MUX_X; mc = M1_Y if which == 1 else M2_Y
    fr = Frame((mxc, mc), (0, -1))                             # select end toward the wrist, COM / VCC end toward the elbow
    pos = tssop_pos(24, fr)
    ins = [k for k in CH_OF_PIN]
    outer = sorted((k for k in ins if (pos[k][0] - mxc) * s > 0), key=lambda k: -pos[k][1])[:7]      # top to bottom; the row next to COM / VCC is left unused
    inner = sorted((k for k in ins if (pos[k][0] - mxc) * s < 0), key=lambda k: -pos[k][1])[:7]
    nets = dict(FIXED); nets[1] = com; jobs = []
    if which == 1:                                             # fed by the underside lanes
        for r, k in enumerate(outer):
            j = 13 - r; net, ys = LANE[(s, B, j)]; nets[k] = net
            jobs.append((net, B, [(lane_x(s, j), ys), (lane_x(s, j), pos[k][1]), pos[k]]))
        for r, k in enumerate(inner):                          # round the elbow end of the chip and up its inner side
            j = r; net, ys = LANE[(s, B, j)]; nets[k] = net
            yh = mc - 5.3 - 0.3 * (6 - j); xi = mxc - s * (4.0 + 0.3 * (6 - j))
            jobs.append((net, B, [(lane_x(s, j), ys), (lane_x(s, j), yh), (xi, yh), (xi, pos[k][1]), pos[k]]))
    else:                                                      # fed by the top-face lanes, through a via beside each pin
        for r, k in enumerate(outer):
            j = 6 - r; net, ys = LANE[(s, F, j)]; nets[k] = net
            v = (mxc + s * (4.1 + (0.7 if r % 2 else 0.0)), pos[k][1])
            jobs.append((net, F, [(lane_x(s, j), ys), (lane_x(s, j), v[1]), v])); jobs.append((net, B, [v, pos[k]])); jobs.append((net, "via", v))
        for r, k in enumerate(inner):                          # across above the chip, down over its body, out to the inner side
            j = 13 - r; net, ys = LANE[(s, F, j)]; nets[k] = net
            yg = mc + 4.575 + 0.3 * (j - 7); xo = mxc - s * (0.9 - 0.3 * r)
            v = (mxc - s * (4.1 + (0.7 if r % 2 else 0.0)), pos[k][1])
            jobs.append((net, F, [(lane_x(s, j), ys), (lane_x(s, j), yg), (xo, yg), (xo, v[1]), v])); jobs.append((net, B, [v, pos[k]])); jobs.append((net, "via", v))
    P = tssop(ref, "74HC4067 TSSOP-24", 24, fr, nets)
    for net, l, x in jobs:
        if l == "via": via(net, x)
        else: track(net, l, x)
    # the COM / VCC end: capacitor below the chip, vias under the body
    NCAP += 1; p1, p2 = two_pad(f"C{NCAP}", "100n", "C0402", (P[24][0] - 0.48, mc - 4.5), (-1, 0), "+3V3", "GND")
    track("+3V3", B, [P[24], p1]); v = (mxc + 1.6, P[24][1]); track("+3V3", B, [P[24], v]); via("+3V3", v)
    v = (p2[0] - 1.0, p2[1]); track("GND", B, [p2, v]); via("GND", v)
    v = (mxc - 1.6, P[1][1]); track(com, B, [P[1], v]); via(com, v); START.setdefault(com, []).extend([(B, v), (F, v)])
    # the select end: GND and E# to ground under the body; the four select pins are left for the router
    for k in (12, 15):
        v = (mxc + (1.6 if P[k][0] > mxc else -1.6), P[k][1]); track("GND", B, [P[k], v]); via("GND", v)
    for k in (10, 11, 13, 14): START.setdefault(nets[k], []).append((B, P[k]))

# ================================================================ bulk capacitor and the output-enable pull-up, underside, under the module
p1, p2 = two_pad(f"C{NCAP + 1}", "10u", "C0603", (0.0, -106.0), (1, 0), "+3V3", "GND")
for net, p, d in (("+3V3", p1, -1.1), ("GND", p2, 1.1)): v = (p[0] + d, p[1]); track(net, B, [p, v], 0.3); via(net, v)
NRES += 1; p1, p2 = two_pad(f"R{NRES}", "10k", "R0402", (6.5, -93.0), (0, 1), "DRV_OE", "+3V3")
v = (p2[0], p2[1] + 0.95); track("+3V3", B, [p2, v]); via("+3V3", v); START.setdefault("DRV_OE", []).append((B, p1))
log(f"drawn: {len(TRACKS)} track pieces, {len(VIAS)} vias, {NRES} resistors, {NCAP + 1} capacitors  ({time.time() - T0:.0f} s)")

# ================================================================ the control nets, by the grid router
def densify(pts, step=0.5):
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(norm(sub(b, a)) / step)); out += [add(a, mul(sub(b, a), t / n)) for t in range(n)]
    return out + [pts[-1]]


def connect(net, starts, goals):
    """Route from any start to any goal; lay it; return the new (layer, point) list for later goals."""
    res = grid.route(net, starts, goals, layers=(B, F), via_cost=25.0, cost_mul={F: 1.0, B: 1.0, I1: 1.0, I2: 1.0})
    if res is None: FAILED.append((net, f"no route from {[(l, (round(p[0], 1), round(p[1], 1))) for l, p in starts[:2]]}")); return []
    pieces, vias, _ = res; new = []
    def exact(l, q):                                           # the true pad or line point that this grid point stands for
        for ll, p in starts + goals:
            if ll == l and norm(sub(p, q)) < 0.075: return p
        return None
    for i, (l, pts) in enumerate(pieces):
        pts = list(pts)
        if i == 0 and exact(l, pts[0]): pts[0] = exact(l, pts[0])
        if i == len(pieces) - 1 and exact(l, pts[-1]): pts[-1] = exact(l, pts[-1])
        track(net, l, pts); new += [(l, p) for p in densify(pts)]
    for v in vias: via(net, v); new += [(F, v), (B, v)]
    return new


def tree(net, groups):
    """groups: list of start lists; the first is the trunk, every other one is joined to what is already laid."""
    done = list(groups[0])
    for g in groups[1:]: done += connect(net, g, done) + g

both = lambda p: [(F, p), (B, p)]
for net, pin in (("SPI_SCK", "PB3"), ("DRV_RCLK", "PB7"), ("DRV_OE", "PB9")):
    trunk = [(F, p) for p in densify(CTL_LINE[net])]
    tree(net, [trunk, both(MCU[pin][0])] + [[x] for x in START.get(net, [])])
tree("SPI_MOSI", [both(MCU["PB5"][0]), [(B, CHIP[0][1][14])]])
for net, pin in (("MUX_A", "PA2"), ("MUX_B", "PA6"), ("MUX_C", "PB14"), ("MUX_D", "PB15")):
    tree(net, [both(MCU[pin][0]), START[net]])
for net, pin in (("MUX_S0", "PA0"), ("MUX_S1", "PA1"), ("MUX_S2", "PA4"), ("MUX_S3", "PA5")):
    home = MCU[pin][0]; pts = sorted(START[net], key=lambda lp: norm(sub(lp[1], home)))
    tree(net, [both(home)] + [[x] for x in pts])
log(f"control nets routed, failures {len(FAILED)}  ({time.time() - T0:.0f} s)")

# ================================================================ silkscreen, top face: what a person soldering wires needs to see
for k in range(NHDR):
    y = row_y(k, 0) + 2.2
    SILK.append(dict(text=f"J{k + 1}", at=(col_x(0) - 3.4, row_y(k, 0) - 1.27), size=1.2, face="F"))
    SILK.append(dict(text="S1-4", at=(col_x(0) + 1.27, y), size=0.8, face="F"))
    SILK.append(dict(text="S5-8", at=(col_x(NCOL - 2) + 1.27, y), size=0.8, face="F"))
    for d in (1, 9, 17, 25): SILK.append(dict(text=f"D{d}", at=(col_x(2 + (d - 1) // 2), y), size=0.8, face="F"))
    SILK.append(dict(text="D31", at=(col_x(NCOL - 3), y), size=0.8, face="F"))
    SILK.append(dict(text="1", at=(col_x(0) - 1.5, row_y(k, 0)), size=0.8, face="F"))
    SILK.append(dict(text="2", at=(col_x(0) - 1.5, row_y(k, 1)), size=0.8, face="F"))
SILK.append(dict(text="touchy forearm board, hand-wired. odd pins: wrist side", at=(0.0, -4.0), size=1.0, face="F"))
SILK.append(dict(text="WRIST", at=(0.0, -1.6), size=1.0, face="F"))
SILK.append(dict(text="USB", at=(0.0, sym.Y0 + 1.2), size=1.0, face="F"))


# ================================================================ exact clearance audit of everything laid (the grid is not exact)
def audit():
    """Copper of different nets closer than CLEAR: vias against tracks and pads on every layer, outer tracks against pads and each other."""
    bad = []; cell = 2.0; buck = {}
    def key(x, y): return (int(x // cell), int(y // cell))
    for i, (net, l, a, b, w) in enumerate(TRACKS):
        n = max(1, int(norm(sub(b, a)) / 1.0))
        for t in range(n + 1):
            q = add(a, mul(sub(b, a), t / n)); buck.setdefault(key(*q), set()).add(i)
    def near_tracks(q):
        k = key(*q); out = set()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1): out |= buck.get((k[0] + dx, k[1] + dy), set())
        return out
    for i, (net, q) in enumerate(VIAS):
        for j in near_tracks(q):
            n2, l, a, b, w = TRACKS[j]
            if n2 != net and seg_dist(q, a, b) - w / 2 - VIA_D / 2 < CLEAR - 0.002: bad.append(("via-track", net, n2, (round(q[0], 2), round(q[1], 2)), "top inner inner underside".split()[l]))
        for n2, q2 in VIAS[i + 1:]:
            if norm(sub(q, q2)) - VIA_D < (CLEAR if n2 != net else 0.0) - 0.002 and norm(sub(q, q2)) > 1e-6: bad.append(("via-via", net, n2, (round(q[0], 2), round(q[1], 2))))
    for pd in PADS_OUT:
        fr = Frame(pd["at"], pd["u"]); hx, hy = pd["size"][0] / 2, pd["size"][1] / 2
        if pd["face"] == "TH": shape = ("disc", pd["at"], hx); layers = (F, I1, I2, B)
        else: shape = ("box", fr, hx, hy); layers = (LAYERS[pd["face"]],)
        for net, q in VIAS:
            if net != pd["net"] and abs(q[0] - pd["at"][0]) < 2.5 and abs(q[1] - pd["at"][1]) < 2.5 and shape_dist(shape, q) - VIA_D / 2 < CLEAR - 0.002:
                bad.append(("via-pad", net, pd["ref"] + "." + pd["num"], (round(q[0], 2), round(q[1], 2))))
        for i in near_tracks(pd["at"]):
            n2, l, a, b, w = TRACKS[i]
            if l not in layers or n2 == pd["net"]: continue
            m = max(1, int(norm(sub(b, a)) / 0.05)); d = min(shape_dist(shape, add(a, mul(sub(b, a), t / m))) for t in range(m + 1)) - w / 2
            if d < CLEAR - 0.002: bad.append(("track-pad", n2, pd["ref"] + "." + pd["num"], (round(pd["at"][0], 2), round(pd["at"][1], 2)), round(d, 3)))
    for i, (net, l, a, b, w) in enumerate(TRACKS):
        for j in near_tracks(a) | near_tracks(b):
            if j <= i: continue
            n2, l2, c, d, w2 = TRACKS[j]
            if l2 != l or n2 == net: continue
            g = seg_seg_dist(a, b, c, d) - w / 2 - w2 / 2
            if g < CLEAR - 0.002: bad.append(("track-track", net, n2, (round(a[0], 2), round(a[1], 2)), round(g, 3)))
    return bad
AUDIT = audit()
log(f"exact audit: {len(AUDIT)} places under {CLEAR} mm between different nets: {AUDIT[:12]}")
for x in AUDIT[:40]: FAILED.append(("audit", str(x)))

if __name__ == "__main__":
    out = dict(outline=OUTLINE, holes=[list(h) + [sym.HOLE_D] for h in sym.HOLES], pads=PADS_OUT, parts=PARTS, tracks=TRACKS, vias=VIAS, silk=SILK, failed=FAILED, log=LOG,
               rules=dict(trace=TRACE, clear=CLEAR, via=VIA_D, drill=VIA_DRILL))
    (HERE / "plan.json").write_text(json.dumps(out))
    log(f"tracks {len(TRACKS)}, vias {len(VIAS)}, failed {len(FAILED)}: {FAILED[:8]}")
    if len(sys.argv) > 1:
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Polygon
        fig, axs = plt.subplots(1, 2, figsize=(22, 23))
        for ax, (l, nm) in zip(axs.flat, ((F, "top face"), (B, "underside (seen through the board from the top)"))):
            ax.add_patch(Polygon(OUTLINE, fill=False, ec="k"))
            for h in sym.HOLES: ax.add_patch(plt.Circle(h, sym.HOLE_D / 2, fc="none", ec="k"))
            for p in PADS_OUT:
                if not (p["face"] == "TH" or LAYERS.get(p["face"]) == l): continue
                if p["face"] == "TH": ax.add_patch(plt.Circle(p["at"], p["size"][0] / 2, fc="#aa3377", alpha=.6))
                else: ax.add_patch(Polygon(box_corners(Frame(p["at"], p["u"]), p["size"][0] / 2, p["size"][1] / 2), fc="#cc6677", ec="none", alpha=.8))
            for net, tl, a, b, w in TRACKS:
                if tl == l: ax.plot([a[0], b[0]], [a[1], b[1]], lw=.6, color="#117733" if net.startswith("DRV") else ("#332288" if net.startswith("SNS") else "#dd7700"))
            for net, p in VIAS: ax.add_patch(plt.Circle(p, VIA_D / 2, fc="#555", alpha=.7))
            if l == F:
                for t in SILK: ax.text(t["at"][0], t["at"][1], t["text"], fontsize=5, ha="center", va="center", color="#666")
            ax.set_xlim(X0 - 1, X1 + 1); ax.set_ylim(Y0 - 1, Y1 + 1); ax.set_aspect("equal"); ax.set_title(nm)
        fig.savefig(sys.argv[1], dpi=70, bbox_inches="tight")
