#!/usr/bin/env python3
"""Sketch only (Proposed, not agreed): the board clipped to the cuff of the glove instead of the back of the hand.

Usage: python3 hardware/glove-model/cuff_sketch.py
Writes out/cuff_board.png. Reads glove_model.py and draw.py, changes neither, and does not touch their outputs.

Everything is [calc] from the same [est] hand as glove_model.py. The forearm, the cuff position, the wrist
allowance and the socket positions on the board are [est] or notional: see the EST lines.
"""
import math, pathlib, sys
import numpy as np
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import glove_model as M
import draw as D
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Circle

GLOVE_LEN = 218.0            # src: listing, 21.8 cm, measured flat
HEM = 10.0                   # EST: the cuff band a clip would grip
BOARD_W, BOARD_H = 80.8, 68.0   # src: hardware/glove-board/README.md, the current outline (pockets not drawn)
CLIP_OVERLAP = 8.0           # EST: board edge this far onto the cuff
WRIST_BEND = math.radians(70) * 20.0   # EST: wrist bent 70 degrees toward the palm, tail 20 mm from the joint centre
WRIST_Y = -2.0
LANE = {"palm": -17.0, "thumb": -17.0, "index": 0.0, "middle": 0.0, "ring": 17.0, "little": 17.0}    # two layers of three tails over the wrist
COLX = {"palm": -24.0, "thumb": -24.0, "index": 0.0, "middle": 0.0, "ring": 24.0, "little": 24.0}    # notional sockets: two rows of three
FRONT = ("thumb", "middle", "little")                                                               # front row; the others sit 13 mm behind
THUMB_BASE, THUMB_DIR = np.array([-38.0, 22.0]), np.array([-0.62, 0.78])                             # as drawn by draw.hand_outline


def plen(path): return sum(float(np.linalg.norm(np.array(b) - np.array(a))) for a, b in zip(path, path[1:]))


