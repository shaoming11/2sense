#!/usr/bin/env python3
"""Plan the glove board: every pad, track and via, in plain Python. Writes plan.json, which gen_board.py turns into a KiCad board.
The chip and passive footprints are modelled here; verify.py compares the chips with KiCad's library footprints.

Usage: python3 plan.py [picture.png]
Nothing here is measured. Positions come from parts.py (glove model, [calc] from [est] inputs).
"""
import json, sys, time
from parts import *

T0 = time.time()
grid = Grid()
PADS_OUT = []        # dict(ref, num, net, at, u (long axis), size (short, long), face, kind)
PARTS = []           # dict(ref, value, lib, name, at, u, face, pads={num: at})  library footprints, checked on read-back
TRACKS = []          # (net, layer, a, b, width)
VIAS = []            # (net, at)
NET_OF = {}          # (ref, num) -> net
LOG = []
LAYERS = {"F": F, "B": B}


def log(*a):
    s = " ".join(str(x) for x in a); LOG.append(s); print(s, flush=True)


def pad(ref, num, net, at, u, size, face, kind="smd", value=""):
    """size = (across, along u). face: "F", "B" or "TH" (through hole, round, size[0] = diameter)."""
    PADS_OUT.append(dict(ref=ref, num=str(num), net=net or "", at=at, u=u, size=size, face=face, kind=kind, value=value))
    NET_OF[(ref, str(num))] = net or ""
    layers = (F, I1, I2, B) if face == "TH" else (LAYERS[face],)
    shape = ("disc", at, size[0] / 2) if face == "TH" else ("box", Frame(at, u), size[0] / 2, size[1] / 2)
    grid.stamp(shape, layers, net)
    if face == "TH": grid.stamp(("disc", at, size[0] / 2), (F, I1, I2, B), None if not net else net)


def track(net, layer, pts, w=TRACE):
    for a, b in zip(pts, pts[1:]):
        if norm(sub(a, b)) < 1e-6: continue
        TRACKS.append((net, layer, a, b, w)); grid.stamp(("seg", a, b, w / 2), (layer,), net)


BADVIA = []
def via(net, p):
    ix, iy = grid.cell(p)
    if not grid.via_ok(iy * NX + ix, grid.nid(net)): BADVIA.append((net, (round(p[0], 2), round(p[1], 2))))
    VIAS.append((net, p)); grid.stamp_via(p, net)


# ================================================================ MCU module socket
for nm, at in mcu_holes():
    pad("A1", nm, PINMAP.get(nm), at, (0, 1), (1.7, 1.7), "TH", kind="th")
HOLE = {}
for nm, at in mcu_holes(): HOLE.setdefault(nm, []).append(at)
# ================================================================ library parts (underside), modelled here (verify.py compares the chips with the KiCad library)
def tssop(ref, value, n, fr, nets):
    """B-side TSSOP seen through the board. fr: local x points at the pin 1..n/2 side, local y from the pin n/2 end to the pin 1 end."""
    h = n // 2; pads = {}
    for k in range(1, n + 1):
        if k <= h: a, b = 2.8625, (h / 2 - 0.5 - (k - 1)) * 0.65
        else: a, b = -2.8625, -(h / 2 - 0.5 - (k - h - 1)) * 0.65
        at = fr.g(a, b); pads[str(k)] = at
        pad(ref, k, nets.get(k), at, fr.e, (0.4, 1.475), "B", kind="lib")
    PARTS.append(dict(ref=ref, value=value, lib="Package_SO", name=f"TSSOP-{n}_4.4x{'5' if n == 16 else '7.8'}mm_P0.65mm", at=fr.P, face="B", pads=pads))
    return pads


def two_pad(ref, value, kind, c, u, n1, n2):
    """0402 resistor or capacitor on the underside: pad 1 at c - 0.51 u (0402) and pad 2 at c + 0.51 u."""
    d, size, name, lib = {"R0402": (0.51, (0.64, 0.54), "R_0402_1005Metric", "Resistor_SMD"),
                          "C0402": (0.48, (0.62, 0.56), "C_0402_1005Metric", "Capacitor_SMD"),
                          "C0603": (0.775, (0.95, 0.9), "C_0603_1608Metric", "Capacitor_SMD")}[kind]
    u = unit(u); p1, p2 = sub(c, mul(u, d)), add(c, mul(u, d))
    pad(ref, 1, n1, p1, u, size, "B", kind="lib"); pad(ref, 2, n2, p2, u, size, "B", kind="lib")
    PARTS.append(dict(ref=ref, value=value, lib=lib, name=name, at=c, face="B", pads={"1": p1, "2": p2}))
    return p1, p2


drv = lambda t: f"DRV{t}"
sns = lambda p, i: f"SNS_{p}_{i}"
TERM = {}            # net -> list of (layer, point) where the router may start: the free end of an escape stub
def term(net, layer, p): TERM.setdefault(net, []).append((layer, p))


def escape(net, at, d, length=0.9):
    """Short straight stub from a pad centre, so the router starts clear of the neighbouring pads."""
    q = add(at, mul(unit(d), length)); track(net, B, [at, q]); term(net, B, q); return q


