# touchy forearm board

**Status: superseded 2026-11-25 by `hardware/forearm-board-wired/`, kept.** The user decided not to use flex circuits for the pads, so the flat-cable sockets this board is built around have nothing to plug into them. It is still the only forearm board that takes flex pads or a stock FlexiTac pad, and it stays complete on paper. The firmware and its generated tables now follow the hand-wired board; this folder's `build.sh` would point them back here. What follows is as written on 2026-11-24.

**Drawn 2026-11-24, Proposed. Do not order.** One board, worn on either forearm just below the wrist in a printed bracelet (`hardware/bracelet/`). Every connection is routed, KiCad's rule check reports no errors, and the checks below pass on the design files. Nothing here has been built, measured, tried on an arm, quoted or priced. Where the tails land is a simulation from one photo of a right hand; the left hand is assumed to be its mirror image.

It replaces the hand-mounted board in `hardware/glove-board/` (user, 2026-11-24: mount the board on the forearm, held by a bracelet with straps). That folder is kept: it is complete on paper and is still the only board that reads two stock pads at once.

![all four copper layers](fab/plan-layers.png)

Top left: top face (away from the arm). Bottom right: underside, drawn as seen through the board from the top. The wrist is at the top of each picture, the elbow at the bottom.

## What it is

| | |
|---|---|
| Size | 58 x 112.5 mm plain rectangle, 4 layers, 1.6 mm, four 3.2 mm mounting holes (M3) **[calc: `sym.py`]**. Vias 0.5 mm with 0.3 mm holes, JLCPCB's standard size **[src: `geom.py`]** |
| Sockets, top face | Seven 32 pin drive sockets, mouths toward the wrist: four finger rows R1 to R4 one behind the other down the arm, the palm socket PA behind them on the centre line, and two thumb sockets TL and TR at the wrist end, turned 42 degrees |
| Sockets, underside | Seven sense sockets just behind them: 16 pin for the palm, 8 pin for the rest |
| A hand uses | Six of the seven pairs. Right hand: TL, PA, and R1 to R4 = index, middle, ring, little. Left hand: TR, PA, and R1 to R4 = little, ring, middle, index |
| STM32 module | Top face, elbow end, USB-C toward the elbow |
| Circuit | The rev 1 architecture (design doc section 3): 32 drive lines from four shift registers, 64 sense inputs each with its own pulldown, four 74HC4067 muxes with every input used |
| Mux outputs | U5 (R3 + palm contacts 1 to 8) PA2, U6 (R1 + TR) PA6, U7 (R4 + palm contacts 9 to 16) PB14, U8 (R2 + TL) PB15. The STM32 has two converters: PA2 and PB14 are inputs of ADC1, PA6 and PB15 of ADC2, so two muxes can be read at the same instant **[src: `fab/verify-log.txt`; ADC channels from stm32duino `PeripheralPins.c`, one source]** |
| Parts | THD0515 sockets (7 x 32 pin, 1 x 16 pin, 6 x 8 pin), 4 x 74HC595 and 4 x 74HC4067 in TSSOP, 65 x 0402 resistors, 8 x 100n, 1 x 10u **[src: `fab/bom.csv`]** |

Against the hand board: one mux, one 32 pin socket, one 16 pin socket and 16 pulldowns fewer; no chips on the top face; no pockets in the outline; mounting holes.

## Why it looks like this

- **Rows, not a fan.** A flat tail cannot bend sideways, so each finger tail runs on along its finger's line across the wrist. Those lines converge: at the first row the four are within one socket width of each other **[calc: `hardware/glove-model/forearm_model.py`]**. The sockets therefore cannot sit side by side. They stand one behind the other, and every tail lies over the sockets in front of its own.
- **Each finger row serves both hands.** A row sits halfway between the right hand's finger line and the mirrored left hand's. The worst sideways miss is 1.2 mm and the worst angle 0.9 degrees **[calc: `fab/fit-forearm.txt`]**.
- **One palm socket.** The palm tail gets one new 45 degree fold on the back of the hand and then runs down the centre line, the same for both hands. This changes the one arrangement the user tried on a hand, and the palm pad has to be mounted the way the finger pads are (wide-tail sheet against the glove).
- **The thumb still needs a mirror pair.** Its tail crosses the wrist 42 degrees off the arm's axis, from the thumb side.
- **Longer tails.** Finger pads 290 / 300 mm (drive / sense), palm 280 / 290, thumb 200 / 210 (its own design, `thumb.json`). The pad generator's 200 mm limit is lifted in `hardware/fpc/generate.py`. All six pads pass the generator's own checks at these lengths; no fab has been asked whether it will make them.
- **Drive lines.** On the top face the 32 lines run pad to pad down the column R1, R2, R3, R4, PA. From PA they go down on the inner layers to the four driver chips under the module, and up the left side on the inner layers, under the ends of the finger sockets, to TR and then across to TL.
- **Sense lines.** All 64 run on the underside from their socket through a row of eight pulldowns to a mux at the board's edge. The left and right halves are near mirror images. Four of them make one short hop to the top face (8 vias in all) **[src: `plan.json`]**. The longest sense line is 57 mm, the shortest 11 **[calc]**.
- **Mounting holes are in the corners.** The palm tail runs down the centre line on both faces, so a hole or a post there would be under it.
- **Contact order is a lookup table:** `pinmap.json`, one table per hand in `taxel_map.json`.

