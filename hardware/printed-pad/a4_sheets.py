#!/usr/bin/env python3
"""Quote drawing: the six hand pads as printed-silver sheets on A4.

Usage: python3 hardware/printed-pad/a4_sheets.py

Reads the matrices in hardware/fpc/designs/*.json and lays the twelve pieces
(a drive sheet and a sense sheet for each of six pads) out on A4 sheets, in
two variants: tails as long as A4 allows ("long") and 40 mm stubs ("short").
Writes Gerbers, previews and summary.json to hardware/printed-pad/out/, and
checks its own output (see check()). Proposed; nothing here has been printed.

Everything is an axis-parallel rectangle: stripes, and leads made of straight
pieces with square corners. That keeps the clearance check exact.
"""
import json, pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
DESIGNS = HERE.parent / "fpc" / "designs"
OUT = HERE / "out"

A4_W, A4_H = 210.0, 297.0
MARGIN = 5.0          # unprinted border [est: Voltera's printable margin is not stated]
W = 0.25              # lead width; Voltera states 150 um minimum [src: voltera.io printing service page]
P = 0.5               # lead pitch, so 0.25 gap [Proposed: their minimum gap is not stated]
EDGE_HEAD = 1.0       # film beyond the ink round a pad
EDGE_TAIL = 0.5       # film beyond the outer lead on a tail
GAP = 2.0             # between the cut outlines of two pieces
D0 = 1.0              # first lead level below the field
B0 = 1.0              # first side-bus lead beyond the field
EPS = 1e-6

# (pad, how many, tail lengths wanted by the flat-cable forearm board: drive, sense) [src: hardware/fpc/designs]
PADS = [("palm", 1), ("finger_long", 3), ("thumb", 1), ("finger_short", 1)]
DIGITS = {"palm": ["palm"], "finger_long": ["index", "middle", "ring"], "thumb": ["thumb"], "finger_short": ["little"]}


class Piece:
    """One printed piece in its own coordinates: tail pointing down, bounding box from (0, 0)."""

    def __init__(self, name, role, kind, n):
        self.name, self.role, self.kind, self.n = name, role, kind, n
        self.rects = []   # (x0, y0, x1, y1, net, what)   what: 'stripe' or 'lead'
        self.slots = {}   # net -> tail position, 0 = leftmost as printed
        self.strip = {}   # net -> stripe number on the assembled pad, 1-based

    def stripe(self, net, x0, y0, x1, y1):
        self.rects.append((x0, y0, x1, y1, net, "stripe"))

    def seg(self, net, xa, ya, xb, yb):
        assert abs(xa - xb) < EPS or abs(ya - yb) < EPS
        self.rects.append((min(xa, xb) - W / 2, min(ya, yb) - W / 2, max(xa, xb) + W / 2, max(ya, yb) + W / 2, net, "lead"))

    def finish(self, fan, tail_len, slot_xs):
        self.fan, self.tail_len = fan, tail_len
        ink = [r for r in self.rects]
        hx0 = min(r[0] for r in ink) - EDGE_HEAD; hx1 = max(r[2] for r in ink) + EDGE_HEAD
        hy1 = max(r[3] for r in ink) + EDGE_HEAD
        tx0 = min(slot_xs) - W / 2 - EDGE_TAIL; tx1 = max(slot_xs) + W / 2 + EDGE_TAIL
        ty0 = -(fan + tail_len) - W / 2 - EDGE_TAIL
        # two boxes: head (field, bus, fan) and tail. Their union is the cut outline.
        self.head = [hx0, -fan, hx1, hy1]; self.tail = [tx0, ty0, tx1, -fan]
        dx, dy = -hx0, -ty0
        self.rects = [(a + dx, b + dy, c + dx, d + dy, net, what) for a, b, c, d, net, what in self.rects]
        for box in (self.head, self.tail):
            box[0] += dx; box[2] += dx; box[1] += dy; box[3] += dy
        self.w, self.h = self.head[2], self.head[3]
        return self

    def placed(self, ox, oy, inverted):
        """Rects, boxes and outline in sheet coordinates. inverted = turned half a turn."""
        def t(b):
            if inverted:
                return (ox + self.w - b[2], oy + self.h - b[3], ox + self.w - b[0], oy + self.h - b[1])
            return (ox + b[0], oy + b[1], ox + b[2], oy + b[3])
        return [t(r) + r[4:] for r in self.rects], t(self.head), t(self.tail)