# ---- muxes: 74HC4067, TSSOP-24. 1 COM, 2..9 = I7..I0, 10 S0, 11 S1, 12 GND, 13 S3, 14 S2, 15 E#, 16..23 = I15..I8, 24 VCC
CH_PIN = {**{c: 9 - c for c in range(8)}, **{c: 31 - c for c in range(8, 16)}}
MUXP = {}
for L, m in MUX.items():
    fr = Frame(m["at"], m["axis"])
    nets = {1: f"MUX_{L}", 10: "MUX_S0", 11: "MUX_S1", 12: "GND", 13: "MUX_S3", 14: "MUX_S2", 15: "GND", 24: "+3V3"}
    MUXP[L] = (fr, nets)

# ---- pulldown combs. Which sense line takes which lane, which pass between the header pins and which mux pin is decided
# by the router (the nearest free one); until then each lane, pass and mux input carries a placeholder net name.
LANES = {}           # group -> [[placeholder, entry point, exit point], ...]
def comb(group, fr):
    out = []
    for k in range(8):
        net = f"LN_{group}_{k}"
        lx = (k - 3.5) * COMB_PITCH + COMB_PITCH / 4; rx = lx - COMB_PITCH / 2
        two_pad(f"R{len([q for q in PARTS if q['ref'].startswith('R')]) + 1}", "10k (value open)", "R0402", fr.g(rx, 0), fr.u, "GND", net)
        track(net, B, [fr.g(lx, -1.7), fr.g(lx, 1.7)]); track(net, B, [fr.g(lx, 0.51), fr.g(rx, 0.51)])
        gv = fr.g(rx, -1.3); track("GND", B, [fr.g(rx, -0.51), gv]); VIAS.append(("GND", gv)); grid.stamp_via(gv, "GND")
        out.append([net, fr.g(lx, -1.7), fr.g(lx, 1.7)])
    LANES[group] = out
XS8 = {p: [x for x, _ in ffc_pads(SENSE_PINS[p])] for p in PADS}
for g, fr in COMB.items(): comb(g, fr)

# ================================================================ the five via rows and the inner-layer joins between them
# Which drive net sits at which position of a row is free (firmware reads pinmap.json), so each row's order and stagger
# are chosen so the joins can be drawn without crossing. Net n uses inner layer 1 on one hop and inner layer 2 on the next.
XS = [x for x, _ in ffc_pads(32)]
ROWF = {sock: DRV[sock] for sock in VIA_SOCKETS}
ROWF["chips"] = CHIPROW
ROWY = {name: VIA_Y for name in VIA_SOCKETS}; ROWY["chips"] = (0.0, 0.0)
ROWX = {name: XS for name in VIA_SOCKETS}; ROWX["chips"] = CHIP_X
def row_points(name, rev, even_low):
    """net number -> via position, for a row whose position p carries net (31 - p if rev else p)."""
    out = {}
    for p in range(32):
        n = 31 - p if rev else p; low = (n % 2 == 0) == even_low
        out[n] = ROWF[name].g(ROWX[name][p], ROWY[name][0 if low else 1])
    return out
def side_mask(mask, name, low_side, depth=7.0):
    """Forbid one side of a via row: the strip of board next to the row on its -y (low) or +y side."""
    fr = ROWF[name]; y0, y1 = ROWY[name]
    ya, yb = (y0 - depth, y0 - 0.25) if low_side else (y1 + 0.25, y1 + depth)
    pts = [fr.g(x, y) for x in (-9.3, 9.3) for y in (ya, yb)]
    for iy in range(max(0, int((min(q[1] for q in pts) - Y0) / RES)), min(NY - 1, int((max(q[1] for q in pts) - Y0) / RES) + 1) + 1):
        for ix in range(max(0, int((min(q[0] for q in pts) - X0) / RES)), min(NX - 1, int((max(q[0] for q in pts) - X0) / RES) + 1) + 1):
            x, y = fr.l(grid.pos(ix, iy))
            if -9.3 <= x <= 9.3 and ya <= y <= yb: mask[iy * NX + ix] = 1
def line_x(p1, d1, p2, d2):
    """Intersection of two lines given as point + direction."""
    den = cross(d1, d2); assert abs(den) > 1e-9, "parallel lines in a join"
    t = cross(sub(p2, p1), d2) / den; return add(p1, mul(d1, t))
def left(d): return (-d[1], d[0])
def hop_build(h, Bpts, layer_of):
    """Lay the 32 joins of one hop as two bundles of 16 parallel lanes (one bundle per inner layer). Returns tracks, or None if
    the order of the nets at row b does not match the order the lanes arrive in."""
    a, b = h["a"], h["b"]; fa, fb = ROWF[a], ROWF[b]; A = ROWPTS[a]; out = []
    da = mul(fa.e, h["ea"]); away_a = mul(fa.u, h["sa"]); sig = 1.0 if dot(left(da), away_a) > 0 else -1.0
    db = mul(fb.e, -h["eb"]); away_b = mul(fb.u, h["sb"]); tau = dot(mul(left(db), sig), away_b) > 0
    la = h.get("la", LANE0); ya = (ROWY[a][1] + la) if h["sa"] > 0 else (ROWY[a][0] - la)
    yb = (ROWY[b][1] if h["sb"] > 0 else ROWY[b][0]) + h["sb"] * (LANE0 if tau else LANE0 + 15 * LANE)
    base = [(fa.g(0, ya), da)] + [(pt, unit(d)) for pt, d in h["mids"]] + [(fb.g(0, yb), db)]
    for layer in (I1, I2):
        nets = [n for n in range(32) if layer_of(n) == layer]
        nets.sort(key=lambda n: -dot(A[n], da))                         # rank 0: the via nearest the end the lanes leave by
        arrive = nets if tau else nets[::-1]                              # nearest lane to row b first
        expect = sorted(nets, key=lambda n: dot(Bpts[n], db))             # vias of row b in the order the lanes meet them
        if arrive != expect: return None
        for r, n in enumerate(nets):
            lines = [(add(pt, mul(left(d), sig * LANE * r)), d) for pt, d in base]
            pts = [A[n], line_x(A[n], away_a, *lines[0])]
            for l1, l2 in zip(lines, lines[1:]): pts.append(line_x(*l1, *l2))
            pts += [line_x(Bpts[n], away_b, *lines[-1]), Bpts[n]]
            for i in range(1, len(pts) - 2):                             # every piece must run forward along its own line
                assert dot(sub(pts[i + 1], pts[i]), lines[i - 1][1]) > 0.02, ("join runs backwards", a, b, n, i, pts)
            out.append((n, layer, pts))
    return out
