#!/usr/bin/env python3
"""Turn plan.json (written by plan.py) into touchy-forearm-board.kicad_pcb.

Run with KiCad's bundled Python:
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 gen_board.py

Every pad, track and via comes from plan.json; this script adds nothing but the two inner planes and the outline.
Top view of the board = back of the hand; x toward the little finger, y toward the fingers (KiCad's y axis is flipped here).
"""
import json, math, os, sys
import pcbnew
from pcbnew import VECTOR2I, FromMM

HERE = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open(os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else "plan.json")))
OUT = os.path.join(HERE, os.environ.get("BOARD_OUT", "touchy-forearm-board.kicad_pcb"))      # BOARD_OUT, ZONE_MIN: for the plane-neck test in build.sh
xs = [p[0] for p in plan["outline"]]; ys = [p[1] for p in plan["outline"]]
OX, OY, YTOP = 30.0 - min(xs), 30.0, max(ys)
def K(p): return VECTOR2I(FromMM(OX + p[0]), FromMM(OY + YTOP - p[1]))

board = pcbnew.BOARD(); board.SetCopperLayerCount(4)
LAYER = {0: pcbnew.F_Cu, 1: pcbnew.In1_Cu, 2: pcbnew.In2_Cu, 3: pcbnew.B_Cu}
nets = {}
def net(name):
    if not name: return None
    if name not in nets:
        ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); nets[name] = ni
    return nets[name]

# footprints: one per reference, pads exactly as planned
fps = {}
def fp_for(ref, value):
    if ref not in fps:
        fp = pcbnew.FOOTPRINT(board); fp.SetReference(ref); fp.SetValue(value or ref)
        fp.Reference().SetVisible(False); fp.Value().SetVisible(False); board.Add(fp); fps[ref] = fp
    return fps[ref]
PARTVAL = {q["ref"]: q["value"] for q in plan["parts"]}; PARTVAL["A1"] = "WeAct STM32G431CBU6 core board (2x 2x12 socket)"
first = {}
for p in plan["pads"]:
    fp = fp_for(p["ref"], p.get("value") or PARTVAL.get(p["ref"], ""))
    if p["ref"] not in first: first[p["ref"]] = p["at"]; fp.SetPosition(K(p["at"]))
    if p["face"] == "B" and fp.GetLayer() != pcbnew.B_Cu: fp.SetLayer(pcbnew.B_Cu)
    pad = pcbnew.PAD(fp); pad.SetNumber(p["num"])
    if p["face"] == "TH":
        pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH); pad.SetLayerSet(pcbnew.PAD.PTHMask())
        pad.SetDrillSize(VECTOR2I(FromMM(1.0), FromMM(1.0))); pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetSize(VECTOR2I(FromMM(p["size"][0]), FromMM(p["size"][0])))
    else:
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD); ls = pcbnew.LSET()
        for l in ((pcbnew.F_Cu, pcbnew.F_Paste, pcbnew.F_Mask) if p["face"] == "F" else (pcbnew.B_Cu, pcbnew.B_Paste, pcbnew.B_Mask)): ls.AddLayer(l)
        pad.SetLayerSet(ls); pad.SetShape(pcbnew.PAD_SHAPE_RECT)
        pad.SetSize(VECTOR2I(FromMM(p["size"][0]), FromMM(p["size"][1])))          # size = (across, along u)
        ux, uy = p["u"]; pad.SetOrientationDegrees(math.degrees(math.atan2(-ux, uy)))  # turn the pad's long axis from "up" to u
    pad.SetPosition(K(p["at"]))
    n = net(p["net"])
    if n: pad.SetNet(n)
    fp.Add(pad)

# tidy the plan: fold the router's sub-0.06 mm lead-in stubs into their neighbours, and merge same-net vias that sit too close together
tracks = [list(t) for t in plan["tracks"]]
def same(p, q): return abs(p[0] - q[0]) < 1e-6 and abs(p[1] - q[1]) < 1e-6
tracks = [t for t in tracks if math.hypot(t[2][0] - t[3][0], t[2][1] - t[3][1]) >= 0.06]      # their neighbours' ends overlap the same copper
R = plan["rules"]; vias = []
for name, p in plan["vias"]:
    near = [q for n2, q in vias if n2 == name and math.hypot(p[0] - q[0], p[1] - q[1]) < R["via"] + 0.25]
    if near:
        if math.hypot(p[0] - near[0][0], p[1] - near[0][1]) > 1e-6:
            for L in (0, 3):
                if any(t[0] == name and t[1] == L and (math.hypot(t[2][0] - p[0], t[2][1] - p[1]) < 0.11 or math.hypot(t[3][0] - p[0], t[3][1] - p[1]) < 0.11) for t in tracks):
                    tracks.append([name, L, p, near[0], R["trace"]])
        continue
    vias.append((name, p))
