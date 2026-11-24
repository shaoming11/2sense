"""Socket positions, outline and module position of the two-handed glove board (Proposed).

One board, worn on either hand. Board frame = the glove model's back-of-hand frame for a RIGHT hand, mm:
x toward the little finger, y from the wrist toward the fingers. On a LEFT hand the same board is worn the same way
up, so in this frame the left hand is the right hand mirrored about the line x = CX.

What is mirrored and what is not:
- Finger slots S1..S4 (left to right). Right hand: index, middle, ring, little. Left hand: little, ring, middle, index.
  S1 and S4 are exact mirror images. S2 and S3 sit at different heights (two 21.3 mm sockets 15 mm apart cannot share a row),
  so on the left hand the middle finger's socket is 14.6 mm further from its knuckle than on the right hand.
- Thumb sockets TL and TR and palm sockets PL and PR are exact mirror pairs. A hand uses the pair on its thumb side.
Everything is [calc] from the glove model, which is [calc] from one photo of a right hand and [est] inputs.
"""
import json, math, pathlib

HERE = pathlib.Path(__file__).resolve().parent
MODEL = json.loads((HERE.parent / "glove-model/out/report.json").read_text())
HAND = MODEL["hand"]
CX = -4.3                      # mirror line: halfway between the index/little and middle/ring socket lines of the model [calc]


def mx(p): return (2 * CX - p[0], p[1])          # mirror a point
def mv(v): return (-v[0], v[1])                  # mirror a direction
def unit(v):
    n = math.hypot(*v); return (v[0] / n, v[1] / n)


def line_at_y(K, u, y):
    """Point of the line through K with direction u at height y."""
    t = (y - K[1]) / u[1]; return (K[0] + t * u[0], y)


# ---- finger slots: tail tip (as in the glove model: the end of the tail, 0.4 mm short of the pad row) and direction (toward the mouth)
SLOT_Y = {"S1": 40.65, "S2": 63.9, "S3": 49.3, "S4": 40.65}          # S1/S4: the model's index row. S2: the model's middle row. S3: clear of S4 and S2
RIGHT = {"S1": "index", "S2": "middle", "S3": "ring", "S4": "little"}
LEFT = {"S1": "little", "S2": "ring", "S3": "middle", "S4": "index"}


def _slot(name):
    """Halfway between the right-hand finger's line and the mirrored left-hand finger's line, at the slot's height."""
    fr, fl = HAND[RIGHT[name]], HAND[LEFT[name]]
    ur = unit(fr["u"]); ul = mv(unit(fl["u"]))
    a = line_at_y(fr["head"], ur, SLOT_Y[name]); b = line_at_y(mx(fl["head"]), ul, SLOT_Y[name])
    ang = (math.atan2(ur[0], ur[1]) + math.atan2(ul[0], ul[1])) / 2
    return dict(tip=((a[0] + b[0]) / 2, SLOT_Y[name]), dir=(math.sin(ang), math.cos(ang)))


SLOTS = {n: _slot(n) for n in ("S1", "S2", "S3")}
SLOTS["S4"] = dict(tip=mx(SLOTS["S1"]["tip"]), dir=mv(SLOTS["S1"]["dir"]))       # exact mirror of S1 (the same numbers, to the last digit)

# ---- thumb and palm, thumb-side pair for each hand
_S = {(s["pad"], s["kind"]): s for s in MODEL["sockets"]}
PALM_OUT = 3.5                 # palm socket this far outboard of the model's spot, so the unused one clears the little-finger knuckle
TL = dict(tip=tuple(_S[("thumb", "drive")]["tip"]), dir=unit(_S[("thumb", "drive")]["dir"]))
PALM_DOWN = 0.3                # and this far toward the wrist, so the lanes beside it clear the knuckle pocket (a side offset for the palm tail)
PL = dict(tip=(_S[("palm", "drive")]["tip"][0] - PALM_OUT, _S[("palm", "drive")]["tip"][1] - PALM_DOWN), dir=(-1.0, 0.0))
TR = dict(tip=mx(TL["tip"]), dir=mv(TL["dir"]))
PR = dict(tip=mx(PL["tip"]), dir=mv(PL["dir"]))
SOCKETS = dict(SLOTS, TL=TL, TR=TR, PL=PL, PR=PR)          # eight drive sockets, top face

# ---- outline: mirror-symmetric rectangle with two pockets in the top edge. Each pocket keeps the board POCKET_R away from where a
# little-finger knuckle sits (right hand: right pocket; left hand: left pocket). The corner beyond each pocket stays, because the
# other hand's palm socket is on it. The right-hand board's corner cut came 5.3 mm from that knuckle [calc].
HALF_W = 40.4
X0, X1, Y0, Y1 = CX - HALF_W, CX + HALF_W, 1.0, 69.0
POCKET_R = 5.4
KNUCKLE_R = tuple(HAND["little"]["head"])            # the right hand's little-finger knuckle
def _pocket(K, r):
    """Points of the pocket from its right end to its left end: outside a circle of radius r round K, below the top edge."""
    a0 = math.asin((K[1] - Y1) / r); out = [(K[0] + r * math.cos(a0), Y1)]
    for deg in (-22.5, -45, -67.5, -90, -112.5, -135, -157.5):
        out.append((K[0] + r / math.cos(math.radians(11.25)) * math.cos(math.radians(deg)), K[1] + r / math.cos(math.radians(11.25)) * math.sin(math.radians(deg))))
    return out + [(K[0] - r * math.cos(a0), Y1)]
_pr = _pocket(KNUCKLE_R, POCKET_R)                    # right pocket, right to left
_pl = [mx(p) for p in reversed(_pr)]                 # left pocket, right to left
OUTLINE = [(X0, Y0), (X1, Y0), (X1, Y1)] + _pr + _pl + [(X0, Y1)]          # counter-clockwise from the bottom left

# ---- STM32 module (top face): turned a quarter turn from the right-hand board, USB-C toward the wrist
MCU_XC = CX                    # centre line of the module
MCU_Y0 = 8.3                   # header column j = 0 (the USB end)
MCU_ROW_DX = (-12.7, -10.16, 10.16, 12.7)            # A outer, A inner, B inner, B outer: x offsets from the centre line
MCU_BODY = (MCU_XC - 14.07, MCU_Y0 - 6.97, MCU_XC + 14.07, MCU_Y0 + 27.94 + 1.37)     # x0, y0, x1, y1
