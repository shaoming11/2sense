# Forearm bracelet for the forearm board

**Status: fits the superseded flat-cable board only (2026-11-25).** The current board, `hardware/forearm-board-wired/`, is 60 x 126.4 mm with its holes in other places and has no flat tails to guide, so this tray and bar do not fit it. A holder for that board is not drawn. The idea (tray on four posts, M3 nuts in pockets, straps) carries over; the dimensions and the guide bar do not.

**Modelled 2026-11-24, Proposed. Never printed, never worn.** It is a first shape to print and try, drawn from the board's design files. No arm was measured.

It holds `hardware/forearm-board/` on the back of the forearm just below the wrist, with straps.

| File | What it is |
|---|---|
| `bracelet.step` | Both parts as a CAD file (opens in any CAD program) |
| `tray.stl` | The tray, for the slicer. Print it flat side down, no supports needed **[est]** |
| `tail-guide-bar.stl` | The bar across the wrist end. Print it upside down (flat top on the bed) |
| `bracelet_fusion.py` | The Fusion script that draws both parts and writes the three files. All dimensions are constants at its top |

## The two parts

**Tray** (76.8 x 115.4 x 7.6 mm **[src: Fusion bounding box]**)

- A 2 mm floor with 2 mm walls on the two long sides and the elbow end. The wrist end is open: every tail enters there.
- The board sits on four posts and two ledges, 4 mm above the floor. That gap is for the sense sockets on the underside (1.5 mm **[src: THD drawing]**), the sense tails that lie on them, and the ends of the module's header pins **[est]**.
- The posts are under the board's four mounting holes. A 3.4 mm hole runs through each, and under each is a hex pocket in the underside of the floor for an M3 nut (5.7 mm across flats, 2.6 mm deep) **[est: standard nut size, not measured]**.
- Four lugs with 3 x 22 mm slots, two each side, for two 20 mm straps.
- The walls stop at the top of the board, so the USB-C plug at the elbow end passes over the end wall.

**Tail guide bar** (58 x 5.1 x 4 mm)

- Screws down on the two wrist-end posts, through the board.
- Its middle is raised 1.8 mm off the board, so the drive tails pass under it and are kept from lifting. It is a guide, not a clamp: it does not pinch them **[est]**. The raised part also clears the corner of each thumb socket (1.5 mm tall **[src: THD drawing]**), which reaches under the bar.
- The tails cross the board edge between 9.4 and 48.7 mm from the left edge **[calc: socket centre lines, 16.5 mm tails]**; the opening runs from 5.2 to 52.8 mm. The bar's two feet end 0.8 mm from the thumb sockets' soldered mounting pads **[calc: `plan.json`]**: tight for a print. With M3 screws the plastic round each screw hole in a foot is only 0.6 to 0.7 mm thick **[calc]**; if a foot cracks, leave the bar off and use M3 x 8 screws at the wrist end too. The first version of the bar would have sat on the thumb sockets' corners; that was found by checking it against the board plan, not by a print.

Screws, nuts and washers, all from the M3 socket head kit the user picked (amazon.ca B0GTKB7BGR: 20 each of 6, 8, 10, 12, 16, 20 and 25 mm, 140 nuts, 140 washers, a hex key; C$12.99 on 2026-11-24 **[src: listing]**):

| Where | Screw | With |
|---|---|---|
| Elbow end, through the board | 2 x M3 x 8 | washer under the head, nut in the pocket |
| Wrist end, through the guide bar and board | 2 x M3 x 12 | washer under the head, nut in the pocket |

With a 0.5 mm washer **[est]** each screw goes right through its nut and stops 0.1 mm inside the underside **[calc]**. If a tip does stand proud, add a second washer.

## Putting it together (untried)

1. Board out of the tray. Plug in the sense tails: their sockets are on the underside.
2. Lay the board in the tray, sense tails leaving through the open wrist end, and push a nut into each pocket from underneath (a dab of glue or tape keeps it there) and screw down the two elbow-end screws.
3. Plug in the drive tails on top, the palm and the rows furthest from the wrist first.
4. Put the guide bar over the tails and screw it down through the board.

## What is not known

- **The underside is flat.** A forearm is not. A strip of foam or fabric under the tray is the plan; a curved underside needs an arm measurement and print supports.
- Whether 4 mm under the board is enough once four sense tails are stacked there.
- Whether a rigid 58 x 113 mm board is comfortable there, and whether the straps hold it still when the wrist bends.
- Printer tolerances: the board has 0.4 mm of play each side **[est]**.
- Nothing covers the top of the board. The module and sockets are exposed.

## To change it

Edit the constants at the top of `bracelet_fusion.py`, set `OUT_DIR` to this folder, and run it in Fusion (Utilities, Scripts and Add-Ins). A re-run replaces the two bodies. If the board's outline or mounting holes change in `hardware/forearm-board/sym.py`, change `BW`, `BL` and `HOLES` to match: they are typed in, not read from the board files.