# a top-face stub that runs on past its via is cut back to the via
def seg_d(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]; L2 = ax * ax + ay * ay
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / L2)); return math.hypot(p[0] - a[0] - t * ax, p[1] - a[1] - t * ay)
padpts = {}
for p in plan["pads"]: padpts.setdefault(p["net"], []).append(p["at"])
for t in tracks:
    if t[1] != 0 or not t[0].startswith("DRV"): continue
    for end in (2, 3):
        e = t[end]
        if any(math.hypot(e[0] - q[0], e[1] - q[1]) < 0.7 for q in padpts.get(t[0], [])): continue
        if any(o is not t and o[0] == t[0] and o[1] == 0 and min(math.hypot(e[0] - o[2][0], e[1] - o[2][1]), math.hypot(e[0] - o[3][0], e[1] - o[3][1])) < 0.05 for o in tracks): continue
        on = [q for n2, q in vias if n2 == t[0] and seg_d(q, t[2], t[3]) < 0.02 and math.hypot(e[0] - q[0], e[1] - q[1]) > 0.02]
        if on: t[end] = min(on, key=lambda q: math.hypot(e[0] - q[0], e[1] - q[1]))
for name, layer, a, b, w in tracks:
    t = pcbnew.PCB_TRACK(board); t.SetStart(K(a)); t.SetEnd(K(b)); t.SetWidth(FromMM(w)); t.SetLayer(LAYER[layer]); t.SetNet(net(name)); board.Add(t)
for name, p in vias:
    v = pcbnew.PCB_VIA(board); v.SetPosition(K(p)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetWidth(pcbnew.F_Cu, FromMM(R["via"])); v.SetDrill(FromMM(R["drill"])); v.SetNet(net(name)); board.Add(v)

# mounting holes: unplated
for k, (hx, hy, hd) in enumerate(plan.get("holes", [])):
    fp = pcbnew.FOOTPRINT(board); fp.SetReference(f"H{k + 1}"); fp.SetValue("mounting hole M2.5"); fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
    fp.SetPosition(K((hx, hy))); board.Add(fp)
    pad = pcbnew.PAD(fp); pad.SetNumber(""); pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH); pad.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE); pad.SetSize(VECTOR2I(FromMM(hd), FromMM(hd))); pad.SetDrillSize(VECTOR2I(FromMM(hd), FromMM(hd))); pad.SetPosition(K((hx, hy))); fp.Add(pad)

# outline
pts = plan["outline"]
for a, b in zip(pts, pts[1:] + pts[:1]):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(K(a)); s.SetEnd(K(b)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(FromMM(0.1)); board.Add(s)

# inner planes: GND on inner 1, 3.3 V on inner 2 (the drive joins run through them)
def zone(name, layer):
    z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(net(name)); o = z.Outline(); o.NewOutline()
    for p in pts: o.Append(K(p).x, K(p).y)
    z.SetLocalClearance(FromMM(0.2)); z.SetMinThickness(FromMM(float(os.environ.get("ZONE_MIN", "0.15")))); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS); board.Add(z)
zone("GND", pcbnew.In1_Cu); zone("+3V3", pcbnew.In2_Cu)

ds = board.GetDesignSettings()
ds.m_MinClearance = FromMM(R["clear"]); ds.m_TrackMinWidth = FromMM(R["trace"]); ds.m_ViasMinSize = FromMM(R["via"]); ds.m_MinThroughDrill = FromMM(R["drill"])
ds.m_ViasMinAnnularWidth = FromMM(0.15); ds.m_HoleClearance = FromMM(0.15); ds.m_HoleToHoleMin = FromMM(0.25); ds.m_CopperEdgeClearance = FromMM(0.3)
ds.SetBoardThickness(FromMM(1.6))
nc = ds.m_NetSettings.GetDefaultNetclass()
nc.SetClearance(FromMM(R["clear"])); nc.SetTrackWidth(FromMM(R["trace"])); nc.SetViaDiameter(FromMM(R["via"])); nc.SetViaDrill(FromMM(R["drill"]))

pcbnew.ZONE_FILLER(board).Fill(board.Zones()); board.BuildConnectivity(); pcbnew.SaveBoard(OUT, board)
print("saved", OUT, "footprints", len(fps), "tracks", len(tracks), "vias", len(vias), "nets", len(nets), "unrouted in the plan:", len(plan["failed"]))