## Checks, and what each one covers

Run `./build.sh` to redo all of them (a few minutes).

| Check | Result | Covers | Does not cover |
|---|---|---|---|
| `fit_forearm.py` (`fab/fit-forearm.txt`) | 46 checks pass, both hands | Each tail's side offset and angle against its socket; spare tail with the hand in a fist and the wrist bent forward, over a sweep of wrist radius, wrist angle and row position. Smallest spare: left index 6.4 mm, left middle 7.6 (limit 5.0) | A real arm. The wrist allowance (18 mm radius, 70 degrees) is an estimate. The other direction is not checked: with the hand flat and the wrist bent back, tens of millimetres of every tail have to bow up or slide |
| KiCad rule check, 0.15 mm clearance, 0.1 mm via ring (`fab/drc-report.txt`) | 0 errors, 0 unconnected. Warnings: 175 "isolated copper", 1 "dangling track" | Shorts, clearances, board-edge clearance, every net connected | Part bodies (courtyard checks are off), anything electrical |
| Planes at 0.5 mm minimum width | Ground and 3.3 V each stay in one piece | That neither plane hangs together by a hair | Current capacity, return paths |
| `verify.py` (`fab/verify-log.txt`) | 86 checks pass | Every functional connection by datasheet pin name, read back from the saved board; chip footprints against KiCad's library | That the datasheet pin tables typed into it are right for the parts bought |
| `check_pads.py` (`fab/pad-check-log.txt`) | 95 checks pass; 1,648 taxels on each hand | Every pad contact reaches its own (driver output, mux, channel) in all four seatings, on both hands; socket sizes; faces; a stock pad in PA | Which way round a tail really seats; anything mechanical |
| Firmware simulation (`firmware/flexitac_compat/test/run_sim.sh`) | all cases pass | The scan table against this board's `pinmap.json` and `taxel_map.json` | Hardware |

## What is not known, and why not to order

- No arm has been near it. The tail lines come from one photo of a right hand, continued in straight lines across a wrist that was not measured.
- **Seven tails stacked.** Each tail lies on the sockets and tails in front of its own, on both faces. Whether they can be plugged in by hand in that order, and whether a tail lying on a socket latch matters, is not modelled.
- Tails 290 to 300 mm long cross the wrist. Slack management when the wrist bends back is not designed. The bracelet has a guide bar, nothing more.
- The palm tail's new fold has not been tried.
- **One stock pad only.** There is one 16 pin sense socket, so this board reads one SO-101 finger pad at a time. Both at once need the hand board or a second forearm board.
- Fine-pitch parts on both faces; the pulldown value is still open (see `docs/velostat-test.md`); no assembly quote; no Gerbers are exported on purpose.
- PB14 and PB15 as ADC inputs rest on one source.
- **Planes.** The drive lanes on the two inner layers cut strips out of the ground plane (inner 1) and the 3.3 V plane (inner 2). The long one runs up the left side to the thumb sockets, and the sense lines of R1 and R3 cross it on the underside with no plane under them there. The right side has no such strip. The plane test shows only that each plane is in one piece.
- **Assembly order.** The sense sockets are on the underside, up to about 70 mm in from the wrist edge. Their tails have to be plugged in with the board out of the bracelet, before it is screwed down. Untried.

## Files

| File | |
|---|---|
| `sym.py` | Socket positions, outline, holes, module position, from the glove model |
| `fit_forearm.py` | The fit check |
| `parts.py`, `geom.py`, `plan.py` | Placement, geometry and the planner/router. Writes `plan.json` |
| `gen_board.py` | Turns `plan.json` into `touchy-forearm-board.kicad_pcb` (run with KiCad's Python) |
| `verify.py`, `check_pads.py`, `make_bom.py` | Checks and the parts list |
| `check_layout.py` | The hand board's early placement check. Not adapted to this board and not run by `build.sh` |
| `pinmap.json`, `taxel_map.json` | Which driver output and mux channel each contact is; firmware reads these through `gen_map.py` |
| `fab/` | Logs, the layer picture, 1:1 prints, `bom.csv` |

Lessons from routing it are in the design doc, section 4.16.