ROWPTS = {"index": row_points("index", False, True)}
ROWCFG = {"index": (False, True)}
JOINS = []; FAILED = []
hops_at = {}
for h in HOPS:
    # net n runs on inner layer 1 on one hop and inner layer 2 on the next hop at the same row
    par = 1 - hops_at.get(h["a"], 1); hops_at[h["a"]] = par; hops_at[h["b"]] = par
    layer_of = lambda n, par=par: I1 if (n + par) % 2 == 0 else I2
    got = None
    for rev in (False, True):
        for even_low in (True, False):
            got = hop_build(h, row_points(h["b"], rev, even_low), layer_of)
            if got is not None: break
        if got is not None: break
    assert got is not None, ("no net order at row", h["b"], "fits the lanes")
    ROWCFG[h["b"]] = (rev, even_low); ROWPTS[h["b"]] = row_points(h["b"], rev, even_low); JOINS += got
    log(f"inner joins {h['a']} - {h['b']}: row order {'reversed' if rev else 'same'}")
for name, pts in ROWPTS.items():
    for n, q in pts.items(): grid.stamp_via(q, drv(n))
for n, l, pts in JOINS: grid.stamp_path(pts, l, drv(n))
# clearance check of the joins against each other and against every via and hole (exact geometry, not the grid)
def join_check():
    worst = (9.0, None); segs = {I1: [], I2: []}
    for n, l, pts in JOINS:
        for u, v in zip(pts, pts[1:]): segs[l].append((n, u, v))
    holes = [(None, at, 0.85) for _, at in mcu_holes()] + [(net, q, VIA_D / 2) for net, q in VIAS]
    holes += [(drv(n), q, VIA_D / 2) for pts in ROWPTS.values() for n, q in pts.items()]
    for l in (I1, I2):
        ss = segs[l]
        for i, (n, u, v) in enumerate(ss):
            bb = (min(u[0], v[0]) - 0.6, min(u[1], v[1]) - 0.6, max(u[0], v[0]) + 0.6, max(u[1], v[1]) + 0.6)
            for m, c, d in ss[i + 1:]:
                if m == n or max(c[0], d[0]) < bb[0] or min(c[0], d[0]) > bb[2] or max(c[1], d[1]) < bb[1] or min(c[1], d[1]) > bb[3]: continue
                g = seg_seg_dist(u, v, c, d) - TRACE
                if g < worst[0]: worst = (g, (drv(n), drv(m), l))
            for net, q, rad in holes:
                if net == drv(n) or not (bb[0] - 1 < q[0] < bb[2] + 1 and bb[1] - 1 < q[1] < bb[3] + 1): continue
                g = seg_dist(q, u, v) - TRACE / 2 - rad
                if g < worst[0]: worst = (g, (drv(n), net, "via/hole", (round(q[0], 2), round(q[1], 2))))
    return worst
w = join_check(); log(f"inner joins: smallest copper gap {w[0]:.3f} mm {w[1]} (need {CLEAR})")
if w[0] < CLEAR - 1e-6: FAILED.append(("inner join clearance", str(w)))
NET_AT = {name: {p: (31 - p if ROWCFG[name][0] else p) for p in range(32)} for name in ROWCFG}       # row position -> net number
for name, pts in ROWPTS.items():
    for n, p in pts.items(): VIAS.append((drv(n), p))
for n, l, pts in JOINS:
    for a, b in zip(pts, pts[1:]):
        if norm(sub(a, b)) > 1e-6: TRACKS.append((drv(n), l, a, b, TRACE))

# ================================================================ sockets
def ffc(ref, fr, n, face, nets, value):
    for i, (x, y) in enumerate(ffc_pads(n)):
        pad(ref, i + 1, nets[i], fr.g(x, y), fr.u, FFC_SIG, face, value=value)
    for x, y in ffc_mp(n):
        pad(ref, "MP", None, fr.g(x, y), fr.u, FFC_MP, face, value=value)

REF = {}
for k, p in enumerate(PADS):
    REF[(p, "drive")] = f"J{k + 1}"; REF[(p, "sense")] = f"J{k + 7}"
# net at pin position t of each drive socket: every socket of a ribbon follows the ribbon's via-row socket
RIBBON_ROW = {"palm": "palm", "index": "index", "thumb": "index", "middle": "ring", "ring": "ring", "little": "little"}
def dnet(padname, t): return drv(NET_AT[RIBBON_ROW[padname]][t])
for p in PADS:
    ffc(REF[(p, "drive")], DRV[p], 32, "F", [dnet(p, t) for t in range(32)], "THD0515-32CL-SN")
    n = SENSE_PINS[p]
    ffc(REF[(p, "sense")], SNS[p], n, "B", [sns(p, i) for i in range(n)], f"THD0515-{n:02d}CL-SN")