def column_piece(name, role, n, pitch, ew, length, tail_len, mirrored):
    """n stripes side by side, each with a lead from its lower end into a centred tail."""
    p = Piece(name, role, "columns", n)
    c = ((n - 1) * pitch + ew) / 2
    slot = [c + (i - (n - 1) / 2) * P for i in range(n)]
    left = [i for i in range(n) if i * pitch + ew / 2 < slot[i] - EPS]
    right = [i for i in range(n) if i * pitch + ew / 2 > slot[i] + EPS]
    fan = D0 + (max(len(left), len(right), 1) - 1) * P + 1.0
    end = -(fan + tail_len)
    for i in range(n):
        net = f"{i + 1}"
        cx = i * pitch + ew / 2
        p.stripe(net, i * pitch, 0.0, i * pitch + ew, length)
        if i in left:      # the outermost lead takes the lowest level, so no two leads cross
            d = D0 + (len(left) - 1 - left.index(i)) * P
        elif i in right:
            d = D0 + right.index(i) * P
        else:
            d = None
        if d is None:
            p.seg(net, cx, W, cx, end)
        else:
            p.seg(net, cx, W, cx, -d); p.seg(net, cx, -d, slot[i], -d); p.seg(net, slot[i], -d, slot[i], end)
        p.slots[net] = i
        p.strip[net] = n - i if mirrored else i + 1
    return p.finish(fan, tail_len, slot)


def row_piece(name, role, m, pitch, eh, length, tail_len, both_sides):
    """m stripes one above the other; leads leave at the side(s), run under the field into a centred tail."""
    p = Piece(name, role, "rows", m)
    c = length / 2
    slot = [c + (s - (m - 1) / 2) * P for s in range(m)]
    lgrp = [r for r in range(m) if not both_sides or r % 2 == 0]
    rgrp = [r for r in range(m) if both_sides and r % 2 == 1]
    fan = D0 + (max(len(lgrp), len(rgrp)) - 1) * P + 1.0
    end = -(fan + tail_len)
    for r in range(m):
        net = f"{r + 1}"
        cy = r * pitch + eh / 2
        p.stripe(net, 0.0, r * pitch, length, r * pitch + eh)
        if r in lgrp:      # lowest row: nearest the field, highest level, innermost tail position
            k = lgrp.index(r); xv = -(B0 + k * P); s = len(lgrp) - 1 - k; x_in = W
        else:
            k = rgrp.index(r); xv = length + B0 + k * P; s = len(lgrp) + k; x_in = length - W
        d = D0 + k * P
        p.seg(net, x_in, cy, xv, cy); p.seg(net, xv, cy, xv, -d); p.seg(net, xv, -d, slot[s], -d); p.seg(net, slot[s], -d, slot[s], end)
        p.slots[net] = s
        p.strip[net] = r + 1
    return p.finish(fan, tail_len, slot)


def pieces(variant):
    """The twelve pieces of one hand. Sense sheets face the drive sheets, so they are assembled flipped
    left-to-right: a sense sheet made of columns has its stripe numbers counted from the other side."""
    out = []
    for key, qty in PADS:
        d = json.loads((DESIGNS / f"{key}.json").read_text()); m = d["matrix"]
        rows, cols = m["rows"], m["columns"]
        col_len = (rows - 1) * m["pitch_y_mm"] + m["taxel_height_mm"] + 0.4   # 0.2 past the outer stripes, as the flex design
        row_len = (cols - 1) * m["pitch_x_mm"] + m["taxel_width_mm"] + 0.4
        both = d["routing"]["row_sides"] == "both"
        drive_is_rows = key == "palm"   # palm: 25 rows driven, 16 columns sensed; digits: columns driven, 8 rows sensed
        for q in range(qty):
            digit = DIGITS[key][q]
            for role in ("drive", "sense"):
                is_rows = (role == "drive") == drive_is_rows
                want = d["tail"]["bottom_length_mm" if (role == "drive") != drive_is_rows else "top_length_mm"]
                if is_rows:
                    mk = lambda T: row_piece(digit, role, rows, m["pitch_y_mm"], m["taxel_height_mm"], row_len, T, both)
                else:
                    mk = lambda T: column_piece(digit, role, cols, m["pitch_x_mm"], m["taxel_width_mm"], col_len, T, role == "sense")
                if variant == "short":
                    T = 40.0
                else:        # as long as the sheet allows, in whole 5 mm, and no longer than the flex design asked for
                    room = A4_H - 2 * MARGIN - mk(0.0).h
                    T = min(want, 5.0 * int(room / 5.0))
                pc = mk(T); pc.want = want; pc.pad = key
                out.append(pc)
    return out


