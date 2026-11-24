"""Socket positions, outline and module position of the forearm board (Proposed).

One board, worn on either forearm just below the wrist, held by a printed bracelet. Frame = the glove model's
back-of-hand frame for a RIGHT hand, mm: x toward the little finger, y from the wrist point toward the fingers, so the
forearm is y < 0 and "down the arm" is -y. On a LEFT arm the same board is worn the same way up, so in this frame the left
hand is the right hand mirrored about the line x = CX.

Sockets (top face, mouths toward the wrist):
- four finger slots R1..R4, one behind the other down the arm. The finger tails converge to one bundle at the wrist, so
  every tail lies over the sockets in front of its own. Right hand: R1 index, R2 middle, R3 ring, R4 little.
  Left hand: R1 little, R2 ring, R3 middle, R4 index. (This order keeps each socket nearly in line with the next.)
- PA: the palm, on the mirror line behind the finger rows. One socket serves both hands.
- TL, TR: the thumb, a mirror pair turned to the thumb tail's line. Right hand TL, left hand TR.
Everything is [calc] from the glove model, which is [calc] from one photo of a right hand and [est] inputs.
"""
import json, math, pathlib

HERE = pathlib.Path(__file__).resolve().parent
MODEL = json.loads((HERE.parent / "glove-model/out/report.json").read_text())
HAND = MODEL["hand"]
THUMB = {(s["pad"], s["kind"]): s for s in MODEL["sockets"]}[("thumb", "drive")]       # for the thumb's line only


def unit(v):
    n = math.hypot(*v); return (v[0] / n, v[1] / n)
def line_x(K, u, y): return K[0] + (y - K[1]) * u[0] / u[1]


# ---- rows down the arm: y of each socket's tail tip
ROW_Y = {"R1": -43.0, "R2": -52.0, "R3": -62.5, "R4": -71.5, "PA": -83.5}        # R2 to R3 is 1.5 mm longer: the ribbon between them shifts sideways most
RIGHT = {"R1": "index", "R2": "middle", "R3": "ring", "R4": "little"}
LEFT = {"R1": "little", "R2": "ring", "R3": "middle", "R4": "index"}
# mirror line: where the index and little finger lines are equally far apart at the first row [calc]
_y1 = ROW_Y["R1"]
CX = (line_x(HAND["index"]["head"], HAND["index"]["u"], _y1) + line_x(HAND["little"]["head"], HAND["little"]["u"], _y1)) / 2
def mx(p): return (2 * CX - p[0], p[1])
def mv(v): return (-v[0], v[1])


def _slot(name):
    """Halfway between the right-hand finger's line and the mirrored left-hand finger's line, at the row's height."""
    fr, fl = HAND[RIGHT[name]], HAND[LEFT[name]]; y = ROW_Y[name]
    ur = unit(fr["u"]); ul = mv(unit(fl["u"]))
    a = line_x(fr["head"], ur, y); b = 2 * CX - line_x(fl["head"], unit(fl["u"]), y)
    ang = (math.atan2(ur[0], ur[1]) + math.atan2(ul[0], ul[1])) / 2
    return dict(tip=((a + b) / 2, y), dir=(math.sin(ang), math.cos(ang)))


SOCKETS = {n: _slot(n) for n in ("R1", "R2", "R3", "R4")}
SOCKETS["PA"] = dict(tip=(CX, ROW_Y["PA"]), dir=(0.0, 1.0))
# thumb: on the line of the thumb's base bone, continued across the wrist
_d = unit(THUMB["dir"]); _cmc = (THUMB["tip"][0] - 2.0 * _d[0], THUMB["tip"][1] - 2.0 * _d[1])       # the model puts its tip 2 mm before the base of that bone
THUMB_Y = -30.0
SOCKETS["TL"] = dict(tip=(_cmc[0] + (THUMB_Y - _cmc[1]) * _d[0] / _d[1], THUMB_Y), dir=_d)
SOCKETS["TR"] = dict(tip=mx(SOCKETS["TL"]["tip"]), dir=mv(_d))

# ---- outline: a plain rectangle, mirror-symmetric, with four mounting holes for the bracelet
HALF_W = 29.0
X0, X1, Y1, Y0 = CX - HALF_W, CX + HALF_W, -16.5, -129.0          # Y1: the edge toward the wrist. Y0: toward the elbow
OUTLINE = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
HOLE_D = 2.7                                                       # M2.5 clearance
HOLES = [(CX - 26.0, -19.5), (CX + 26.0, -19.5), (CX - 24.5, -117.0), (CX + 24.5, -117.0)]      # the two wrist-end corners (clear of every tail: the palm tail runs down the centre line), two beside the module
CLAMP_STRIP = 2.5                                                  # nothing but tails within this of the wrist-side edge: the bracelet's tail clamp sits here

# ---- STM32 module (top face), behind the sockets, USB-C toward the elbow
MCU_XC = CX
MCU_Y0 = -120.5                # header column j = 0 (the USB end)
MCU_ROW_DX = (-12.7, -10.16, 10.16, 12.7)            # A outer, A inner, B inner, B outer: x offsets from the centre line
MCU_BODY = (MCU_XC - 14.07, MCU_Y0 - 6.97, MCU_XC + 14.07, MCU_Y0 + 27.94 + 1.37)     # x0, y0, x1, y1
