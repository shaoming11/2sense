#!/usr/bin/env python3
"""Where do the twelve tails land if the board sits on the forearm just below the wrist? Both hands.

Usage: python3 hardware/glove-model/forearm_model.py        (writes out/forearm_report.txt)

Same frame as glove_model.py: back of a RIGHT hand, mm, origin at the wrist point, y toward the fingers, x toward the
little finger. The forearm is y < 0. The left hand is the right hand mirrored. Everything is [calc] from [est] inputs.

Assumptions, each [est]:
- A flat tail cannot bend edgewise, so each finger tail runs on along its finger's own line (knuckle to metacarpal base) across the wrist.
- The thumb tail runs on along the thumb's base bone. The palm tail comes through the gap between thumb and index (the
  user's tried route), then needs one 45 degree fold to turn toward the wrist; where that fold is made sets its line.
- Bending the wrist forward lengthens the path over the back of the wrist by angle x radius.
Limits fixed before looking at results:
  SIDE 2.0 mm   a tail's line to its socket's centre line (as on the hand board)
  SPARE 5.0 mm  spare tail in the worst case: fist and wrist bent forward, over the parameter sweep
"""
import math, pathlib, sys
import numpy as np
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import glove_model as gm

W = dict(wrist_radius=18.0,      # flexion axis to the skin on the back of the wrist
         wrist_deg=70.0,         # wrist bent forward
         first_row=25.0,         # first socket row, mm below the wrist point (past the wrist bones, on the bracelet)
         row_pitch=9.0)          # socket rows along the arm (a 32 pin socket is 6.9 mm deep)
SWEEP = (("wrist_radius", (14.0, 22.0)), ("wrist_deg", (60.0, 80.0)), ("first_row", (20.0, 30.0)))
SOCKET_W, TAIL_W, SIDE, SPARE = 21.3, 16.5, 2.0, 5.0
out = []
def say(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)


def line_x(K, u, y): return K[0] + (y - K[1]) * u[0] / u[1]


hand, rows = gm.report()
say("Forearm board: where the tails land. Right hand; the left hand is its mirror image.\n")
say("1. Finger tails follow their finger's line across the wrist. x of each line (mm):")
ys = [0.0, -W["first_row"], -W["first_row"] - W["row_pitch"], -W["first_row"] - 2 * W["row_pitch"]]
say("   y =      " + "".join(f"{y:8.0f}" for y in ys))
X = {}
for f in gm.FINGERS:
    h = hand[f]; X[f] = [line_x(h["head"], h["u"], y) for y in ys]
    say(f"   {f:7s} " + "".join(f"{x:8.1f}" for x in X[f]))
at = {f: X[f][1] for f in gm.FINGERS}; order = list(gm.FINGERS)
gaps = [at[order[i + 1]] - at[order[i]] for i in range(3)]
say(f"   at the first row the lines are {', '.join(f'{g:.1f}' for g in gaps)} mm apart. A tail is {TAIL_W} mm wide and a socket {SOCKET_W}.")
say(f"   -> the four finger tails overlap ({at['little'] - at['index'] + TAIL_W:.0f} mm for four tails that need {4 * TAIL_W:.0f} side by side).")
say(f"   -> their sockets cannot share a row, except index and little, which are {at['little'] - at['index']:.1f} mm apart (one socket width is {SOCKET_W}).")

say("\n2. Two-handed slots. Mirror line through the middle of the index and little lines:")
c = (at["index"] + at["little"]) / 2
slots = {"S1": (at["index"] + (2 * c - at["little"])) / 2, "S2": (at["middle"] + (2 * c - at["ring"])) / 2}
slots["S4"] = 2 * c - slots["S1"]; slots["S3"] = 2 * c - slots["S2"]
row_of = {"S1": 0, "S4": 0, "S2": 1, "S3": 2}        # S1 and S4 share the first row (spread 0.5 mm each); S2 and S3 behind
spread = max(0.0, (SOCKET_W + 0.4 - (slots["S4"] - slots["S1"])) / 2); slots["S1"] -= spread; slots["S4"] += spread
say(f"   mirror line x = {c:.2f}; slots S1 {slots['S1']:.1f}, S2 {slots['S2']:.1f}, S3 {slots['S3']:.1f}, S4 {slots['S4']:.1f}; rows: S1 and S4 first, S2 second, S3 third")
fails = []
def check(ok, what):
    say(("   ok    " if ok else "   FAIL  ") + what)
    if not ok: fails.append(what)
RIGHT = {"index": "S1", "middle": "S2", "ring": "S3", "little": "S4"}; LEFT = {"index": "S4", "middle": "S3", "ring": "S2", "little": "S1"}
need = {}
for hname, assign, mir in (("right", RIGHT, False), ("left", LEFT, True)):
    for f, s in assign.items():
        y = -W["first_row"] - row_of[s] * W["row_pitch"]; h = hand[f]
        x = line_x(h["head"], h["u"], y); x = 2 * c - x if mir else x
        check(abs(x - slots[s]) <= SIDE, f"{hname} {f} into {s}: line {abs(x - slots[s]):.1f} mm from the socket's centre line <= {SIDE}")
        need[(hname, f)] = (s, y)