# ================================================================ drive ribbons, top face
I_, Pm, Th, Mi, Ri, Li = DRV["index"], DRV["palm"], DRV["thumb"], DRV["middle"], DRV["ring"], DRV["little"]
ribbons = []         # (socket whose net order applies, list of polylines, one per pin position)
ribbons.append(("palm", [[Pm.g(XS[t], 0), Pm.g(XS[t], VIA_Y[1] + 0.3)] for t in range(32)]))
ribbons.append(("index", [[I_.g(XS[t], 0), I_.g(XS[t], VIA_Y[1] + 0.3)] for t in range(32)]))
ribbons.append(("index", [[I_.g(XS[t], 0), I_.g(XS[t], -1.2), Th.g(XS[t], 3.3 + 0.18 * (31 - t)), Th.g(XS[t], 0)] for t in range(32)]))
ribbons.append(("ring", [[Mi.g(XS[t], 0), Mi.g(XS[t], -(0.9 + 0.2 * (31 - t))), Ri.g(XS[t], 5.3 + 0.25 * t), Ri.g(XS[t], 0)] for t in range(32)]))
ribbons.append(("little", [[Li.g(XS[t], 0), Li.g(XS[t], VIA_Y[1] + 0.3)] for t in range(32)]))
worst = 9.0
for _, r in ribbons:
    for t in range(31):
        for a, b in zip(r[t], r[t][1:]):
            for c, d in zip(r[t + 1], r[t + 1][1:]): worst = min(worst, seg_seg_dist(a, b, c, d))
log(f"drive ribbons: closest two neighbouring traces are {worst:.3f} mm centre to centre (need {TRACE + CLEAR:.2f})")
assert worst >= TRACE + CLEAR - 1e-6
for sock, r in ribbons:
    for t in range(32): track(dnet(sock, t), F, r[t])

# ---- driver chips: 74HC595, TSSOP-16. 1 QB .. 7 QH, 8 GND, 9 QH', 10 SRCLR#, 11 SRCLK, 12 RCLK, 13 OE#, 14 SER, 15 QA, 16 VCC
CHIP = []
for k, (x, y) in enumerate(CHIP_AT):
    fr = Frame(CHIPROW.g(x, y), (-CHIPROW.u[1], CHIPROW.u[0]))      # chip local x points at the via row; pin 1 at the +y end
    nets = {8: "GND", 16: "+3V3", 10: "+3V3", 11: "SPI_SCK", 12: "DRV_RCLK", 13: "DRV_OE", 14: "SPI_MOSI" if k == 0 else f"SER{k}", 15: drv(NET_AT["chips"][8 * k])}
    if k < 3: nets[9] = f"SER{k + 1}"
    for q in range(1, 8): nets[q] = drv(NET_AT["chips"][8 * k + q])
    pads = tssop(f"U{k + 1}", "74HC595 TSSOP-16", 16, fr, nets); CHIP.append((fr, pads, nets))
    for q in range(1, 8):                                            # outputs on the near side: straight to their vias
        at = fr.l(pads[str(q)]); n = NET_AT["chips"][8 * k + q]
        track(nets[q], B, [pads[str(q)], fr.g(at[0] + 1.05, at[1]), ROWPTS["chips"][n]])
    at = fr.l(pads["15"]); n = NET_AT["chips"][8 * k]; v = fr.l(ROWPTS["chips"][n])     # QA is on the far side: out, round the pin 1 end, in
    track(nets[15], B, [pads["15"], fr.g(-1.6, at[1]), fr.g(-1.6, 2.8), fr.g(v[0] - 1.0, 2.8), ROWPTS["chips"][n]])
    gv = fr.g(4.15, -2.3); track("GND", B, [pads["8"], gv]); VIAS.append(("GND", gv)); grid.stamp_via(gv, "GND")
# mux inputs: each group takes one side of its mux (the nearer one); the pins of that side are handed out by the router
MUX_SIDE = {}
for L, m in MUX.items():
    fr, nets = MUXP[L]
    sides = [list(range(2, 10)), list(range(16, 24))]
    def pinpos(k, fr=fr): return fr.g(2.8625, (5.5 - (k - 1)) * 0.65) if k <= 12 else fr.g(-2.8625, -(5.5 - (k - 13)) * 0.65)
    groups = list(m["groups"]); best = None
    for swap in (0, 1):
        tot = 0.0
        for gi, g in enumerate(groups):
            side = sides[(gi + swap) % 2]; c = COMB[g].P
            tot += sum(norm(sub(c, pinpos(k))) for k in side)
        if best is None or tot < best[0]: best = (tot, swap)
    for gi, g in enumerate(groups):
        side = sides[(gi + best[1]) % 2]; MUX_SIDE[g] = (L, side)
        for k in side: nets[k] = f"MX_{L}_{k}"
    MUXP[L] = (fr, nets, tssop(f"U{5 + 'ABCD'.index(L)}", "74HC4067 TSSOP-24", 24, fr, nets))

# ---- decoupling capacitors (one per chip, in line with its supply pin), bulk capacitor and the output-enable pull-up
POWER = []           # (net, layer, point): pads that still need a via to their plane
def decouple(ref, fr, vcc_at, s=1):
    at = fr.l(vcc_at); c = fr.g(at[0] - 1.9, at[1] + 0.48 * s)
    p1, p2 = two_pad(ref, "100n", "C0402", c, mul(fr.u, s), "+3V3", "GND"); track("+3V3", B, [vcc_at, p1])
    POWER.append(("+3V3", p1, mul(fr.e, -1))); POWER.append(("GND", p2, mul(fr.e, -1)))
