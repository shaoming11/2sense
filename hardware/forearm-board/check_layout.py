#!/usr/bin/env python3
"""Draw both faces of the proposed placement to scale and list overlaps. Usage: python3 check_layout.py"""
import sys
from parts import *
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle

items = []          # (name, face, polygon, kind)   kind: part / lane (no parts allowed, traces fine) / hole
def boxf(fr, x0, x1, y0, y1): return [fr.g(x0, y0), fr.g(x1, y0), fr.g(x1, y1), fr.g(x0, y1)]
def far(fr):        # distance along +y from the frame origin to the board edge
    s = 0.0
    while inside(fr.g(0, s), OUTLINE) and s < 120: s += 0.25
    return s

for p in PADS:
    hw, y0, y1 = ffc_body(32); items.append((f"{p} drive", "F", boxf(DRV[p], -hw, hw, y0, y1), "part"))
    n = SENSE_PINS[p]; hw, y0, y1 = ffc_body(n); items.append((f"{p} sense", "B", boxf(SNS[p], -hw, hw, y0, y1), "part"))
    items.append((f"{p} sense tail", "B", boxf(SNS[p], -tail_half(n) - 0.3, tail_half(n) + 0.3, y1, far(SNS[p]) + 2), "lane"))
    items.append((f"{p} drive tail", "F", boxf(DRV[p], -8.25, 8.25, 4.5, far(DRV[p]) + 2), "lane"))
for k, (x, y) in enumerate(CHIP_AT):
    items.append((f"595 #{k}", "B", boxf(CHIPROW, x - 2.7, x + 2.7, y - 3.7, y + 3.7), "part"))
items.append(("chip taps", "FB", boxf(CHIPROW, -8.1, 8.1, -0.65, 0.65), "hole"))
for sock in VIA_SOCKETS:
    items.append((f"{sock} taps", "FB", boxf(DRV[sock], -8.1, 8.1, VIA_Y[0] - 0.35, VIA_Y[1] + 0.35), "hole"))
for k, m in MUX.items():
    fr = Frame(m["at"], m["axis"]); items.append((f"mux {k}", m.get("face", "B"), boxf(fr, -3.7, 3.7, -4.1, 4.1), "part"))
for k, fr in COMB.items():
    items.append((f"R {k}", "B", boxf(fr, -4 * COMB_PITCH, 4 * COMB_PITCH, -1.7, 1.7), "part"))
for nm, (x, y) in mcu_holes():
    items.append((f"MCU {nm}", "FB", [(x - .85, y - .85), (x + .85, y - .85), (x + .85, y + .85), (x - .85, y + .85)], "hole"))
x0, y0, x1, y1 = MCU_BODY
items.append(("MCU body", "F", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "part"))

bad = []
for i, a in enumerate(items):
    if a[3] != "lane" and not all(inside(q, OUTLINE) and edge_dist(q) > 0.25 for q in a[2]) and a[0] != "MCU body": bad.append((a[0], "off the board"))
    for b in items[i + 1:]:
        if not set(a[1]) & set(b[1]): continue
        if a[3] == b[3] == "lane": continue
        if a[0].split()[0] == b[0].split()[0] and "tail" in (a[0] + b[0]) and ("drive" in a[0]) == ("drive" in b[0]): continue
        if a[0].startswith("MCU") and b[0].startswith("MCU"): continue
        if a[3] == "hole" and b[3] == "hole": continue
        if {a[0].split()[0], b[0].split()[0]} <= set(VIA_SOCKETS) and ("taps" in a[0] or "taps" in b[0]) and a[0].split()[0] == b[0].split()[0] and "sense" not in a[0] + b[0]: continue
        if "MCU body" in (a[0], b[0]) and "lane" in (a[3], b[3]): continue
        if poly_overlap(a[2], b[2]): bad.append((a[0], b[0]))
print("overlaps:" if bad else "no overlaps"); [print("  ", x) for x in bad]

fig, axs = plt.subplots(1, 2, figsize=(17, 8))
for ax, face in zip(axs, "FB"):
    ax.add_patch(Polygon(OUTLINE, fill=False, ec="k", lw=1.5))
    for name, f, poly, kind in items:
        if face not in f: continue
        col = {"part": "#4477aa", "lane": "#ccbb44", "hole": "#aa3377"}[kind]
        ax.add_patch(Polygon(poly, fc=col, ec="k", lw=.4, alpha=.25 if kind == "lane" else .55))
        if kind == "part": cx = sum(p[0] for p in poly) / 4; cy = sum(p[1] for p in poly) / 4; ax.text(cx, cy, name, fontsize=5, ha="center", va="center")
    ax.set_xlim(X0 - 4, X1 + 4); ax.set_ylim(Y0 - 4, Y1 + 4); ax.set_aspect("equal"); ax.grid(alpha=.3)
    ax.set_title({"F": "top face (away from the hand)", "B": "underside, seen through the board from the top"}[face])
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "layout.png", dpi=110, bbox_inches="tight")
