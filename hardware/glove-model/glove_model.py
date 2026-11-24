#!/usr/bin/env python3
"""3D model of the glove: hand, sensor pads, the twelve tails and the board.

Usage: python3 hardware/glove-model/glove_model.py
Writes out/report.json, out/back_of_hand.png (1 px = 0.1 mm map) and out/view_*.png.

Everything here is [calc] from [est] inputs: the hand comes from one camera photo
(scripts/hand_measure.html, card held on the palm), not from a ruler. Parameters
marked EST below were not measured at all. Nothing in the pad designs is changed.
"""
import json, math, pathlib, sys
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"

# ---------------------------------------------------------------- inputs
# 21 MediaPipe hand points from the photo with the card on the palm (pixels), right hand, palm view.
LM = [[625.9,803.7],[737.4,754.4],[823.6,665.4],[866.7,564.5],[918.7,496.2],[750.7,512.6],[764.7,387],[770.8,309.6],[774.4,241.9],
      [673.3,503.9],[664.6,369.4],[661.7,282.6],[654.8,215],[603.9,519.4],[590.1,398.7],[587.7,317.8],[585.2,252.2],
      [538.5,554.8],[501.1,466.2],[482,405.6],[473.5,346.9]]
TIP_EDGE = {"index": [775.6,220.9], "middle": [652,187.1], "ring": [584.6,236.2], "little": [469.6,320.2], "thumb": [925.3,487.5]}
WIDTH_PX = {"index": 55.9, "middle": 55.9, "ring": 55.9, "little": 47.8, "thumb": 69.7}     # at the last joint, horizontal
MM_X, MM_Y = 85.6 / 331.0, 53.98 / 193.6     # card long side across (read by eye), short side up-down (dragged dots)

P = dict(                      # EST: never measured
    scale=1.0,                 # multiplies every hand dimension (sweep 0.95..1.05)
    depth_ratio=0.85,          # finger depth / finger width
    glove=1.0,                 # glove fabric + pad under the tail, mm
    fold_extra=3.0,            # strip used up by one diagonal fold made round a 2 mm former
    pip_deg=100.0, mcp_deg=85.0,          # joint angles in a fist
    mcp_radius=12.0,           # knuckle joint centre to the skin on the back
    hand_thick=26.0,           # palm thickness
    base_span=0.62,            # metacarpal bases span this fraction of the knuckle span (they fan toward the wrist)
    base_up=14.0,              # metacarpal bases sit this far above the wrist point
    thumb_base_w=24.0, thumb_base_d=22.0,
)
# Pads (generator output, src: derived-layout.json / summary.json)
PAD = {  # field length, how far the tail centre is from the fingertip end of the field, tail start round the finger
    "long":  dict(field=78.5, tail_centre=39.25, start_round=14.7, drive=150.0, sense=160.0),
    "short": dict(field=68.5, tail_centre=34.25, start_round=14.7, drive=150.0, sense=160.0),
    "thumb": dict(field=78.5, tail_centre=39.25, start_round=14.7, drive=150.0, sense=160.0),  # the thumb wears a long finger pad (2026-11-23)
    "palm":  dict(body_len=77.4, body_w=105.3, drive=120.0, sense=130.0),    # the 25 x 16 pad turned a quarter turn, as the user tapes it: 105.3 mm across the palm, tail toward the thumb
}
TIP_CURL = 5.0                                   # field runs this far past the fingertip
TAIL_W = {32: 16.5, 16: 8.5, 8: 4.5}
SOCKET = {32: (21.3, 6.9), 16: (13.85, 7.2), 8: (10.0, 6.0)}   # width x depth of the footprint. 32, 16: src gen_board.py. 8: EST, part not chosen
FINGERS = {"index": (5, 6, 7, 8, "long"), "middle": (9, 10, 11, 12, "long"), "ring": (13, 14, 15, 16, "long"), "little": (17, 18, 19, 20, "short")}