ncap = 0
for fr, pads, nets in CHIP:
    ncap += 1; decouple(f"C{ncap}", fr, pads["16"], -1 if ncap <= 2 else 1); POWER.append(("+3V3", pads["10"], mul(fr.e, -1)))
for L in "ABCD":
    fr, nets, pads = MUXP[L]; ncap += 1; at = fr.l(pads["24"])           # capacitor beyond the end of the chip, clear of the input pins
    p1, p2 = two_pad(f"C{ncap}", "100n", "C0402", fr.g(at[0] + 0.2, at[1] + 1.3), fr.e, "+3V3", "GND"); track("+3V3", B, [pads["24"], p1])
    POWER.append(("+3V3", p1, fr.u)); POWER.append(("GND", p2, fr.u))
    POWER.append(("GND", pads["12"], fr.e)); POWER.append(("GND", pads["15"], mul(fr.e, -1)))
pb9 = HOLE["PB9"][0]
r1, r2 = two_pad("R57", "10k", "R0402", (pb9[0] - 1.57, pb9[1] - 1.33), (0, -1), "DRV_OE", "+3V3"); track("DRV_OE", B, [pb9, r1]); POWER.append(("+3V3", r2, (0, -1)))
c1, c2 = two_pad("C9", "10u", "C0603", (17.04, 8.4), (1, 0), "GND", "+3V3"); POWER.append(("GND", c1, (0, 1))); POWER.append(("+3V3", c2, (0, 1)))
log(f"placed: {len(PARTS)} library parts, {len(PADS_OUT)} pads, {len(VIAS)} vias so far  ({time.time() - T0:.0f} s)")

# ================================================================ underside routing (grid router)
def lay(net, res, start, goal):
    """Turn a router result into tracks and vias."""
    pieces, vias, gp = res
    for i, (l, pts) in enumerate(pieces):
        pts = list(pts)
        if i == 0: pts = [start] + pts
        if i == len(pieces) - 1 and goal is not None: pts = pts + [goal]
        track(net, l, pts)
    for v in vias: via(net, v)
def densify(pts, step=0.6):
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(norm(sub(b, a)) / step))
        out += [add(a, mul(sub(b, a), i / n)) for i in range(n)]
    return out + [pts[-1]]
def connect(net, a, goals, layers=(B,), what="", start_layer=B, cost_mul=None, allow=(), extra=None):
    """Route from point a (underside) to the nearest of goals [(layer, point)]. Tries the underside alone first."""
    mask = pending_mask(net, allow)
    for ls in (layers, (B, F)):
        res = grid.route(net, [(start_layer, a)], goals, layers=ls, mask=mask, cost_mul=cost_mul, extra=extra)
        if res is not None:
            gp = res[2]; goal = min((g[1] for g in goals), key=lambda q: norm(sub(q, gp)))
            lay(net, res, a, goal); unreserve(net, a); unreserve(net, goal); return [(l, q) for l, pts in res[0] for q in densify(pts)]
        if ls == (B, F): break
    FAILED.append((net, f"{what}: from {round(a[0], 1)},{round(a[1], 1)} (free cells {grid.reach(net, B, a)}) to {round(goals[0][1][0], 1)},{round(goals[0][1][1], 1)} (free cells {grid.reach(net, goals[0][0], goals[0][1])})")); return None

PEND = {}            # (net, point) -> cells just beyond an end that is still waiting for its line
def reserve(net, q, d, length=0.8):
    """While an end is waiting, other nets may not run across the ground just in front of it (nothing is stamped)."""
    d = unit(d); cells = set()
    for s in range(0, int(length / 0.05) + 1):
        c = add(q, mul(d, s * 0.05))
        for w in (-0.2, -0.1, 0.0, 0.1, 0.2):
            ix, iy = grid.cell(add(c, mul((-d[1], d[0]), w)))
            if 0 <= ix < NX and 0 <= iy < NY: cells.add(iy * NX + ix)
    PEND[(net, (round(q[0], 3), round(q[1], 3)))] = cells
def unreserve(net, q): PEND.pop((net, (round(q[0], 3), round(q[1], 3))), None)
CUR_KEEP = []
def pending_mask(net, allow=()):
    m = bytearray(NX * NY)
    for x0, y0, x1, y1 in CUR_KEEP:
        for iy in range(int((y0 - Y0) / RES), int((y1 - Y0) / RES) + 1):
            for ix in range(int((x0 - X0) / RES), int((x1 - X0) / RES) + 1):
                if 0 <= ix < NX and 0 <= iy < NY: m[iy * NX + ix] = 1
    for (n, _), cells in PEND.items():
        if n != net and n not in allow:
            for i in cells: m[i] = 1
    return m
def snapshot(): return [array("i", a) for a in grid.own], [array("i", a) for a in grid.ownv]
def restore(sn):
    for l in range(4): grid.own[l] = array("i", sn[0][l]); grid.ownv[l] = array("i", sn[1][l])
def state(): return (snapshot(), len(TRACKS), len(VIAS), len(FAILED), dict(PEND))
def rollback(st):
    restore(st[0]); del TRACKS[st[1]:]; del VIAS[st[2]:]; del FAILED[st[3]:]; PEND.clear(); PEND.update(st[4])
