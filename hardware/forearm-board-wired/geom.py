"""Geometry and the grid router, copied from hardware/forearm-board/geom.py (outline test simplified to a rectangle). Pure Python (no pcbnew, no numpy).

Board frame = the glove model's back-of-hand frame, in mm: x toward the little finger, y from the wrist toward
the fingers. The top face (F) is the face away from the hand.
"""
import heapq, json, math, pathlib
from array import array

HERE = pathlib.Path(__file__).resolve().parent
import sym
from sym import MODEL, CX, X0, X1, Y0, Y1, OUTLINE, mx, mv

# ---------------------------------------------------------------- design rules (mm)
TRACE = 0.15
CLEAR = 0.15
VIA_D, VIA_DRILL = 0.5, 0.3          # 0.1 mm ring. JLCPCB prices 0.3 mm holes as standard and asks for a via 0.1 mm larger than its hole (0.15 preferred); 0.2 mm holes more than double the bare-board price [src: JLCPCB quote calculator, read 2026-11-24]
RES = 0.1                      # router grid. The grid is mirror-symmetric about x = CX: column ix mirrors to NX - 1 - ix
INFL_T = TRACE / 2 + CLEAR + 0.09      # copper edge -> centre line of another net's trace (0.09: grid rounding)
INFL_V = VIA_D / 2 + CLEAR + 0.09      # copper edge -> centre of another net's via


def add(a, b): return (a[0] + b[0], a[1] + b[1])
def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def mul(a, k): return (a[0] * k, a[1] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1]
def cross(a, b): return a[0] * b[1] - a[1] * b[0]
def norm(a): return math.hypot(a[0], a[1])
def unit(a):
    n = norm(a); return (a[0] / n, a[1] / n)


class Frame:
    """Local frame of a part: origin P, local +y = u (for a socket: toward its mouth), local +x = e."""
    def __init__(self, P, u, flip=False):
        self.P = tuple(P); self.u = unit(u); self.e = (self.u[1], -self.u[0]); self.flip = flip
        if flip: self.e = (-self.e[0], -self.e[1])           # left-handed: the mirror image of a normal frame
    def mirrored(self): return Frame(mx(self.P), mv(self.u), flip=not self.flip)
    def g(self, x, y): return (self.P[0] + x * self.e[0] + y * self.u[0], self.P[1] + x * self.e[1] + y * self.u[1])
    def l(self, p):
        d = sub(p, self.P); return (dot(d, self.e), dot(d, self.u))
    def shifted(self, x, y): return Frame(self.g(x, y), self.u, self.flip)
    def turned(self): return Frame(self.P, mul(self.u, -1), self.flip)


def seg_dist(p, a, b):
    ab = sub(b, a); L2 = dot(ab, ab)
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, dot(sub(p, a), ab) / L2))
    return norm(sub(p, add(a, mul(ab, t))))


def seg_seg_dist(a, b, c, d):
    def inter(a, b, c, d):
        d1 = cross(sub(b, a), sub(c, a)); d2 = cross(sub(b, a), sub(d, a)); d3 = cross(sub(d, c), sub(a, c)); d4 = cross(sub(d, c), sub(b, c))
        return d1 * d2 < 0 and d3 * d4 < 0
    if inter(a, b, c, d): return 0.0
    return min(seg_dist(a, c, d), seg_dist(b, c, d), seg_dist(c, a, b), seg_dist(d, a, b))


def inside(p, poly):
    c = False
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]): c = not c
    return c


def edge_dist(p):
    return min(seg_dist(p, OUTLINE[i], OUTLINE[(i + 1) % len(OUTLINE)]) for i in range(len(OUTLINE)))


# ---------------------------------------------------------------- shapes: ("disc", c, r) ("seg", a, b, halfwidth) ("box", frame, hx, hy)
def shape_dist(s, p):
    if s[0] == "disc": return max(0.0, norm(sub(p, s[1])) - s[2])
    if s[0] == "seg": return max(0.0, seg_dist(p, s[1], s[2]) - s[3])
    x, y = s[1].l(p); dx, dy = abs(x) - s[2], abs(y) - s[3]
    return math.hypot(max(dx, 0.0), max(dy, 0.0))