def clear(a, b, gap):
    return a[0] >= b[2] + gap - EPS or b[0] >= a[2] + gap - EPS or a[1] >= b[3] + gap - EPS or b[1] >= a[3] + gap - EPS


def pack(pcs):
    """First fit: each piece goes on the first sheet where it fits, as far left then as low as it will go."""
    sheets = []
    x0, y0, x1, y1 = MARGIN, MARGIN, A4_W - MARGIN, A4_H - MARGIN
    step = 0.25
    for pc in sorted(pcs, key=lambda q: -(q.w * q.h)):
        for sh in sheets + [None]:
            if sh is None:
                sh = []; sheets.append(sh)
            boxes = [b for _, _, _, _, hb, tb in sh for b in (hb, tb)]
            best = None
            for inv in (False, True):      # the leftmost position of either way up; turned pieces nest between upright ones
                ys = sorted({y0, y1 - pc.h} | {b[3] + GAP for b in boxes if b[3] + GAP + pc.h <= y1 + EPS})
                x, found = x0, None
                while x + pc.w <= x1 + EPS and found is None:
                    for y in ys:
                        _, hb, tb = pc.placed(x, y, inv)
                        if all(clear(hb, b, GAP) and clear(tb, b, GAP) for b in boxes):
                            found = (x, y, inv); break
                    x += step
                if found and (best is None or found[0] < best[0] - EPS):
                    best = found
            if best:
                rects, hb, tb = pc.placed(*best)
                sh.append((pc, best, rects, None, hb, tb)); break
    return sheets


def outline(hb, tb):
    """The cut line: the union of the head box and the tail box (a T or an L), counter-clockwise."""
    up = tb[1] < hb[1] - EPS   # tail below the head
    if up:
        return [(tb[0], tb[1]), (tb[2], tb[1]), (tb[2], hb[1]), (hb[2], hb[1]), (hb[2], hb[3]), (hb[0], hb[3]), (hb[0], hb[1]), (tb[0], hb[1])]
    return [(hb[0], hb[1]), (hb[2], hb[1]), (hb[2], hb[3]), (tb[2], hb[3]), (tb[2], tb[3]), (tb[0], tb[3]), (tb[0], hb[3]), (hb[0], hb[3])]


# ---- Gerber -------------------------------------------------------------------------------------------------

def g(v):
    return f"{round(v * 1e6):d}"


def gerber_regions(rects, title):
    o = [f"G04 {title}*", "%FSLAX46Y46*%", "%MOMM*%", "%ADD10C,0.100*%", "%LPD*%", "G01*", "D10*"]   # the aperture is unused; some readers want one
    for x0, y0, x1, y1, *_ in rects:
        o += ["G36*", f"X{g(x0)}Y{g(y0)}D02*", f"X{g(x1)}Y{g(y0)}D01*", f"X{g(x1)}Y{g(y1)}D01*", f"X{g(x0)}Y{g(y1)}D01*", f"X{g(x0)}Y{g(y0)}D01*", "G37*"]
    return "\n".join(o + ["M02*"]) + "\n"


def gerber_lines(polys, title):
    o = [f"G04 {title}*", "%FSLAX46Y46*%", "%MOMM*%", "%ADD10C,0.100*%", "%LPD*%", "G01*", "D10*"]
    for poly in polys:
        o.append(f"X{g(poly[0][0])}Y{g(poly[0][1])}D02*")
        o += [f"X{g(x)}Y{g(y)}D01*" for x, y in poly[1:] + poly[:1]]
    return "\n".join(o + ["M02*"]) + "\n"


