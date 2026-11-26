"""Forearm bracelet for the touchy forearm board, as a Fusion script (Proposed, never printed or worn).

Run inside Fusion (Utilities > Add-Ins > Scripts, or through Fusion's MCP server). It builds two bodies in the active
design and writes bracelet.step, tray.stl and tail-guide-bar.stl next to OUT_DIR.

Frame, mm: x across the arm (board 0..BW), y along the arm (0 = the board's elbow-side edge, BL = its wrist-side edge),
z up from the skin. Board numbers come from hardware/forearm-board/sym.py [calc]; everything else is [est].
"""
import adsk.core, adsk.fusion, math, os

OUT_DIR = "@OUT_DIR@"
BW, BL, BT = 58.0, 112.5, 1.6            # board width, length, thickness [calc: sym.py outline; 1.6 mm board]
HOLES = [(2.8, 109.7), (55.2, 109.7), (4.5, 12.0), (53.5, 12.0)]     # mounting holes, 3.2 mm, M3 [calc: sym.HOLES]
CLR, WALL, FLOOR = 0.4, 2.0, 2.0         # board-to-wall gap, wall, floor [est]
GAP = 4.0                                # under the board: sense sockets 1.5 mm, tails lying on them, header pin ends [est]
POST_R, PILOT_D, BAR_HOLE_D = 3.25, 3.4, 3.4      # posts under the holes; M3 clearance holes all the way through (machine screws into nuts) [est]
NUT_AF, NUT_DEPTH = 5.7, 2.6             # hex pocket in the underside for an M3 nut: 5.5 mm across flats, 2.4 thick [est: standard M3 nut, not measured]
LEDGE = 1.3                              # ledge under the board's long edges, from the wall (0.9 mm under the board; nearest underside pad is 2.3 mm in [calc])
LEDGE_Y = (20.0, 100.0)
LUG_W, LUG_L, LUG_T, SLOT_W, SLOT_L = 7.0, 30.0, 3.0, 3.0, 22.0      # strap lugs for a 20 mm strap [est]
LUG_Y = (22.0, 90.0)
# Screws: M3 socket head, with one washer (0.5 mm [est]) under the head. Elbow end M3 x 8: 7.5 mm below the washer against 7.6 mm of board, gap
# and floor. Wrist end M3 x 12: 11.5 against 11.6 with the 4 mm bar. Each tip stops 0.1 mm inside the underside, fully through its nut [calc].
BAR_Y0, BAR_T, BAR_RELIEF, BAR_SPAN = 107.4, 4.0, 1.8, (5.2, 52.8)   # tail guide bar. Its middle is raised 1.8 mm: the tails pass under it (they cross the edge between x 9.4 and 48.7 [calc]) and so does the corner of each thumb socket (1.5 mm tall, reaches x 6.7 and 51.3 at the bar's edge; their soldered mounting pads reach x 6.0 and 52.0, 0.8 mm from the bar's feet [calc: plan.json])