def build(p=P):
    s = p["scale"]
    # back-of-hand coordinates, mm: origin at the wrist point, Y toward the fingers, X toward the little finger
    # (the photo is the palm of a right hand, so the back view is its mirror image)
    def mm(pt): return np.array([-(pt[0] - LM[0][0]) * MM_X, (LM[0][1] - pt[1]) * MM_Y]) * s
    L = [mm(q) for q in LM]
    dist = lambda a, b: float(np.linalg.norm(np.array(a) - np.array(b)))
    hand = {}
    heads = {f: L[v[0]] for f, v in FINGERS.items()}
    xs = [heads[f][0] for f in FINGERS]; cx = (min(xs) + max(xs)) / 2
    for f, (mcp, pip, dip, tip, pad) in FINGERS.items():
        end = mm(TIP_EDGE[f])
        w = WIDTH_PX[f] * MM_X * s + 1.5                      # middle segment is a little wider than the last joint
        d = w * p["depth_ratio"]
        base = np.array([cx + (heads[f][0] - cx) * p["base_span"], p["base_up"]])
        u = (heads[f] - base) / dist(heads[f], base)          # metacarpal direction, wrist to knuckle
        hand[f] = dict(head=heads[f], base=base, u=u, w=w, d=d, pad=pad,
                       tip=dist(L[mcp], L[pip]) + dist(L[pip], L[dip]) + dist(L[dip], L[tip]) + dist(L[tip], end),   # knuckle to fingertip
                       pip=dist(L[mcp], L[pip]), dip=dist(L[mcp], L[pip]) + dist(L[pip], L[dip]))
    hand["wrist"] = np.zeros(2)
    tw = WIDTH_PX["thumb"] * MM_X * s + 1.5
    hand["thumb"] = dict(cmc=L[1], mcp=L[2], ip=L[3], tip=mm(TIP_EDGE["thumb"]), w=tw, d=tw * p["depth_ratio"],
                         to_ip=dist(L[3], L[4]) + dist(L[4], mm(TIP_EDGE["thumb"])), to_mcp=dist(L[2], L[3]) + dist(L[3], L[4]) + dist(L[4], mm(TIP_EDGE["thumb"])),
                         length=dist(L[1], L[2]) + dist(L[2], L[3]) + dist(L[3], L[4]) + dist(L[4], mm(TIP_EDGE["thumb"])))
    return hand


def finger_tail(h, p=P):
    """Where a finger pad's tail goes, as lengths along the strip (mm)."""
    pad = PAD[h["pad"]]; g = p["glove"]; w, d = h["w"] + 2 * g, h["d"] + 2 * g
    circ = 2 * (w - d) + math.pi * d                          # stadium cross-section
    wrap = circ / 2 - pad["start_round"]                      # from where the tail leaves the pad to the middle of the back
    centre_from_tip = pad["tail_centre"] - TIP_CURL
    along_finger = h["tip"] - centre_from_tip                 # from the fold to the knuckle
    pip_r = h["d"] / 2 + 1.0 + g                              # joint centre to the back of the finger
    fist = math.radians(p["pip_deg"]) * pip_r + math.radians(p["mcp_deg"]) * (p["mcp_radius"] + g)
    used = wrap + p["fold_extra"] + along_finger
    return dict(wrap=wrap, fold=p["fold_extra"], along_finger=along_finger, fist_extra=fist, used_to_knuckle=used,
                tail_on_segment=(centre_from_tip - TAIL_W[32] / 2, centre_from_tip + TAIL_W[32] / 2),
                joints_from_tip=(h["tip"] - h["dip"], h["tip"] - h["pip"]),
                reach_flat={k: pad[k] - used for k in ("drive", "sense")},
                reach_fist={k: pad[k] - used - fist for k in ("drive", "sense")})


# ---------------------------------------------------------------- the proposed board
# Tail tip, mm behind the knuckle, along the metacarpal. Staggered, because the knuckles are 18 to 20 mm apart and a
# 32 pin socket is 21.3 mm wide. The palm tail arrives on the thumb-side edge level with the index finger's sockets,
# so the index sockets sit furthest back.
ROW = {"middle": 21.0, "ring": 33.0, "index": 41.0, "little": 33.0}
SENSE_BEHIND = 10.0                                                    # sense socket further along the same line