def route_group(jobs):
    """jobs: [(net, start, goal, what)], routed one after another. If any fails, other orders are tried:
    reversed, middle-out, outside-in, then each failed line first."""
    def attempt(order):
        st = state()
        for net, a, g, what in order: connect(net, a, [(B, g)], what=what)
        bad = [f[0] for f in FAILED[st[3]:]]
        return st, bad
    mid = sorted(range(len(jobs)), key=lambda i: abs(i - (len(jobs) - 1) / 2))
    orders = [jobs, jobs[::-1], [jobs[i] for i in mid], [jobs[i] for i in mid[::-1]]]
    best = None; tried = 0
    while orders and tried < 14:
        order = orders.pop(0); tried += 1
        st, bad = attempt(order)
        if not bad: return
        if best is None or len(bad) < len(best[0]):
            best = (bad, order)
            for net in bad:                                   # next: the lines that failed go first
                first = [j for j in order if j[0] == net]; orders.append(first + [j for j in order if j[0] != net])
            failed = [j for j in order if j[0] in bad]; orders.append(failed + [j for j in order if j[0] not in bad])
        rollback(st)
    attempt(best[1])

def pin_escape(fr, pads, nets, pins, length=1.25):
    for k in pins:
        if not nets.get(k): continue
        at = fr.l(pads[str(k)]); s = 1 if at[0] > 0 else -1
        q = fr.g(at[0] + s * length, at[1]); track(nets[k], B, [pads[str(k)], q]); term(nets[k], B, q); reserve(nets[k], q, mul(fr.e, s))
for fr, pads, nets in CHIP: pin_escape(fr, pads, nets, (9, 11, 12, 13, 14))
for L in "ABCD":
    fr, nets, pads = MUXP[L]; pin_escape(fr, pads, nets, [k for k in range(1, 24) if k not in (12, 15)])
def relabel(old, new):
    """A placeholder net has been reached by a real sense line: everything that carried the placeholder now carries the line's net."""
    for q in PADS_OUT:
        if q["net"] == old: q["net"] = new; NET_OF[(q["ref"], q["num"])] = new
    for i, t in enumerate(TRACKS):
        if t[0] == old: TRACKS[i] = (new,) + tuple(t[1:])
    for i, v in enumerate(VIAS):
        if v[0] == old: VIAS[i] = (new, v[1])
    o, n = grid.nid(old), grid.nid(new)
    for arrs in (grid.own, grid.ownv):
        for l in range(4):
            a = arrs[l]
            if o in a: arrs[l] = array("i", [n if v == o else v for v in a])
    for key in [k for k in PEND if k[0] == old]: PEND[(new, key[1])] = PEND.pop(key)
PINS = {}            # group -> [[placeholder, point], ...] free mux inputs
for g, (L, side) in MUX_SIDE.items():
    PINS[g] = [[f"MX_{L}_{k}", TERM[f"MX_{L}_{k}"][-1][1]] for k in side]

# sense lines. Three groups cross the MCU module's header rows: two traces fit between each pair of pins, laid here directly.
GAPX = [MCU_X0 - 1.27 - 2.54 * g for g in range(11)]
SLOT = {"little": [(x, s) for x in GAPX[0:4] for s in (1, -1)], "ring": [(x, s) for x in GAPX[4:8] for s in (1, -1)],
        "middle": [(x, s) for x in GAPX[8:11] for s in (1, -1)]}
GATE_TOP, GATE_BOT = MCU_ROWS[3] + 1.15, MCU_ROWS[2] - 1.15
SOCK = {}            # group -> [(net, fan end)]
for g in COMB:
    padname, idx = GROUPS[g]; sf = SNS[padname]; SOCK[g] = []
    for i in idx:
        net = sns(padname, i); x = XS8[padname][i]
        e = sf.g(x * (1.0 if padname == "little" else 1.6), -1.4 if padname == "little" else -2.6)
        track(net, B, [sf.g(x, 0), sf.g(x, -0.9), e]); reserve(net, e, mul(sf.u, -1)); SOCK[g].append((net, e))
TUN = {}             # group -> [[placeholder, top end, bottom end], ...]
for g, slots in SLOT.items():
    TUN[g] = []
    for j, (x, s) in enumerate(slots):
        net = f"TN_{g}_{j}"; top = (x + 0.55 * s, GATE_TOP + 0.35); bot = (x + 0.55 * s, GATE_BOT - 0.35)
        track(net, B, [top, (x + 0.15 * s, GATE_TOP), (x + 0.15 * s, GATE_BOT), bot]); TUN[g].append([net, top, bot])
        reserve(net, top, (0, 1)); reserve(net, bot, (0, -1))
for g, cf in COMB.items():
    for net, ein, eout in LANES[g]: reserve(net, ein, mul(cf.u, -1)); reserve(net, eout, cf.u)
def pair(starts, goals):
    """Match two equally long rows of points in order or in reverse order, whichever makes fewer straight lines cross."""
    def crossings(gs):
        segs = list(zip(starts, gs)); c = 0
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                if seg_seg_dist(segs[i][0], segs[i][1], segs[j][0], segs[j][1]) == 0.0: c += 1
        return c, sum(norm(sub(a, b)) for a, b in segs)
    return goals if crossings(goals) <= crossings(goals[::-1]) else goals[::-1]
