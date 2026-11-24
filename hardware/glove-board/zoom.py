#!/usr/bin/env python3
"""Close-up of a plan file: python3 zoom.py plan.json out.png x0 x1 y0 y1 [layers, e.g. B or FB]"""
import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle
plan = json.load(open(sys.argv[1])); x0, x1, y0, y1 = map(float, sys.argv[3:7]); want = sys.argv[7] if len(sys.argv) > 7 else "B"
L = {"F": 0, "1": 1, "2": 2, "B": 3}; COL = {0: "#cc3311", 1: "#009988", 2: "#ee7733", 3: "#0077bb"}
fig, ax = plt.subplots(figsize=(16, 16 * (y1 - y0) / (x1 - x0)))
for p in plan["pads"]:
    x, y = p["at"]
    if not (x0 - 2 < x < x1 + 2 and y0 - 2 < y < y1 + 2): continue
    if p["face"] == "TH": ax.add_patch(Circle(p["at"], p["size"][0] / 2, fc="#aa3377", alpha=.5)); continue
    if p["face"] not in want: continue
    ux, uy = p["u"]; ex, ey = uy, -ux; hx, hy = p["size"][0] / 2, p["size"][1] / 2
    ax.add_patch(Polygon([(x + a * hx * ex + b * hy * ux, y + a * hx * ey + b * hy * uy) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], fc=COL[L[p["face"]]], alpha=.35, ec="k", lw=.3))
    if len(sys.argv) > 8: ax.text(x, y, p["ref"] + "." + p["num"], fontsize=4, ha="center")
for net, l, a, b, w in plan["tracks"]:
    if "FB12"[l] not in want.replace("1", "1").replace("2", "2") and {0: "F", 1: "1", 2: "2", 3: "B"}[l] not in want: continue
    if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1: continue
    ax.plot([a[0], b[0]], [a[1], b[1]], lw=w * 72 * 16 / (x1 - x0) / 2.54 * 0.1 * 2.54, color=COL[l], alpha=.8, solid_capstyle="round")
for net, p in plan["vias"]:
    if x0 < p[0] < x1 and y0 < p[1] < y1: ax.add_patch(Circle(p, 0.25, fc="#333", alpha=.6))
for f in plan["failed"]:
    pass
ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.grid(alpha=.2)
fig.savefig(sys.argv[2], dpi=70, bbox_inches="tight")