BOARD = dict(x0=-43.0, x1=36.0, y0=1.0, y1=69.0, cut=(16.0, 45.0))     # back-of-hand mm, see build(). cut: the corner over the little-finger knuckle is taken off, from (cut x, y1) to (x1, cut y)
MCU = dict(x0=-8.0, y0=2.0, w=36.3, h=28.1)                           # WeAct module, top face. src: rev1-reader README
PALM_Y = 57.5                                                          # where the palm tails cross the board's thumb-side edge
THUMB_BEFORE_BASE = 2.0                                                # thumb drive tail tip, mm short of the base of the thumb bone, along that bone
PALM_PAD_Y = (21.6, 99.0)                                              # palm pad on the palm, mm from the wrist: top edge 5 mm below the finger creases


def rect(s):
    """Footprint corners of a socket: the tail tip sits 1 mm short of the back wall, the mouth faces where the tail comes from."""
    w, d = SOCKET[s["pins"]]; u = np.array(s["dir"]); n = np.array([-u[1], u[0]]); t = np.array(s["tip"])
    return [t - u * 1.0 - n * w / 2, t - u * 1.0 + n * w / 2, t + u * (d - 1.0) + n * w / 2, t + u * (d - 1.0) - n * w / 2]


def overlap(a, b):
    for poly in (a, b):
        for i in range(4):
            e = poly[(i + 1) % 4] - poly[i]; ax = np.array([-e[1], e[0]])
            pa = [float(ax @ q) for q in a]; pb = [float(ax @ q) for q in b]
            if max(pa) <= min(pb) + 1e-9 or max(pb) <= min(pa) + 1e-9: return False
    return True


def layout(hand, p=P):
    """Drive sockets on the top face, sense sockets on the bottom face 10 mm further along the same tail."""
    socks = []
    for f in FINGERS:
        h = hand[f]; u = h["u"]
        for kind, pins, extra in (("drive", 32, 0.0), ("sense", 8, SENSE_BEHIND)):
            socks.append(dict(pad=f, kind=kind, pins=pins, face="top" if kind == "drive" else "bottom", tip=h["head"] - u * (ROW[f] + extra), dir=u))
    # palm: its tail comes across from the thumb-side edge. dir points back the way the tail came.
    d = np.array([-1.0, 0.0])
    for kind, pins, extra in (("drive", 32, 0.0), ("sense", 16, SENSE_BEHIND)):
        socks.append(dict(pad="palm", kind=kind, pins=pins, face="top" if kind == "drive" else "bottom", tip=np.array([BOARD["x0"], PALM_Y]) - d * (SOCKET[32][1] + 1.0 + extra), dir=d))
    # thumb: a finger pad, so its tail runs down the back of the thumb's base bone and can only arrive along that line
    th = hand["thumb"]; d = (th["mcp"] - th["cmc"]) / np.linalg.norm(th["mcp"] - th["cmc"])
    for kind, pins, extra in (("drive", 32, 0.0), ("sense", 8, SENSE_BEHIND)):
        socks.append(dict(pad="thumb", kind=kind, pins=pins, face="top" if kind == "drive" else "bottom", tip=th["cmc"] + d * (THUMB_BEFORE_BASE - extra), dir=d))
    clashes = []
    mcu = [np.array(q) for q in ((MCU["x0"], MCU["y0"]), (MCU["x0"] + MCU["w"], MCU["y0"]), (MCU["x0"] + MCU["w"], MCU["y0"] + MCU["h"]), (MCU["x0"], MCU["y0"] + MCU["h"]))]
    for i, a in enumerate(socks):
        for b in socks[i + 1:]:
            if a["face"] == b["face"] and overlap(rect(a), rect(b)): clashes.append((a["pad"], a["kind"], b["pad"], b["kind"]))
        if a["face"] == "top" and overlap(rect(a), mcu): clashes.append((a["pad"], a["kind"], "MCU", ""))
        cx, cy = BOARD["cut"]; edge = lambda x: BOARD["y1"] - max(0.0, x - cx) * (BOARD["y1"] - cy) / (BOARD["x1"] - cx)     # top edge with the corner cut
        out = [q for q in rect(a) if not (BOARD["x0"] - 1e-6 <= q[0] <= BOARD["x1"] + 1e-6 and BOARD["y0"] - 1e-6 <= q[1] <= edge(q[0]) + 1e-6)]
        if out: clashes.append((a["pad"], a["kind"], "off the board by", round(float(max(max(BOARD["x0"] - q[0], q[0] - BOARD["x1"], BOARD["y0"] - q[1], q[1] - edge(q[0])) for q in out)), 1)))
    return socks, clashes