def shape_bbox(s):
    if s[0] == "disc": return (s[1][0] - s[2], s[1][1] - s[2], s[1][0] + s[2], s[1][1] + s[2])
    if s[0] == "seg":
        return (min(s[1][0], s[2][0]) - s[3], min(s[1][1], s[2][1]) - s[3], max(s[1][0], s[2][0]) + s[3], max(s[1][1], s[2][1]) + s[3])
    pts = [s[1].g(a * s[2], b * s[3]) for a in (-1, 1) for b in (-1, 1)]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def box_corners(fr, hx, hy): return [fr.g(-hx, -hy), fr.g(hx, -hy), fr.g(hx, hy), fr.g(-hx, hy)]


def poly_overlap(a, b):
    for poly in (a, b):
        for i in range(len(poly)):
            e = sub(poly[(i + 1) % len(poly)], poly[i]); ax = (-e[1], e[0])
            pa = [dot(ax, q) for q in a]; pb = [dot(ax, q) for q in b]
            if max(pa) <= min(pb) + 1e-9 or max(pb) <= min(pa) + 1e-9: return False
    return True


# ---------------------------------------------------------------- router
F, I1, I2, B = 0, 1, 2, 3            # top, inner 1 (GND plane + drive joins), inner 2 (3.3 V plane + drive joins), bottom
NX = int(round((X1 - X0) / RES)) + 1
NY = int(round((Y1 - Y0) / RES)) + 1
STEPS = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142))