def run(_context: str):
    app = adsk.core.Application.get(); design = adsk.fusion.Design.cast(app.activeProduct); root = design.rootComponent
    tm = adsk.fusion.TemporaryBRepManager.get(); P = adsk.core.Point3D.create; V = adsk.core.Vector3D.create
    J, C = adsk.fusion.BooleanTypes.UnionBooleanType, adsk.fusion.BooleanTypes.DifferenceBooleanType

    def box(x0, x1, y0, y1, z0, z1):
        obb = adsk.core.OrientedBoundingBox3D.create(P((x0 + x1) / 20, (y0 + y1) / 20, (z0 + z1) / 20), V(1, 0, 0), V(0, 1, 0), (x1 - x0) / 10, (y1 - y0) / 10, (z1 - z0) / 10)
        return tm.createBox(obb)
    def cyl(x, y, z0, z1, r): return tm.createCylinderOrCone(P(x / 10, y / 10, z0 / 10), r / 10, P(x / 10, y / 10, z1 / 10), r / 10)

    top = FLOOR + GAP + BT                                    # top of the board = top of the walls
    x0, x1, y0 = -CLR - WALL, BW + CLR + WALL, -CLR - WALL
    ye = BL + 0.5                                             # floor and side walls run 0.5 mm past the board's wrist edge, so the wrist-end posts stand wholly on the floor
    tray = box(x0, x1, y0, ye, 0, FLOOR)
    for b in (box(x0, -CLR, y0, ye, FLOOR, top), box(BW + CLR, x1, y0, ye, FLOOR, top), box(x0, x1, y0, -CLR, FLOOR, top),          # two side walls, elbow-end wall; the wrist end is open
              box(-CLR, -CLR + LEDGE, LEDGE_Y[0], LEDGE_Y[1], FLOOR, FLOOR + GAP), box(BW + CLR - LEDGE, BW + CLR, LEDGE_Y[0], LEDGE_Y[1], FLOOR, FLOOR + GAP)):
        tm.booleanOperation(tray, b, J)
    for hx, hy in HOLES: tm.booleanOperation(tray, cyl(hx, hy, FLOOR, FLOOR + GAP, POST_R), J)
    for yc in LUG_Y:
        for a, b in ((x1, x1 + LUG_W), (x0 - LUG_W, x0)):
            tm.booleanOperation(tray, box(a, b, yc - LUG_L / 2, yc + LUG_L / 2, 0, LUG_T), J)
            m = (a + b) / 2; tm.booleanOperation(tray, box(m - SLOT_W / 2, m + SLOT_W / 2, yc - SLOT_L / 2, yc + SLOT_L / 2, -1, LUG_T + 1), C)
    for hx, hy in HOLES:
        tm.booleanOperation(tray, cyl(hx, hy, -1, FLOOR + GAP + 1, PILOT_D / 2), C)
        hexp = None                                           # hexagon = three slabs, turned 60 degrees apart, intersected
        for k in range(3):
            a = math.radians(60 * k)
            slab = tm.createBox(adsk.core.OrientedBoundingBox3D.create(P(hx / 10, hy / 10, (NUT_DEPTH - 1) / 20), V(math.cos(a), math.sin(a), 0), V(-math.sin(a), math.cos(a), 0), 1.2, NUT_AF / 10, (NUT_DEPTH + 1) / 10))
            if hexp is None: hexp = slab
            else: tm.booleanOperation(hexp, slab, adsk.fusion.BooleanTypes.IntersectionBooleanType)
        tm.booleanOperation(tray, hexp, C)

    bar = box(0, BW, BAR_Y0, BL, top, top + BAR_T)
    tm.booleanOperation(bar, box(BAR_SPAN[0], BAR_SPAN[1], BAR_Y0 - 1, BL + 1, top - 1, top + BAR_RELIEF), C)
    for hx, hy in HOLES[:2]: tm.booleanOperation(bar, cyl(hx, hy, top - 1, top + BAR_T + 1, BAR_HOLE_D / 2), C)

    for i in range(root.features.baseFeatures.count - 1, -1, -1):           # a re-run replaces the earlier bodies
        f = root.features.baseFeatures.item(i)
        if f.name.startswith("touchy"): f.deleteMe()
    made = {}
    for name, body in (("tray", tray), ("tail-guide-bar", bar)):
        bf = root.features.baseFeatures.add(); bf.name = "touchy " + name; bf.startEdit()
        root.bRepBodies.add(body, bf); bf.finishEdit()
        nb = bf.bodies.item(0); nb.name = name; made[name] = nb
    em = design.exportManager
    em.execute(em.createSTEPExportOptions(os.path.join(OUT_DIR, "bracelet.step"), root))
    for name, nb in made.items():
        o = em.createSTLExportOptions(nb, os.path.join(OUT_DIR, name + ".stl")); o.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh; em.execute(o)
    for name, nb in made.items():
        bb = nb.boundingBox; print(name, "volume mm3", round(nb.volume * 1000, 1), "box mm", [round(v * 10, 2) for v in (bb.minPoint.x, bb.minPoint.y, bb.minPoint.z, bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z)], "solid", nb.isSolid, "lumps", nb.lumps.count)