def assign(lines, items, idx, flip=False):
    """lines: [(net, point)], items: [[placeholder, ...]] of the same length. Gives each line one item; returns jobs' goals in line order."""
    order = pair([q for _, q in lines], [it[idx] for it in items])
    if flip: order = order[::-1]
    out = []
    for (net, q), g in zip(lines, order):
        it = next(i for i in items if i[idx] == g); relabel(it[0], net); it[0] = net; out.append(it)      # its clear-ground stripe keeps pointing straight out
    return out
DEBUG_AT = "-"
def stage(lines, items, idx, what):
    got = assign(lines, items, idx, flip=what.split()[0] in FLIP and what.endswith("to mux"))
    if what == DEBUG_AT:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        net = lines[0][0]; m = pending_mask(net); n = grid.nid(net)
        x0, x1, y0, y1 = 0, 24, 8, 32; W = int((x1 - x0) / RES); H = int((y1 - y0) / RES); img = [[0] * W for _ in range(H)]
        for iy in range(H):
            for ix in range(W):
                gx, gy = grid.cell((x0 + ix * RES, y0 + iy * RES)); i = gy * NX + gx
                o = grid.own[B][i]; img[iy][ix] = 3 if m[i] else (0 if o == 0 else (1 if o == n else 2))
        fig, ax = plt.subplots(figsize=(13, 14)); ax.imshow(img, origin="lower", extent=(x0, x1, y0, y1), cmap="viridis")
        for (nn, q), it in zip(lines, got): ax.plot(*q, "r*"); ax.plot(*it[idx], "wx")
        fig.savefig(str(HERE / "debug.png"), dpi=70, bbox_inches="tight")
    route_group([(net, q, it[idx], what) for (net, q), it in zip(lines, got)])
    return got

# Ground that the sense lines need: no control or supply via may land in front of a comb end, a socket or a mux input side.
NOVIA = bytearray(NX * NY)
def novia_box(fr, x0, x1, y0, y1):
    pts = [fr.g(x, y) for x in (x0, x1) for y in (y0, y1)]
    for iy in range(max(0, int((min(q[1] for q in pts) - Y0) / RES)), min(NY - 1, int((max(q[1] for q in pts) - Y0) / RES) + 1) + 1):
        for ix in range(max(0, int((min(q[0] for q in pts) - X0) / RES)), min(NX - 1, int((max(q[0] for q in pts) - X0) / RES) + 1) + 1):
            x, y = fr.l(grid.pos(ix, iy))
            if x0 <= x <= x1 and y0 <= y <= y1: NOVIA[iy * NX + ix] = 1
for g, cf in COMB.items(): novia_box(cf, -5.6, 5.6, -5.5, -1.35); novia_box(cf, -5.6, 5.6, 1.5, 5.5)
for L in "ABCD":
    fr, nets, pads = MUXP[L]
    novia_box(fr, 3.6, 7.6, -2.3, 3.2); novia_box(fr, -7.6, -3.6, -3.2, 2.3)
for sf in SNS.values(): novia_box(sf, -6.5, 6.5, -6.0, -0.6)
for x in GAPX: novia_box(Frame((x, GATE_TOP), (0, 1)), -1.2, 1.2, 0.0, 3.0); novia_box(Frame((x, GATE_BOT), (0, -1)), -1.2, 1.2, 0.0, 3.0)