def main():
    hand, rows = M.report()
    tip_y = max(float((hand[f]["head"] + hand[f]["u"] * hand[f]["tip"])[1]) for f in M.FINGERS)
    cuff = tip_y - GLOVE_LEN                      # glove edge, mm from the model's wrist point
    top = cuff + CLIP_OVERLAP; bot = top - BOARD_H
    tipy = lambda k: top - (9.0 if k in FRONT else 22.0)
    sock = lambda k: dict(pins=32, tip=np.array([COLX[k], tipy(k)]), dir=np.array([0.0, 1.0]))
    paths, need, has = {}, {}, {}
    print(f"longest fingertip {tip_y:.1f} mm from the wrist point; cuff edge at {cuff:.1f}; board {top:.1f} .. {bot:.1f}")
    print("where each finger's straight line (knuckle through the base of its hand bone) lands at the board's top edge:")
    for f in M.FINGERS:
        h = hand[f]; t = rows[f]
        x_land = float(h["head"][0] + h["u"][0] / h["u"][1] * (top - h["head"][1]))
        print(f"  {f:7s} x = {x_land:6.1f}")
        fold = h["head"] + h["u"] * (h["tip"] - (M.PAD[h["pad"]]["tail_centre"] - M.TIP_CURL))
        run = [h["head"], h["base"], np.array([LANE[f], WRIST_Y]), np.array([LANE[f], cuff + HEM]), sock(f)["tip"]]
        paths[f] = [fold] + run
        need[f] = t["used_to_knuckle"] + t["fist_extra"] + plen(run) + WRIST_BEND; has[f] = M.PAD[h["pad"]]["drive"]
    t = rows["thumb"]
    run = [THUMB_BASE, np.array([LANE["thumb"], WRIST_Y]), np.array([LANE["thumb"], cuff + HEM]), sock("thumb")["tip"]]
    paths["thumb"] = [THUMB_BASE + THUMB_DIR * 30.0] + run
    need["thumb"] = t["wrap"] + M.P["fold_extra"] + t["along_thumb"] + t["bend_extra"] + plen(run) + WRIST_BEND; has["thumb"] = M.PAD["thumb"]["drive"]
    edge = np.array([-43.0, M.PALM_Y])            # where the palm tail reaches the back of the hand today
    run = [edge, np.array([-30.0, M.PALM_Y]), np.array([LANE["palm"], 30.0]), np.array([LANE["palm"], WRIST_Y]), np.array([LANE["palm"], cuff + HEM]), sock("palm")["tip"]]
    paths["palm"] = [np.array([-64.0, M.PALM_Y])] + run
    need["palm"] = 15.0 + math.pi * (5.0 + M.P["glove"]) + 12.0 + rows["palm"]["move_extra"] + plen(run) + WRIST_BEND; has["palm"] = M.PAD["palm"]["drive"]
    print("drive tail length, mm: needed at the cuff / drawn today / short by")
    for k in need: print(f"  {k:7s} {need[k]:6.1f} / {has[k]:5.0f} / {need[k] - has[k]:5.1f}")

    fig, ax = plt.subplots(figsize=(11.5, 13), dpi=120)
    arm = [[-26, -4], [26, -4], [33, bot - 25], [-33, bot - 25]]                                     # EST: no forearm data in the model
    ax.add_patch(Polygon(arm, closed=True, fc=D.SKIN, ec="#8a6a55", lw=1))
    for s in D.hand_outline(hand, M): ax.add_patch(Polygon(s, closed=True, fc=D.SKIN, ec="#8a6a55", lw=1))
    aw = lambda y: 26 + 7 * (-4 - y) / (-4 - (bot - 25))                                             # forearm half width at y
    ax.add_patch(Polygon([[-aw(cuff + HEM) - 1.5, cuff + HEM], [aw(cuff + HEM) + 1.5, cuff + HEM], [aw(cuff) + 1.5, cuff], [-aw(cuff) - 1.5, cuff]], closed=True, fc="#ffffff", ec="#555", hatch="///", lw=1, alpha=0.6, zorder=5))
    ax.annotate("glove cuff: the glove ends here [est]", (aw(cuff) + 2, cuff + HEM / 2), (48, cuff + 22), fontsize=9, arrowprops=dict(arrowstyle="-", lw=0.8))
    for k, p in paths.items():
        c = D.COL[k]; a = 0.45 if k in FRONT else 0.75
        for q0, q1 in zip(p, p[1:]): ax.add_patch(Polygon(D.ribbon([q0, q1], M.TAIL_W[32]), closed=True, fc=c, ec="none", alpha=a, zorder=3))
        for q in p[1:-1]: ax.add_patch(Circle(q, M.TAIL_W[32] / 2, fc=c, ec="none", alpha=a, zorder=3))
    ax.add_patch(Rectangle((-BOARD_W / 2, bot), BOARD_W, BOARD_H, fc="#2e7d32", ec="k", alpha=0.45, lw=1.5, zorder=4))
    ax.text(BOARD_W / 2 + 2, bot + 6, f"board, current outline\n{BOARD_W} x {BOARD_H:.0f} mm\n{BOARD_W / 2 - aw(top - 34):.0f} mm past the arm\non each side [est]", fontsize=9, va="bottom")
    for k in paths:
        ax.add_patch(Polygon(M.rect(sock(k)), closed=True, fc="#eeeeee", ec=D.COL[k], lw=1.8, zorder=6))
        ax.text(*np.mean(M.rect(sock(k)), axis=0), k, ha="center", va="center", fontsize=6.5, zorder=7)
    ax.add_patch(Rectangle((-36.3 / 2, bot + 2), 36.3, 28.1, fc="#263238", ec="k", alpha=0.85, zorder=6)); ax.text(0, bot + 16, "MCU module\nUSB-C toward the elbow", color="w", ha="center", va="center", fontsize=8, zorder=7)
    for x in (-30, 30): ax.add_patch(Rectangle((x - 5, top - 5), 10, 13 + HEM - CLIP_OVERLAP, fc="#757575", ec="k", zorder=8))
    ax.annotate("clips onto the cuff\n(Proposed)", (-35, top + 4), (-74, top + 6), fontsize=9, ha="left", va="center", arrowprops=dict(arrowstyle="-", lw=0.8))
    ax.add_patch(Rectangle((-48, top - 38), 96, 9, fc="#111", ec="k", alpha=0.55, zorder=5)); ax.text(-74, top - 33.5, "strap round the\nforearm (Proposed)", fontsize=9, va="center")
    for f in M.FINGERS: ax.add_patch(Circle(hand[f]["head"], 1.2, fc="k", zorder=9))
    ax.plot([-60, 45], [0, 0], "k:", lw=0.9); ax.text(46, 0, "wrist joint: every tail bends here", fontsize=9, va="center")
    ax.plot([-70, -50], [bot - 18, bot - 18], "k-", lw=2); ax.text(-60, bot - 23, "20 mm", ha="center", fontsize=8)
    lines = ["Drive tail length, mm", "needed here / drawn today", ""]
    for k in ("index", "middle", "ring", "little", "thumb", "palm"): lines.append(f"{k:7s} {need[k]:4.0f} / {has[k]:3.0f}   +{need[k] - has[k]:.0f}")
    lines += ["", "Sense tails: 10 mm more, as today.", f"Includes {WRIST_BEND:.0f} mm for the wrist", "bending [est] and the fist slack."]
    ax.text(50, 140, "\n".join(lines), fontsize=10, family="monospace", va="top", bbox=dict(fc="w", ec="#888"))
    ax.text(50, 68, "Six drive tails are 6 x 16.5 = 99 mm\nside by side; the wrist is about 52 mm\n[est]. So they cross it two deep,\nthree abreast (darker = upper layer).\n\nA flat tail cannot turn in its own\nplane: each bend here would be drawn\ninto the new tail outline.\n\nSockets on the board are notional:\ntwo rows of three, not laid out.", fontsize=9, va="top")
    ax.set_title("Board clipped to the glove cuff: back of the right hand, to scale (sketch, Proposed)", fontsize=11)
    ax.set_xlim(-78, 118); ax.set_ylim(bot - 30, 180); ax.set_aspect("equal"); ax.set_xlabel("mm, toward the little finger"); ax.set_ylabel("mm from the wrist point")
    fig.tight_layout(); fig.savefig(HERE / "out" / "cuff_board.png"); plt.close(fig)


if __name__ == "__main__":
    main()