class Grid:
    """own[l][i]: 0 free, -1 blocked for every net, n > 0 usable by net n only. ownv: the same for via centres."""
    def __init__(self):
        base = array("i", [0]) * (NX * NY); basev = array("i", [0]) * (NX * NY)
        for iy in range(NY):
            for ix in range(NX):
                x, y = self.pos(ix, iy); d = min(x - X0, X1 - x, y - Y0, Y1 - y)          # the outline is a rectangle
                if d < 0.3 + TRACE / 2 + 0.05: base[iy * NX + ix] = -1
                if d < 0.3 + VIA_D / 2 + 0.05: basev[iy * NX + ix] = -1
        self.own = [array("i", base) for _ in range(4)]
        self.ownv = [array("i", basev) for _ in range(4)]
        self.nets = {}; self.names = [None]

    def nid(self, name):
        if name not in self.nets: self.nets[name] = len(self.names); self.names.append(name)
        return self.nets[name]

    @staticmethod
    def pos(ix, iy): return (X0 + ix * RES, Y0 + iy * RES)
    @staticmethod
    def cell(p): return (int(round((p[0] - X0) / RES)), int(round((p[1] - Y0) / RES)))

    def stamp(self, shape, layers, net, extra=0.0):
        """Claim the cells around a copper shape of `net` (None: nobody may use them). extra widens the keep-out."""
        n = -1 if net is None else self.nid(net)
        x0, y0, x1, y1 = shape_bbox(shape); m = INFL_V + extra
        ix0 = max(0, int((x0 - m - X0) / RES)); ix1 = min(NX - 1, int((x1 + m - X0) / RES) + 1)
        iy0 = max(0, int((y0 - m - Y0) / RES)); iy1 = min(NY - 1, int((y1 + m - Y0) / RES) + 1)
        for iy in range(iy0, iy1 + 1):
            for ix in range(ix0, ix1 + 1):
                d = shape_dist(shape, self.pos(ix, iy))
                if d > m: continue
                i = iy * NX + ix
                for l in layers:
                    for arr, lim in ((self.own[l], INFL_T + extra), (self.ownv[l], m)):
                        if d <= lim:
                            c = arr[i]
                            if c == 0: arr[i] = n
                            elif c != n: arr[i] = -1

    def stamp_via(self, p, net, d=VIA_D): self.stamp(("disc", p, d / 2), (F, I1, I2, B), net)
    def stamp_path(self, pts, layer, net, w=TRACE):
        for a, b in zip(pts, pts[1:]): self.stamp(("seg", a, b, w / 2), (layer,), net)

    def reach(self, net, layer, p, cap=4000):
        """How many free cells can be reached from p on the two outer layers (stops counting at cap). Small = boxed in."""
        n = self.nid(net); ix, iy = self.cell(p); seen = {(layer, iy * NX + ix)}; todo = [(layer, ix, iy)]
        while todo and len(seen) < cap:
            l, ix, iy = todo.pop()
            for dx, dy, _ in STEPS[:4]:
                jx, jy = ix + dx, iy + dy
                if 0 <= jx < NX and 0 <= jy < NY and self.own[l][jy * NX + jx] in (0, n) and (l, jy * NX + jx) not in seen:
                    seen.add((l, jy * NX + jx)); todo.append((l, jx, jy))
        return len(seen)

    def via_ok(self, i, n):
        return all(self.ownv[l][i] in (0, n) for l in range(4))

    def route(self, net, starts, goals, layers=(B, F), via_cost=40.0, cost_mul=None, limit=1500000, goal_fn=None, mask=None, extra=None, twin=None, half=None):
        """A* from any start (layer, point) to any goal (layer, point). Returns ([(layer, [points])], [via points], goal point) or None.
        goal_fn(layer, i): optional extra goal test (used to find a free spot for a via)."""
        n = self.nid(net); cost_mul = cost_mul or {F: 2.0, B: 1.0, I1: 1.0, I2: 1.0}
        n2 = self.nid(twin) if twin else None            # twin: the mirror-image line is laid at the same time, so its ground must be free too
        def mir(j): return (j // NX) * NX + (NX - 1 - j % NX)
        goalset = {}
        for l, p in goals:
            ix, iy = self.cell(p); goalset[(l, iy * NX + ix)] = p
        gpts = [self.cell(p) for _, p in goals]
        def h(ix, iy):
            if not gpts: return 0.0
            return min(max(abs(ix - gx), abs(iy - gy)) + 0.414 * min(abs(ix - gx), abs(iy - gy)) for gx, gy in gpts)
        cost = {}; prev = {}; pq = []
        for l, p in starts:
            ix, iy = self.cell(p)
            if not (0 <= ix < NX and 0 <= iy < NY): continue
            k = (l, iy * NX + ix); cost[k] = 0.0; prev[k] = None; heapq.heappush(pq, (h(ix, iy), 0.0, l, ix, iy))
        found = None; count = 0
        while pq:
            f, c, l, ix, iy = heapq.heappop(pq)
            k = (l, iy * NX + ix)
            if c > cost.get(k, 1e18): continue
            if k in goalset or (goal_fn and c > 0 and goal_fn(l, k[1])): found = k; break
            count += 1
            if count > limit: break
            w = cost_mul[l]; own = self.own[l]
            for dx, dy, dc in STEPS:
                jx, jy = ix + dx, iy + dy
                if not (0 <= jx < NX and 0 <= jy < NY): continue
                j = jy * NX + jx; kk = (l, j)
                if own[j] != 0 and own[j] != n and kk not in goalset and not (extra and l == B and j in extra): continue
                if mask is not None and l == B and mask[j] and kk not in goalset: continue      # the mask is about the underside
                if n2 is not None and kk not in goalset and own[mir(j)] not in (0, n2): continue
                if half is not None and half[j]: continue
                nc = c + dc * w
                if nc < cost.get(kk, 1e18): cost[kk] = nc; prev[kk] = k; heapq.heappush(pq, (nc + h(jx, jy), nc, l, jx, jy))
            if l in (F, B):
                ol = B if l == F else F
                if ol in layers and self.via_ok(k[1], n) and self.own[ol][k[1]] in (0, n) and (n2 is None or (self.via_ok(mir(k[1]), n2) and self.own[ol][mir(k[1])] in (0, n2))):
                    kk = (ol, k[1]); nc = c + via_cost
                    if nc < cost.get(kk, 1e18): cost[kk] = nc; prev[kk] = k; heapq.heappush(pq, (nc + h(ix, iy), nc, ol, ix, iy))
        if found is None: return None
        path = []; k = found
        while k is not None: path.append(k); k = prev[k]
        path.reverse()
        pieces = []; vias = []; cur = None
        for l, i in path:
            p = self.pos(i % NX, i // NX)
            if cur is None or cur[0] != l:
                if cur is not None: vias.append(p)
                cur = (l, [p]); pieces.append(cur)
            else: cur[1].append(p)
        out = []
        for l, pts in pieces:                                   # drop collinear points
            s = [pts[0]]
            for a, b in zip(pts[1:], pts[2:] + [None]):
                if b is None or abs(cross(sub(a, s[-1]), sub(b, a))) > 1e-9: s.append(a)
            out.append((l, s))
        return out, vias, self.pos(found[1] % NX, found[1] // NX)