# power: every supply pad gets its own via to its plane
for net, at, d in POWER:
    n = grid.nid(net)
    def spot(l, i, n=n, at=at):
        if l != B or NOVIA[i] or not grid.via_ok(i, n) or grid.own[F][i] not in (0, n): return False
        return norm(sub(grid.pos(i % NX, i // NX), at)) > 0.7
    res = grid.route(net, [(B, at)], [], layers=(B,), goal_fn=spot, limit=300000)
    if res is None: FAILED.append((net, f"no room for a via near {round(at[0], 1)}, {round(at[1], 1)}")); continue
    lay(net, res, at, None); via(net, res[2])
log(f"power vias placed, failures {len(FAILED)}  ({time.time() - T0:.0f} s)")

# control nets. Every control pin gets a via beside it, and the nets are then joined on the top face, so they neither
# box in the sense lines on the underside nor get boxed in by them.
CTRL = {}
for nm, at in mcu_holes():
    if PINMAP.get(nm) and PINMAP[nm] not in ("GND", "+3V3"): CTRL[PINMAP[nm]] = [at]
for k in (1, 2, 3): CTRL[f"SER{k}"] = []
LATE = []            # control pins of mux A: joined on the underside after the other trees exist
fa = MUXP["A"][0]
for net in list(CTRL):
    for _, q in TERM.get(net, []):
        if max(abs(v) for v in fa.l(q)) < 6.0 and fa.l(q)[0] < 0: LATE.append((net, q)); continue
        n = grid.nid(net)
        def spot(l, i, n=n, q=q):
            if l != B or NOVIA[i] or not grid.via_ok(i, n) or grid.own[F][i] not in (0, n): return False
            c = grid.pos(i % NX, i // NX)
            return norm(sub(c, q)) > 0.6 and grid.reach(net, F, c, cap=3000) >= 3000      # the via must open onto free ground on the top face
        res = grid.route(net, [(B, q)], [], layers=(B,), goal_fn=spot, limit=200000, mask=pending_mask(net))
        unreserve(net, q)
        if res is None: FAILED.append((net, f"no room for a via near {round(q[0], 1)}, {round(q[1], 1)}")); continue
        lay(net, res, q, None); via(net, res[2]); CTRL[net].append(res[2])
log(f"control vias placed, failures so far {len(FAILED)}  ({time.time() - T0:.0f} s)")
def tree(net, pts):
    done = [(F, pts[0]), (B, pts[0])]
    for q in pts[1:]:
        got = connect(net, q, done, (F, B), what="control", start_layer=F, cost_mul={F: 1.0, B: 3.0, I1: 1.0, I2: 1.0})
        if got is None: got = connect(net, q, done, (F, B), what="control", start_layer=B) if False else None
        done += [(F, q), (B, q)]
        if got: done += got
def control_all():
    for net in ("MUX_A", "MUX_B", "MUX_C", "MUX_D", "SER1", "SER2", "SER3", "SPI_MOSI", "MUX_S0", "MUX_S1", "MUX_S2", "MUX_S3", "SPI_SCK", "DRV_RCLK", "DRV_OE"):
        pts = CTRL[net]; first = pts[0]; rest = sorted(pts[1:], key=lambda q: norm(sub(q, first)))
        tree(net, [first] + rest)
    for net, q in LATE:
        goals = [(F, v) for n2, l, a, b, w in TRACKS if n2 == net and l == F for v in densify([a, b], 1.0)] + [(l, CTRL[net][0]) for l in (F, B)]
        unreserve(net, q); connect(net, q, goals, (B, F), what="control (mux A)")
    log(f"control nets routed, failures so far {len(FAILED)}  ({time.time() - T0:.0f} s)")
def sense_group(g):
    CUR_KEEP[:] = KEEPOUT.get(g, [])
    lanes = LANES[g]; pins = PINS[g]; tun = sorted(TUN.get(g, []), key=lambda t: t[1][0]); lines = SOCK[g]
    if g == "little":                                       # socket - pass between the header pins - resistor - mux
        t = stage(lines, tun, 1, f"{g} socket to gate"); lines = [(it[0], it[2]) for it in t]
        ln = stage(lines, lanes, 1, f"{g} gate to resistor"); lines = [(it[0], it[2]) for it in ln]
        stage(lines, pins, 1, f"{g} resistor to mux")
    else:
        ln = stage(lines, lanes, 1, f"{g} socket to resistor"); lines = [(it[0], it[2]) for it in ln]
        if tun:                                              # resistor - pass - mux; lines without a pass go round the end of the header
            lines.sort(key=lambda l: l[1][0]); spare = len(lines) - len(tun)
            direct, through = lines[:spare], lines[spare:]
            t = stage(through, tun, 1, f"{g} resistor to gate"); lines = direct + [(it[0], it[2]) for it in t]
        stage(lines, pins, 1, f"{g} resistor to mux")
    CUR_KEEP[:] = []
    log(f"sense {g} routed, failures so far {len(FAILED)}  ({time.time() - T0:.0f} s)")
import os
ORDER = os.environ.get("GROUP_ORDER", "ring,index,little,thumb,palm_lo,middle,palm_hi").split(",")     # the order that routes completely (found by trying)
if os.environ.get("CTRL_FIRST", "0") == "1": control_all()
for g in ORDER: sense_group(g)
if os.environ.get("CTRL_FIRST", "0") != "1": control_all()

if __name__ == "__main__":
    pinmap = dict(rows={k: {str(pos): f"DRV{n}" for pos, n in v.items()} for k, v in NET_AT.items()}, ribbon_row=RIBBON_ROW)
    out = dict(outline=OUTLINE, pads=PADS_OUT, parts=PARTS, tracks=TRACKS, vias=VIAS, failed=FAILED, log=LOG, pinmap=pinmap,
               rules=dict(trace=TRACE, clear=CLEAR, via=VIA_D, drill=VIA_DRILL))
    (HERE / os.environ.get("PLAN_OUT", "plan.json")).write_text(json.dumps(out))
    log(f"tracks {len(TRACKS)}, vias {len(VIAS)}, failed {len(FAILED)}: {FAILED[:8]}; vias on occupied ground: {len(BADVIA)} {BADVIA[:6]}")
    if len(sys.argv) > 1:
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Polygon
        fig, axs = plt.subplots(2, 2, figsize=(22, 19))
        for ax, (l, nm) in zip(axs.flat, ((F, "top"), (I1, "inner 1"), (I2, "inner 2"), (B, "bottom (seen from the top)"))):
            ax.add_patch(Polygon(OUTLINE, fill=False, ec="k"))
            for p in PADS_OUT:
                on = (p["face"] == "TH") or LAYERS.get(p["face"]) == l
                if not on: continue
                if p["face"] == "TH": ax.add_patch(plt.Circle(p["at"], p["size"][0] / 2, fc="#aa3377", alpha=.6))
                else: ax.add_patch(Polygon(box_corners(Frame(p["at"], p["u"]), p["size"][0] / 2, p["size"][1] / 2), fc="#cc6677", ec="none", alpha=.8))
            for net, tl, a, b, w in TRACKS:
                if tl == l: ax.plot([a[0], b[0]], [a[1], b[1]], lw=.5, color="#117733" if net.startswith("DRV") else ("#332288" if net.startswith("SNS") else "#dd7700"))
            for net, p in VIAS: ax.add_patch(plt.Circle(p, VIA_D / 2, fc="#555", alpha=.7))
            ax.set_xlim(X0 - 1, X1 + 1); ax.set_ylim(Y0 - 1, Y1 + 1); ax.set_aspect("equal"); ax.set_title(nm)
        fig.savefig(sys.argv[1], dpi=75, bbox_inches="tight")
