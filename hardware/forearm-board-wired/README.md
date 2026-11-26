# touchy forearm board, hand-wired version

**Status: drawn 2026-11-25, Proposed. Do not order.** The forearm board redrawn for hand-made pads: every flat-cable socket is replaced by plain 2.54 mm holes. Every connection is routed, KiCad's rule check reports nothing, and the checks below pass on the design files. Nothing here has been built, measured, quoted, priced or tried on an arm. No header, plug or wire has been chosen.

Why it exists: the user decided on 2026-11-25 not to use flex circuits for the pads (the fab quotes are in `docs/notebook.md`) and agreed to 2.54 mm holes in place of the sockets. The flat-cable version stays in `hardware/forearm-board/`; it is superseded, not deleted.

| Top face | Underside (seen from below) |
|---|---|
| ![top face](fab/render-top.png) | ![underside](fab/render-underside.png) |

The wrist is at the top of each picture, the elbow and the USB plug at the bottom. `fab/plan-layers.png` shows the copper of both faces as seen from the top.

## What it is

| | |
|---|---|
| Size | 60 x 126.4 mm plain rectangle, 4 layers, 1.6 mm, four 3.2 mm mounting holes (M3) in the corners **[src: `sym.py`]**. The flat-cable board was 58 x 112.5 mm, so this one is 2 mm wider and 13.9 mm longer **[calc]** |
| Headers | Seven identical rows, J1 (wrist end) to J7, each 2 x 20 holes on a 2.54 mm grid, 1.0 mm drill, 10.16 mm from one row to the next. Odd pins are in the line toward the wrist, pin 1 at the left seen from the top: the numbering of a 40-way ribbon-cable header |
| What the holes take | A wire soldered straight in, a pin header with jumper wires, or a shrouded header for a 40-way ribbon cable |
| Chips | Four 74HC595 and four 74HC4067 in TSSOP, 57 x 0402 resistors, 8 x 100n, 1 x 10u, **all on the underside**. The top face carries only the headers and the module **[src: `fab/bom.csv`, `fab/board-check-log.txt`]** |
| STM32 module | Top face, elbow end, on two 2x12 sockets, USB-C toward the elbow. Same pins as on the flat-cable board |
| Circuit | Unchanged (design doc section 3): 32 drive lines from four shift registers, one pulldown on every sense line, four 16:1 muxes read on PA2, PA6, PB14, PB15 |
| Rules | 0.15 mm tracks and gaps, 0.5 mm vias with 0.3 mm holes: the same as the flat-cable board **[src: `geom.py`]** |

### Pins of every header

| Pins | Label on the board | What |
|---|---|---|
| 1 to 4 | S1-4 | Sense lines 1 to 4 of the pad wired to this header |
| 5 to 36 | D1 ... D31 (odd pins) and D2 ... D32 (even pins) | The 32 drive lines. **The same 32 on all seven headers**: D1 of J1 is D1 of J7 |
| 37 to 40 | S5-8 | Sense lines 5 to 8 |

Line n of a pad goes to D n or S n. In a 40-way ribbon the wires are then in order: 4 sense, 32 drive, 4 sense.

### Which pad on which header (Proposed; any other assignment works after a change to the table in `verify.py`)

| Header | Pad | Wires |
|---|---|---|
| J1 | thumb | 32 drive + 8 sense |
| J2, J3, J4 | index, middle, ring | 32 + 8 each |
| J5 | little finger | 28 + 8 |
| J6 | palm | 25 drive + sense 1 to 8 |
| J7 | palm, sense 9 to 16, on its S1 to S8 | 8 |

That is 237 wires for one hand **[calc: `fab/board-check-log.txt`]**. J7's drive holes are spare. Eight of the 64 mux inputs are unused and have no copper on them. Both hands use the same headers: a wire goes where it is soldered, so there is no left or right version and no mirror pair.

## Why it looks like this

- **Wires bend, flat tails do not.** The flat-cable board's sockets had to stand on the lines the tails took across the wrist, which fixed their positions, their angle and the thumb's mirror pair. None of that applies to wires, so the headers are identical and sit in a plain stack.
- **The drive bus is straight.** Every header has the same pin order, so each drive line is one straight track on the top face from J1 to J7, two tracks in each gap between pin columns. No vias; the flat-cable board had 128 on its drive lines **[calc: counted in the two `plan.json` files]**.
- **The drivers feed the bus through J7's own holes.** A through-hole is a connection to both faces. The four driver chips sit just behind J7 on the underside and run their outputs up into J7's pins, so the 32 outputs need no vias either.
- **Sense pins are at the two ends of a header,** next to the board's side margins. Two leave each end on the underside and two on the top face, and run down the margin to the muxes beside the module: 14 lines on each face on each side.
- **Pulldowns stand next to their own pin,** on the underside between the header rows. Facing rows share ground vias.
- **Everything surface-mount is on one face.** The flat-cable board needed parts on both faces, which at JLCPCB means its "Standard" assembly service **[src: parts list section 2]**. Whether one face is cheaper here has not been quoted.
- **Muxes beside the module,** two each side. The upper one takes the underside lines, the lower one the top-face lines through a via at each pin.
- **Each pad's eight sense lines are spread over all four muxes** (two each). That falls out of the routing and is handled by the lookup table: `pinmap.json`.
- **Silkscreen** marks each header's name, pins 1 and 2, the sense groups and every eighth drive line.

