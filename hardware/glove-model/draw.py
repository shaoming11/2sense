"""Pictures for glove_model.py: a to-scale map of the back of the hand and two 3D views."""
import math, pathlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Circle

COL = {"index": "#1f77b4", "middle": "#2ca02c", "ring": "#9467bd", "little": "#17becf", "thumb": "#d95f02", "palm": "#8c564b"}
SKIN = "#f1d3bd"


def capsule(a, b, w, n=10):
    a, b = np.array(a, float), np.array(b, float); u = (b - a) / np.linalg.norm(b - a); nrm = np.array([-u[1], u[0]]) * w / 2
    arc = [b + math.cos(t) * nrm + math.sin(t) * u * w / 2 for t in np.linspace(0, math.pi, n)]
    return [a - nrm, a + nrm] + arc


def hand_outline(hand, M):
    """Rough back-of-hand shapes in the rest pose: fingers in line with their metacarpals."""
    shapes = []
    k = [hand[f]["head"] for f in M.FINGERS]
    palm = [k[0] + [-9, 2], k[1] + [0, 7], k[2] + [0, 6], k[3] + [8, 2], [34, 6], [26, -4], [-26, -4], [-40, 20]]
    shapes.append(np.array(palm, float))
    for f in M.FINGERS:
        h = hand[f]; shapes.append(np.array(capsule(h["head"] - h["u"] * 4, h["head"] + h["u"] * (h["tip"] - h["w"] / 2), h["w"])))
    t = hand["thumb"]; d = np.array([-0.62, 0.78]); base = np.array([-38.0, 22.0])
    shapes.append(np.array(capsule(base, base + d * 62, 21)))
    return shapes


def board_poly(B):
    return [[B["x0"], B["y0"]], [B["x1"], B["y0"]], [B["x1"], B["cut"][1]], [B["cut"][0], B["y1"]], [B["x0"], B["y1"]]]


def tail_path(hand, sk, M):
    """Centre line of a tail on the back of the hand, from where it arrives to its tip."""
    u = np.array(sk["dir"]); tip = np.array(sk["tip"])
    if sk["pad"] in M.FINGERS:
        h = hand[sk["pad"]]; fold = h["head"] + h["u"] * (h["tip"] - (M.PAD[h["pad"]]["tail_centre"] - M.TIP_CURL))
        return [fold, tip]
    return [tip + u * (34 if sk["pad"] == "thumb" else 30), tip]


def ribbon(path, w):
    a, b = np.array(path[0]), np.array(path[1]); u = (b - a) / np.linalg.norm(b - a); n = np.array([-u[1], u[0]]) * w / 2
    return [a - n, a + n, b + n, b - n]


def back_map(hand, rows, socks, P, OUT, M):
    fig, ax = plt.subplots(figsize=(9, 11), dpi=140)
    for s in hand_outline(hand, M): ax.add_patch(Polygon(s, closed=True, fc=SKIN, ec="#8a6a55", lw=1))
    B = M.BOARD; ax.add_patch(Polygon(board_poly(B), closed=True, fc="#2e7d32", ec="k", alpha=0.35, lw=1.5))
    ax.text(B["x0"] + 2, B["y1"] + 1.5, f"board {B['x1'] - B['x0']:.0f} x {B['y1'] - B['y0']:.0f} mm", fontsize=9)
    m = M.MCU; ax.add_patch(Rectangle((m["x0"], m["y0"]), m["w"], m["h"], fc="#263238", ec="k", alpha=0.75)); ax.text(m["x0"] + m["w"] / 2, m["y0"] + m["h"] / 2, "MCU module\n(top)", color="w", ha="center", va="center", fontsize=8)
    for sk in socks:
        c = COL[sk["pad"]]; w = M.TAIL_W[sk["pins"]]
        ax.add_patch(Polygon(ribbon(tail_path(hand, sk, M), w), closed=True, fc=c, ec=c, alpha=0.30 if sk["kind"] == "drive" else 0.75, lw=0.5))
    for sk in socks:
        top = sk["face"] == "top"
        ax.add_patch(Polygon(M.rect(sk), closed=True, fc="#eeeeee" if top else "none", ec="k", lw=1.2, ls="-" if top else "--", zorder=5))
        ax.text(*np.mean(M.rect(sk), axis=0), f"{sk['pins']}", ha="center", va="center", fontsize=6, zorder=6)
    for f in M.FINGERS:
        h = hand[f]; ax.add_patch(Circle(h["head"], 1.2, fc="k")); ax.text(h["head"][0], h["head"][1] + 3, f, ha="center", fontsize=8)
        tip = h["head"] + h["u"] * h["tip"]; ax.text(tip[0], tip[1] + 3, f"fist slack {rows[f]['slack_fist_drive']:.0f} mm", ha="center", fontsize=7, color=COL[f])
    ax.plot([-60, 60], [0, 0], "k:", lw=0.8); ax.text(40, 1, "wrist", fontsize=8)
    ax.plot([30, 50], [-12, -12], "k-", lw=2); ax.text(40, -16, "20 mm", ha="center", fontsize=8)
    ax.text(-62, 172, "Back of the right hand, to scale.\nSolid boxes: drive sockets, top face.  Dashed: sense sockets, bottom face.\nPale strips: 16.5 mm drive tails.  Dark strips on them: sense tails.", fontsize=8, va="top")
    ax.set_xlim(-65, 55); ax.set_ylim(-20, 175); ax.set_aspect("equal"); ax.set_xlabel("mm, toward the little finger"); ax.set_ylabel("mm from the wrist")
    fig.tight_layout(); fig.savefig(OUT / "back_of_hand.png"); plt.close(fig)