def report(p=P):
    hand = build(p); rows = {}
    for f in FINGERS:
        t = finger_tail(hand[f], p)
        for kind, extra in (("drive", 0.0), ("sense", SENSE_BEHIND)):
            need = ROW[f] + extra
            t[f"slack_fist_{kind}"] = t["reach_fist"][kind] - need
            t[f"slack_flat_{kind}"] = t["reach_flat"][kind] - need
        rows[f] = t
    # thumb: same as a finger. Tail off the middle of one long side, round to the back of the thumb, one fold,
    # down the back of the thumb past its two joints and along the bone at its base, then across to the board.
    th = hand["thumb"]; g = p["glove"]; pad = PAD["thumb"]; w, d = th["w"] + 2 * g, th["d"] + 2 * g
    wrap = (2 * (w - d) + math.pi * d) / 2 - pad["start_round"]
    centre_from_tip = pad["tail_centre"] - TIP_CURL
    along = th["length"] - centre_from_tip                       # from the fold to the base of the thumb
    to_board = 15.0                                              # EST: from the base of the thumb to the board edge
    bend = math.radians(80) * (th["d"] / 2 + 1.0 + g) + math.radians(50) * (11.0 + g)     # EST: thumb joints bent
    used = wrap + p["fold_extra"] + along + to_board + SOCKET[32][1] + 1.0
    rows["thumb"] = dict(wrap=wrap, along_thumb=along, used=used, bend_extra=bend, tail_on_thumb=(centre_from_tip - TAIL_W[32] / 2, centre_from_tip + TAIL_W[32] / 2),
                         thumb_joint_from_tip=th["to_ip"], thumb_base_joint_from_tip=th["to_mcp"], pad_covers_to=pad["field"] - TIP_CURL,
                         slack_fist_drive=pad["drive"] - used - bend, slack_flat_drive=pad["drive"] - used,
                         slack_fist_sense=pad["sense"] - used - bend - SENSE_BEHIND, slack_flat_sense=pad["sense"] - used - SENSE_BEHIND)
    # palm: the pad is turned so its tail points at the thumb; the tail passes through the gap between thumb and index finger, no fold
    to_gap, web_thick, to_board = 15.0, 10.0, 12.0             # EST: pad edge to the gap, thickness of the web of skin, gap to the board edge
    used = to_gap + math.pi * (web_thick / 2 + g) + to_board + SOCKET[32][1] + 1.0
    move = 15.0                                                # EST: allowance for the thumb opening and closing the gap
    rows["palm"] = dict(used=used, move_extra=move, slack_fist_drive=PAD["palm"]["drive"] - used - move, slack_flat_drive=PAD["palm"]["drive"] - used,
                        slack_fist_sense=PAD["palm"]["sense"] - used - move - SENSE_BEHIND, slack_flat_sense=PAD["palm"]["sense"] - used - SENSE_BEHIND)
    return hand, rows


def sweep():
    out = {}
    for name, vals in (("scale", (0.95, 1.05)), ("glove", (0.5, 2.0)), ("depth_ratio", (0.75, 0.95)), ("pip_deg", (85, 110)), ("mcp_deg", (70, 95)), ("mcp_radius", (10, 14)), ("fold_extra", (1, 6))):
        for v in vals:
            q = dict(P); q[name] = v; _, r = report(q)
            for k, t in r.items():
                for kind in ("drive", "sense"):
                    key = f"{k}_{kind}"; s = t[f"slack_fist_{kind}"]
                    lo, hi = out.get(key, (s, s)); out[key] = (min(lo, s), max(hi, s))
    return out