def parse_regions(text):
    """Read back the rectangles from a file written by gerber_regions (used to check the file, and to draw the preview)."""
    out, cur = [], None
    for line in text.splitlines():
        if line == "G36*":
            cur = []
        elif line == "G37*":
            xs = [p[0] for p in cur]; ys = [p[1] for p in cur]
            assert len(cur) == 5 and cur[0] == cur[4] and len(set(xs)) == 2 and len(set(ys)) == 2, "not a rectangle"
            out.append((min(xs) / 1e6, min(ys) / 1e6, max(xs) / 1e6, max(ys) / 1e6)); cur = None
        elif cur is not None:
            xy = line[1:line.index("D")].split("Y")
            cur.append((int(xy[0]), int(xy[1])))
    return out


# ---- checks -------------------------------------------------------------------------------------------------

def dist(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0.0); dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return (dx * dx + dy * dy) ** 0.5


def check(variant, sheets, n_expected):
    """What this proves: the drawing is self-consistent. It does not prove the ink prints at these sizes,
    that a tail reaches the board, or that the stripe numbering matches the firmware's map."""
    n = 0
    want = {"palm": {"drive": 25, "sense": 16}, "finger_long": {"drive": 32, "sense": 8},
            "thumb": {"drive": 32, "sense": 8}, "finger_short": {"drive": 28, "sense": 8}}
    worst_gap, placed = 1e9, 0
    for sh in sheets:
        allboxes = []
        for pc, pos, rects, _, hb, tb in sh:
            placed += 1
            # 1. the right number of stripes and leads for this pad
            stripes = [r for r in rects if r[5] == "stripe"]
            assert len(stripes) == want[pc.pad][pc.role] == pc.n, (pc.name, pc.role); n += 1
            # 2. nothing narrower than the lead width
            assert min(min(r[2] - r[0], r[3] - r[1]) for r in rects) >= W - EPS; n += 1
            # 3. every net is one connected piece of ink holding one stripe, and it reaches the end of the tail
            nets = {}
            for r in rects:
                nets.setdefault(r[4], []).append(r)
            assert len(nets) == pc.n; n += 1
            tail_end = (tb[1] + EDGE_TAIL) if tb[1] < hb[1] else (tb[3] - EDGE_TAIL)
            for net, rs in nets.items():
                seen, todo = {0}, [0]
                while todo:
                    i = todo.pop()
                    for j in range(len(rs)):
                        if j not in seen and dist(rs[i], rs[j]) < EPS and min(rs[i][2], rs[j][2]) - max(rs[i][0], rs[j][0]) > -EPS and min(rs[i][3], rs[j][3]) - max(rs[i][1], rs[j][1]) > -EPS:
                            seen.add(j); todo.append(j)
                assert len(seen) == len(rs), (pc.name, pc.role, net)
                assert sum(r[5] == "stripe" for r in rs) == 1
                assert any(abs(r[1] - tail_end) < 1e-3 or abs(r[3] - tail_end) < 1e-3 for r in rs), (pc.name, pc.role, net)
            n += 3
            # 4. ink of two different nets never closer than the gap; stripes may be closer to each other only if the design says so
            for i, a in enumerate(rects):
                for b in rects[i + 1:]:
                    if a[4] != b[4]:
                        dd = dist(a, b)
                        worst_gap = min(worst_gap, dd)
                        assert dd >= (P - W) - EPS, (pc.name, pc.role, a, b, dd)
            n += 1
            # 5. tail positions are a permutation of the stripes, each used once
            assert sorted(pc.slots.values()) == list(range(pc.n)) and sorted(pc.strip.values()) == list(range(1, pc.n + 1)); n += 1
            # 6. ink inside its own outline boxes with the edge margin, and the boxes inside the printable area
            def cut(r, b):
                return max(0.0, min(r[2], b[2]) - max(r[0], b[0])) * max(0.0, min(r[3], b[3]) - max(r[1], b[1]))
            for r in rects:     # the two boxes abut and do not overlap, so ink is inside the outline when the two cuts add up to it
                assert abs(cut(r, hb) + cut(r, tb) - (r[2] - r[0]) * (r[3] - r[1])) < 1e-6, (pc.name, pc.role, r)
            for b in (hb, tb):
                assert b[0] >= MARGIN - EPS and b[1] >= MARGIN - EPS and b[2] <= A4_W - MARGIN + EPS and b[3] <= A4_H - MARGIN + EPS, (pc.name, b)
            n += 2
            allboxes.append((pc, hb, tb))
        # 7. cut outlines of different pieces at least GAP apart
        for i, (pa, *ba) in enumerate(allboxes):
            for pb, *bb in allboxes[i + 1:]:
                assert all(clear(x, y, GAP) for x in ba for y in bb), (pa.name, pb.name)
        n += 1
    assert placed == n_expected; n += 1
    # 8. turn each sense piece over onto its drive piece, stripe fields centred: every drive stripe must cross every
    #    sense stripe once, the numbers must run the same way on both, and the two tails must lie on one centre line
    by = {}
    for sh in sheets:
        for pc, *_ in sh:
            by.setdefault(pc.name, {})[pc.role] = pc
    taxels = 0
    for name, pair in by.items():
        geo = {}
        for role, pc in pair.items():
            st = [r for r in pc.rects if r[5] == "stripe"]
            cx = (min(r[0] for r in st) + max(r[2] for r in st)) / 2; cy = (min(r[1] for r in st) + max(r[3] for r in st)) / 2
            flip = -1.0 if role == "sense" else 1.0      # the sense piece is seen from its back
            geo[role] = ([(min(flip * (r[0] - cx), flip * (r[2] - cx)), r[1] - cy, max(flip * (r[0] - cx), flip * (r[2] - cx)), r[3] - cy, pc.strip[r[4]]) for r in st],
                         flip * ((pc.tail[0] + pc.tail[2]) / 2 - cx))
        (ds, dt), (ss, stl) = geo["drive"], geo["sense"]
        crossings = sum(1 for a in ds for b in ss if min(a[2], b[2]) - max(a[0], b[0]) > EPS and min(a[3], b[3]) - max(a[1], b[1]) > EPS)
        assert crossings == len(ds) * len(ss), (name, crossings); taxels += crossings
        assert abs(dt) < EPS and abs(stl) < EPS, (name, dt, stl)
        for group in (ds, ss):      # numbers rise left to right (columns) or from the tail end upward (rows) in the assembled view
            k = 0 if (group[0][2] - group[0][0]) < (group[0][3] - group[0][1]) else 1
            order = [g_[4] for g_ in sorted(group, key=lambda g_: g_[k])]
            assert order == sorted(order), (name, order)
        n += 3
    assert taxels == 1648, taxels; n += 1
    return n, worst_gap