say("\n3. Tail length needed, worst case (fist and wrist bent forward), drive tail. Sense tail: the same plus the distance between its two sockets.")
def lengths(w):
    res = {}
    for (hname, f), (s, y) in need.items():
        h = hand[f]; t = gm.finger_tail(h); yy = -w["first_row"] - row_of[s] * w["row_pitch"]
        K = h["head"]; x = line_x(K, h["u"], yy); run = math.hypot(K[0] - x, K[1] - yy)
        res[(hname, f)] = t["used_to_knuckle"] + t["fist_extra"] + run + math.radians(w["wrist_deg"]) * w["wrist_radius"]
    return res
base = lengths(W); worst = dict(base)
for k, vals in SWEEP:
    for v in vals:
        for key, L in lengths(dict(W, **{k: v})).items(): worst[key] = max(worst[key], L)
for key in sorted(base): say(f"   {key[0]:5s} {key[1]:7s}: {base[key]:6.1f} mm nominal, {worst[key]:6.1f} worst of the wrist sweep   (150 mm today)")
finger_need = max(worst.values())
say(f"   longest finger need {finger_need:.0f} mm; with {SPARE} mm spare -> drive tail {math.ceil((finger_need + SPARE) / 10) * 10} mm")
say(f"   slack to lose the other way (hand flat, wrist bent back {W['wrist_deg']:.0f} degrees): about {max(gm.finger_tail(hand[f])['fist_extra'] for f in gm.FINGERS) + 2 * math.radians(W['wrist_deg']) * W['wrist_radius']:.0f} mm of tail has to bow up or slide.")

say("\n4. Thumb tail: runs on along the thumb's base bone.")
th = hand["thumb"]; d = (th["mcp"] - th["cmc"]) / np.linalg.norm(th["mcp"] - th["cmc"]); back = -d
ang = math.degrees(math.atan2(abs(back[0]), abs(back[1])))
xs = [th["cmc"][0] + (y - th["cmc"][1]) * back[0] / back[1] for y in ys]
say(f"   it crosses the wrist {ang:.0f} degrees off the arm's axis, from the thumb side: x = " + ", ".join(f"{x:.1f} at y {y:.0f}" for x, y in zip(xs, ys)))
say(f"   -> it lies across the finger tails, and its socket must be turned {ang:.0f} degrees. On the left hand it comes from the other side: a mirror pair of thumb sockets stays.")
tl = rows["thumb"]["along_thumb"] + rows["thumb"]["wrap"] + 3.0 + rows["thumb"]["bend_extra"] + math.hypot(xs[1] - th["cmc"][0], ys[1] - th["cmc"][1]) + math.radians(W["wrist_deg"]) * W["wrist_radius"]
say(f"   length needed about {tl:.0f} mm (150 today)")

say("\n5. Palm tail: the user's route through the gap between thumb and index is kept. It arrives on the back of the hand heading across it,")
say("   so it needs ONE new 45 degree fold to turn toward the wrist. This changes the one arrangement that was tried on the user's hand.")
pl = rows["palm"]["used"] - 6.9 - 1.0 - 12.0      # to where it comes over the edge of the hand
run = (gm.BOARD["x0"] - 12.0)                      # x where it comes over
fold_x = c; across = abs(fold_x - run); down = gm.PALM_Y + W["first_row"] + 3 * W["row_pitch"]
say(f"   folded on the mirror line (x = {c:.1f}) it runs down the middle of the back of the hand to one socket that serves both hands:")
say(f"   about {pl:.0f} to the back of the hand + {across:.0f} across + 3 fold + {down:.0f} down + {math.radians(W['wrist_deg']) * W['wrist_radius']:.0f} wrist + 15 thumb movement = {pl + across + 3 + down + math.radians(W['wrist_deg']) * W['wrist_radius'] + 15:.0f} mm (120 today)")
say("   -> one fold flips the tail: the palm pad then has to be mounted the same way round as the finger pads (wide-tail sheet against the glove).")

say("\n6. What this means for the board")
say("   - sockets: 4 finger slots shared by both hands, 2 thumb (mirror pair, turned), 1 palm on the mirror line = 7 pairs. 64 sense inputs = 4 muxes.")
say("   - the sockets stand in rows one behind the other along the arm, and every tail lies over the sockets and tails in front of its own.")
say(f"   - board about {SOCKET_W * 2 + 6:.0f} mm wide (two sockets side by side) and long enough for 4 socket rows, the thumb pair and the module.")
say("\n" + ("ALL CHECKS PASS" if not fails else f"{len(fails)} CHECKS FAIL"))
(HERE / "out").mkdir(exist_ok=True); (HERE / "out/forearm_report.txt").write_text("\n".join(out) + "\n")