def main():
    OUT.mkdir(exist_ok=True)
    hand, rows = report(); sw = sweep()
    socks, clashes = layout(hand)
    print("hand (mm): knuckle positions on the back, X toward the little finger, Y from the wrist")
    for f in FINGERS:
        h = hand[f]; print(f"  {f:7s} knuckle ({h['head'][0]:6.1f},{h['head'][1]:5.1f})  knuckle-to-tip {h['tip']:5.1f}  width {h['w']:4.1f} depth {h['d']:4.1f}")
    ks = [hand[f]["head"] for f in FINGERS]
    print("  knuckle spacing:", [round(float(np.linalg.norm(ks[i + 1] - ks[i])), 1) for i in range(3)], "socket width", SOCKET[32][0], "tail width", TAIL_W[32])
    print("\nfinger tails (mm)")
    for f in FINGERS:
        t = rows[f]
        print(f"  {f:7s} wrap {t['wrap']:4.1f} + fold {t['fold']:.0f} + along finger {t['along_finger']:4.1f} = {t['used_to_knuckle']:5.1f} to the knuckle; fist needs +{t['fist_extra']:4.1f}")
        print(f"          tail sits {t['tail_on_segment'][0]:.1f}-{t['tail_on_segment'][1]:.1f} mm from the tip; last joint at {t['joints_from_tip'][0]:.1f}, middle joint at {t['joints_from_tip'][1]:.1f}")
        print(f"          drive tip can be up to {t['reach_fist']['drive']:5.1f} behind the knuckle in a fist ({t['reach_flat']['drive']:5.1f} hand flat); proposed {ROW[f]:.0f}")
    print("\nslack at the proposed sockets, mm: fist / flat, and the range of the fist figure over the parameter sweep")
    for k in list(FINGERS) + ["thumb", "palm"]:
        for kind in ("drive", "sense"):
            t = rows[k]; lo, hi = sw[f"{k}_{kind}"]
            print(f"  {k:7s} {kind:5s} fist {t[f'slack_fist_{kind}']:6.1f}  flat {t[f'slack_flat_{kind}']:6.1f}   sweep {lo:6.1f} .. {hi:6.1f}")
    print("\nthumb:", {k: (round(v, 1) if not isinstance(v, tuple) else tuple(round(x, 1) for x in v)) for k, v in rows["thumb"].items()})
    print("palm:", {k: round(v, 1) for k, v in rows["palm"].items()})
    print("\nboard", BOARD, "=", BOARD["x1"] - BOARD["x0"], "x", BOARD["y1"] - BOARD["y0"], "mm; clashes:", clashes or "none")
    def gap(a, b):                                             # smallest distance between two socket footprints
        seg = lambda p, q, r: float(np.linalg.norm(r - (p + np.clip(((r - p) @ (q - p)) / ((q - p) @ (q - p)), 0, 1) * (q - p))))
        return min(min(seg(P1[i], P1[(i + 1) % 4], v) for i in range(4)) for P1, P2 in ((rect(a), rect(b)), (rect(b), rect(a))) for v in P2)
    gaps = sorted((gap(a, b), a["pad"] + " " + a["kind"], b["pad"] + " " + b["kind"]) for i, a in enumerate(socks) for b in socks[i + 1:] if a["face"] == b["face"])
    print("  smallest gaps between sockets on the same face:", [(round(g, 1), x, y) for g, x, y in gaps[:3]])
    print("  board top edge is", [round(float(hand[f]["head"][1] - BOARD["y1"]), 1) for f in ("index", "middle", "ring")], "mm behind the index, middle, ring knuckles")
    for sk in socks: print(f"  {sk['pad']:7s} {sk['kind']:5s} {sk['pins']:2d} pin {sk['face']:6s} tail tip at ({sk['tip'][0]:6.1f},{sk['tip'][1]:5.1f})")
    js = lambda o: o.tolist() if isinstance(o, np.ndarray) else o
    (OUT / "report.json").write_text(json.dumps(dict(params=P, rows=rows, sweep_fist_slack=sw, sockets=socks,
        hand={f: {k: js(v) for k, v in hand[f].items()} for f in FINGERS}), default=js, indent=1))
    try:
        import draw
        draw.all(hand, rows, socks, P, OUT, sys.modules[__name__])
    except ImportError:
        pass


if __name__ == "__main__":
    sys.path.insert(0, str(HERE)); main()