def scene3d(hand, rows, socks, P, OUT, M):
    """A list of simple solids for the 3D viewer: prisms (outline + bottom and top height) and flat quads."""
    T = P["hand_thick"]; zb = T / 2 + P["glove"]; S = []
    prism = lambda poly, z0, z1, color, op=1.0, name="": S.append(dict(kind="prism", poly=[[float(q[0]), float(q[1])] for q in poly], z0=z0, z1=z1, color=color, opacity=op, name=name))
    quad = lambda pts, color, op=1.0: S.append(dict(kind="quad", pts=[[float(v) for v in q] for q in pts], color=color, opacity=op))
    shapes = hand_outline(hand, M)
    prism(shapes[0], -T / 2, T / 2, SKIN, 1, "palm")
    for sh, f in zip(shapes[1:5], M.FINGERS): prism(sh, -hand[f]["d"] / 2, hand[f]["d"] / 2, SKIN, 1, f)
    prism(shapes[5], -11, 11, SKIN, 1, "thumb")
    for f in M.FINGERS:
        h = hand[f]; pad = M.PAD[h["pad"]]; u = h["u"]; n = np.array([-u[1], u[0]]); d = h["d"] / 2 + 1; w = h["w"] / 2 + 1
        a = h["head"] + u * (h["tip"] + M.TIP_CURL - pad["field"]); b = h["head"] + u * h["tip"]
        prism(ribbon([a, b], 15.0), -d - 0.6, -d, COL[f], 1, f + " pad")
        c = h["head"] + u * (h["tip"] - (pad["tail_centre"] - M.TIP_CURL)); side = -1 if f in ("index", "middle") else 1
        ring = [(c + n * side * w * math.sin(t), -d * math.cos(t)) for t in np.linspace(0.45, math.pi, 16)]      # round the side of the finger
        for (p0, z0), (p1, z1) in zip(ring, ring[1:]):
            quad([np.append(p0 - u * 8.25, z0), np.append(p0 + u * 8.25, z0), np.append(p1 + u * 8.25, z1), np.append(p1 - u * 8.25, z1)], COL[f], 0.8)
    y0, y1 = M.PALM_PAD_Y; hw = M.PAD["palm"]["body_w"] / 2
    prism([[-hw, y0], [hw, y0], [hw, y1], [-hw, y1]], -T / 2 - 1.6, -T / 2 - 1, COL["palm"], 1, "palm pad")
    t = hand["thumb"]; dth = np.array([-0.62, 0.78]); base = np.array([-38.0, 22.0])
    prism(ribbon([base + dth * 4, base + dth * 66], 15.0), -12.6, -12, COL["thumb"], 1, "thumb pad")
    z0 = zb + 3.0                                                # underside of the board: room for the sense sockets and tails
    B = M.BOARD; prism(board_poly(B), z0, z0 + 1.6, "#2e7d32", 1, "board")
    m = M.MCU; prism([[m["x0"], m["y0"]], [m["x0"] + m["w"], m["y0"]], [m["x0"] + m["w"], m["y0"] + m["h"]], [m["x0"], m["y0"] + m["h"]]], z0 + 1.6 + 8.5, z0 + 1.6 + 10.1, "#263238", 1, "MCU module")
    for sk in socks:
        top = sk["face"] == "top"; zz = (z0 + 1.6, z0 + 3.6) if top else (z0 - 2.0, z0)
        prism(M.rect(sk), zz[0], zz[1], "#f5f5f5" if top else "#9e9e9e", 1, f"{sk['pad']} {sk['kind']} socket")
        path = tail_path(hand, sk, M); wtail = M.TAIL_W[sk["pins"]]; r = ribbon(path, wtail)
        zs = hand[sk["pad"]]["d"] / 2 + 1.2 if sk["pad"] in M.FINGERS else zb + 0.3     # where the tail starts on the back
        ze = zz[0] + 0.6 if top else zz[0] + 1.0
        if sk["pad"] in M.FINGERS:                                # down the finger at finger height, then up (or under) to the socket
            h = hand[sk["pad"]]; knuckle = h["head"]; rr = ribbon([path[0], knuckle], wtail); r2 = ribbon([knuckle, path[1]], wtail)
            quad([np.append(rr[0], zs), np.append(rr[1], zs), np.append(rr[2], zb + 0.5), np.append(rr[3], zb + 0.5)], COL[sk["pad"]], 0.85 if sk["kind"] == "drive" else 1)
            quad([np.append(r2[0], zb + 0.5), np.append(r2[1], zb + 0.5), np.append(r2[2], ze), np.append(r2[3], ze)], COL[sk["pad"]], 0.85 if sk["kind"] == "drive" else 1)
        else:
            quad([np.append(r[0], zs), np.append(r[1], zs), np.append(r[2], ze), np.append(r[3], ze)], COL[sk["pad"]], 0.85 if sk["kind"] == "drive" else 1)
    return S


def viewer(scene, OUT):
    import json
    html = (pathlib.Path(__file__).resolve().parent / "viewer_template.html").read_text().replace("/*SCENE*/[]", json.dumps(scene))
    (OUT / "glove_3d.html").write_text(html)


def all(hand, rows, socks, P, OUT, M):
    back_map(hand, rows, socks, P, OUT, M); viewer(scene3d(hand, rows, socks, P, OUT, M), OUT)