# ---- output -------------------------------------------------------------------------------------------------

def preview(path, ink, outlines, labels, title, key):
    H = A4_H
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{A4_W}mm" height="{A4_H}mm" viewBox="0 0 {A4_W} {A4_H}" font-family="sans-serif">',
         f'<rect width="{A4_W}" height="{A4_H}" fill="white"/>',
         f'<rect x="{MARGIN}" y="{MARGIN}" width="{A4_W - 2 * MARGIN}" height="{A4_H - 2 * MARGIN}" fill="none" stroke="#9ab" stroke-width="0.2" stroke-dasharray="2 2"/>']
    for poly in outlines:
        o.append('<path d="M' + " L".join(f"{x:.3f},{H - y:.3f}" for x, y in poly) + ' Z" fill="#fff6d8" stroke="#c22" stroke-width="0.2"/>')
    o.append('<g fill="#222">' + "".join(f'<rect x="{x0:.3f}" y="{H - y1:.3f}" width="{x1 - x0:.3f}" height="{y1 - y0:.3f}"/>' for x0, y0, x1, y1 in ink) + "</g>")
    for x, y, text in labels:
        o.append(f'<circle cx="{x:.2f}" cy="{H - y:.2f}" r="3.2" fill="white" stroke="#06c" stroke-width="0.3"/><text x="{x:.2f}" y="{H - y + 1.3:.2f}" font-size="3.6" fill="#06c" text-anchor="middle">{text}</text>')
    o.append(f'<text x="{MARGIN}" y="{A4_H - 2.6}" font-size="2.3" fill="#06c">{key}</text>')
    o.append(f'<text x="{MARGIN}" y="{A4_H - 0.5}" font-size="2.3" fill="#555">{title}. Black: silver. Red: cut line. Dashed: 5 mm margin. Blue is not printed.</text></svg>')
    path.write_text("".join(o))


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    summary = {"rules_mm": {"lead_width": W, "lead_gap": P - W, "sheet": [A4_W, A4_H], "margin": MARGIN, "gap_between_pieces": GAP}, "variants": {}}
    for variant in ("long", "short"):
        pcs = pieces(variant)
        sheets = pack(pcs)
        nchk, worst = check(variant, sheets, len(pcs))
        v = {"sheets": len(sheets), "pieces": len(pcs), "checks_passed": nchk, "smallest_gap_between_nets_mm": round(worst, 4), "sheet_contents": [], "pieces_detail": []}
        svgs = []
        for si, sh in enumerate(sheets, 1):
            stem = f"{variant}-sheet{si}"
            ink = [r for _, _, rects, _, _, _ in sh for r in rects]
            outs = [outline(hb, tb) for *_, hb, tb in sh]
            (OUT / f"{stem}-silver.gbr").write_text(gerber_regions(ink, f"touchy printed pads, {stem}, silver ink, mm"))
            (OUT / f"{stem}-outline.gbr").write_text(gerber_lines(outs, f"touchy printed pads, {stem}, cut outline, mm"))
            back = parse_regions((OUT / f"{stem}-silver.gbr").read_text())   # the file itself holds the same rectangles
            assert len(back) == len(ink) and all(max(abs(a[k] - b[k]) for k in range(4)) < 2e-6 for a, b in zip(back, ink)); nchk += 1
            # a number tag on each tail, and the key to the numbers along the bottom
            labels = [((tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2, str(k)) for k, (*_, tb) in enumerate(sh, 1)]
            key = "Tail mm: " + "; ".join(f"{k} {pc.name} {pc.role}, {pc.n} lines, {pc.tail_len:.0f}" for k, (pc, *_) in enumerate(sh, 1))
            svg = OUT / f"{stem}-preview.svg"
            preview(svg, back, outs, labels, f"{variant} tails, sheet {si} of {len(sheets)}", key)
            svgs.append(svg)
            v["sheet_contents"].append([f"{pc.name} {pc.role}" for pc, *_ in sh])
            for pc, pos, rects, _, hb, tb in sh:
                area = sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects)
                longest = max(sum(max(r[2] - r[0], r[3] - r[1]) for r in rects if r[4] == net and r[5] == "lead") for net in pc.slots)
                v["pieces_detail"].append({
                    "pad": pc.name, "role": pc.role, "stripes": pc.n, "sheet": si, "turned_half_turn": pos[2],
                    "outline_mm": [round(pc.w, 2), round(pc.h, 2)], "tail_width_mm": round(pc.tail[2] - pc.tail[0], 2),
                    "tail_length_mm": pc.tail_len, "tail_wanted_by_flex_design_mm": pc.want, "short_by_mm": round(pc.want - pc.tail_len, 1),
                    "longest_lead_mm": round(longest, 1), "longest_lead_squares": round(longest / W),
                    "ink_area_mm2_upper_bound": round(area),
                    # tail position 1 is the leftmost lead looking at the ink with the tail pointing down
                    "stripe_at_tail_position": [pc.strip[net] for net, _ in sorted(pc.slots.items(), key=lambda kv: kv[1])],
                })
        v["checks_passed"] = nchk
        summary["variants"][variant] = v
        if shutil.which("rsvg-convert"):
            for svg in svgs:
                subprocess.run(["rsvg-convert", "-z", "1.5", "-o", str(svg.with_suffix(".png")), str(svg)], check=True)
        print(f"{variant}: {len(pcs)} pieces on {len(sheets)} A4 sheets, {nchk} checks passed, smallest gap between nets {worst:.3f} mm")
        for si, names in enumerate(v["sheet_contents"], 1):
            print(f"  sheet {si}: " + ", ".join(names))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