## Checks, and what each one covers

Run `./build.sh` to redo all of them (about a minute).

| Check | Result | Covers | Does not cover |
|---|---|---|---|
| KiCad rule check, 0.15 mm clearance, 0.1 mm via ring (`fab/drc-report.txt`) | 0 violations of any severity, 0 unconnected | Shorts, clearances, board-edge clearance, every net connected | Part bodies (courtyard checks are off), anything electrical |
| Planes at 0.5 mm minimum width (`fab/neck-test-drc.txt`) | Ground and 3.3 V each stay in one piece; 37 slivers between header pins drop out of the fill | That neither plane hangs together by a hair | Current capacity, return paths. Each header row is a line of 20 holes through both planes |
| `verify.py` (`fab/verify-log.txt`) | 91 checks pass | Every functional connection by datasheet pin name, read back from the saved board; all seven headers carry the same drive nets pin for pin; each header is a true 2 x 20 grid numbered like a ribbon header; chip footprints against KiCad's library | That the datasheet pin tables typed into it are right for the parts bought |
| `check_board.py` (`fab/board-check-log.txt`) | 39 checks pass; 1,648 sensing points on each hand | Every pad line reaches its own (driver output, mux, channel), wired straight or mirrored across the whole header; a box header on every row fits and clears its neighbours, the screw washers and the module; underside parts keep 0.9 mm from hand-soldered holes of other nets | Real headers: the box header size (58.3 x 8.9 mm) is a typical figure, not a chosen part |
| Firmware simulation (`firmware/flexitac_compat/test/run_sim.sh`) | all cases pass; compiles for the STM32 (31,896 bytes) | The scan table against this board's `pinmap.json` and `taxel_map.json` | Hardware |

## What is not known, and why not to order

- **The pads do not exist.** The test patch in `hardware/diy-pad/` has not been built. If hand-made pads do not work, this board has nothing to read.
- **Soldering.** 237 wires by hand. The pulldowns sit 1.03 mm from their own header pin **[calc: `fab/board-check-log.txt`]**; the header pins are soldered by hand after the fab has fitted the small parts, next to them.
- **Ribbon cables are bulky.** With seven plugs, each cable lies over the plugs in front of it on its way to the wrist. Height not modelled. Wires soldered straight in are lower.
- **The palm needs two headers** (J6 and the ends of J7). With a ribbon that is awkward; with loose wires it does not matter.
- **Longer sense tracks.** 18.5 to 118.8 mm **[calc: `plan.json`]** against 11 to 57 mm before, running side by side 0.15 mm apart in the margins, plus whatever the wires add. Not simulated. 28 of the 56 sense lines pass through one via.
- **No bracelet.** `hardware/bracelet/` fits the flat-cable board (other size, other hole positions). The one for this board is not drawn. Hole centres here: (±26.5, 3.5) and (±26.5, 121.5) mm from the wrist edge and centre line.
- **A stock FlexiTac pad cannot plug in.** There is no flat-cable socket. The firmware's stock mode still builds but has nothing to connect to.
- The pulldown value is still open (`docs/velostat-test.md`); no fab or assembly quote; no Gerbers are exported, on purpose.
- PB14 and PB15 as ADC inputs rest on one source, as before.

## Files

| File | |
|---|---|
| `sym.py` | Outline, header grid, holes, module position |
| `plan.py` | Draws every pad, track and via; routes the 12 control nets with the grid router. Writes `plan.json` |
| `geom.py` | Geometry and the grid router (copied from the flat-cable board) |
| `gen_board.py` | Turns `plan.json` into `touchy-forearm-board-wired.kicad_pcb` (run with KiCad's Python) |
| `verify.py`, `check_board.py`, `make_bom.py` | The checks and the parts list |
| `pinmap.json`, `taxel_map.json` | Which driver output and mux channel each header pin is; the firmware reads these through `gen_map.py` |
| `fab/` | Logs, pictures, 1:1 prints, `bom.csv` |

The reasoning is in the design doc, section 4.17.
