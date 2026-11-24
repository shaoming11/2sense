# touchy glove board, two-handed

> **Superseded later on 2026-11-24 by `hardware/forearm-board/`** (the board moved to the forearm). This folder is kept as drawn. Two things have moved on since: the pads in `hardware/fpc/` now have longer tails and a separate thumb design, and the firmware reads the forearm board, so `check_pads.py` and the firmware notes below describe the state before that change. This is still the only board that reads two stock pads at once.

**Status: drawn 2026-11-24, Proposed. Do not order.** One board design that is worn on either hand. Every connection is routed, KiCad's rule check reports no errors, and four checks pass on the design files. Nothing here has been built, measured, tried on a hand, quoted or priced. The fit on the hand is a simulation from one photo of a right hand; the left hand is assumed to be its mirror image.

It replaces the right-hand-only board drawn earlier the same day (user, 2026-11-24: "one board that works for both hands"). That board is kept in `hardware/glove-board-right/` for reference and is superseded.

![all four copper layers](fab/plan-layers.png)

Top left: top face (away from the hand). Bottom right: underside, drawn as seen through the board from the top.

## What it is

| | |
|---|---|
| Size | 80.8 x 68 mm, 4 layers, 1.6 mm. A rectangle with two pockets in the top edge, one where each hand's little-finger knuckle sits **[calc: glove model]** |
| Sockets, top face | Eight 32 pin drive sockets: four finger slots S1 to S4, two thumb sockets TL and TR, two palm sockets PL and PR |
| Sockets, underside | Eight sense sockets under or behind them: 16 pin for the palm pair, 8 pin for the rest |
| A hand uses | Six of the eight pairs. Right hand: PL, TL, and S1 to S4 = index, middle, ring, little. Left hand: PR, TR, and S1 to S4 = little, ring, middle, index |
| STM32 module | Top face, centre, USB-C toward the wrist |
| Circuit | The rev 1 architecture (design doc section 3) with one more mux: 32 drive lines from four shift registers, 80 sense inputs each with its own pulldown, five 74HC4067 muxes |
| Mux outputs | A (PL) PA2, B (S1 + TL) PA3, C (S2 + S3) PA6, D (S4 + TR) PB15, E (PR) PB14. Either hand uses four of the five, two on each ADC **[src: verify log; ADC channels from stm32duino `PeripheralPins.c`, read 2026-11-24, not cross-checked against ST's datasheet]** |
| Parts | THD0515 sockets (8 x 32 pin, 2 x 16 pin, 6 x 8 pin), 4 x 74HC595 and 5 x 74HC4067 in TSSOP, 81 x 0402 resistors, 9 x 100n, 1 x 10u **[src: `fab/bom.csv`]** |

## Why it looks like this

- **Mirror pairs.** S1 and S4 are exact mirror images about the line x = -4.3 mm, as are TL and TR, PL and PR. The whole left cluster (PL, S1, TL, muxes A and B, their pulldowns) is routed once and laid as its mirror image on the right at the same time.
- **S2 and S3 are not mirror images.** Two 21 mm sockets 15 mm apart cannot share a row, so they sit at different heights. On the left hand the middle finger's socket is 14.6 mm further from its knuckle than on the right hand. Its tail still has 5.3 mm spare in a fist in the worst case of the model's sweep **[calc: `fab/fit-both-hands.txt`]**.
- **The pads need no left-hand version.** Every tail leaves the middle of its pad (off centre by under 0.01 mm **[calc: pad check]**), so the same pad turned half a turn is the left-hand pad, with the same faces.
- **Thumb sockets are fed along the board edges.** A 32-trace ribbon across the top face from a finger socket to a thumb socket leaves no ground for vias beneath it, and the mux and pulldowns for that side have to sit there. So those 32 lines run down the left and right edges instead, half on the top face and half on the underside.
- **The palm corners are drawn, not routed.** The underside of each top corner is full, so the palm mux is on the top face. The 16 palm lines come up through a column of vias; west of them is the mux, east of each via its pulldown and a ground bar. The mux's other eight pins leave through a gap in the middle of the column. A row of vias 1 mm apart is a fence the grid router cannot cross, so this corner is fixed geometry in `plan.py`.
- **Contact order is a lookup table,** as on the right-hand board: `pinmap.json`, now with one table per hand.

## Checks, and what each one covers

Run `./build.sh` to redo all of them (under a minute).

| Check | Result | Covers | Does not cover |
|---|---|---|---|
| `fit_both_hands.py` (`fab/fit-both-hands.txt`) | 80 checks pass, both hands | For each hand: each finger tail's side offset and angle against its socket, spare tail in a fist over the model's parameter sweep, every knuckle's distance to the board, tails lying over the module, the USB plug or another socket | A real hand. The pass limits are the right-hand board's own worst figures, so a pass means "about as good as that board", not "fits" |
| KiCad rule check, 0.15 mm clearance (`fab/drc-report.txt`) | 0 errors, 0 unconnected. Warnings: 199 "isolated copper", 20 "dangling via", 3 "dangling track" | Shorts, clearances, board-edge clearance, every net connected | Part bodies (courtyard checks are off), anything electrical |
| `verify.py` (`fab/verify-log.txt`) | 96 checks pass | Read back from the saved board by datasheet pin name: driver chain, every socket contact to a driver output or mux input, one pulldown per sense line, each hand's four muxes on four ADC pins. Chip footprints compared pad by pad with KiCad's library, flipped for the underside ones and not for the two on the top face. Module socket compared with rev 1's after a quarter turn, which a mirrored socket cannot pass | Footprints against physical parts |
| `check_pads.py` (`fab/pad-check-log.txt`) | 97 checks pass | Both hands: tail width, pitch and contact length against the socket drawing; 1,648 taxels per hand, each with its own (driver output, mux, channel) for all four ways of seating a pad's two tails; socket bodies on the board; no part under a sense tail; no pad inside another part's body. Stock pad: 384 taxels unique on PL and on PR | Whether tails reach, which way up they arrive |
| Plane-neck test (in `build.sh`) | Passes | Both planes refilled with a 0.5 mm minimum copper width: ground and 3.3 V each stay in one piece. Without the four straps they did not | Necks between 0.5 and 1 mm: at 1 mm the planes do separate |
| Planner's own audit (`fab/plan-log.txt`) | 0 lines failed, 0 places under 0.15 mm | Exact distances between every via, track and pad of different nets, before KiCad sees the board | |

The warnings: "isolated copper" items are slivers of plane between the inner-layer lanes, which KiCad removes. The dangling vias are spare vias beside control pins that the router then reached another way; the dangling tracks are short stubs. The "isolated copper" count is the same as on the right-hand board, which suggests a reporting cap; the items were not traced one by one.

## Known weaknesses

- **Nothing shows it fits a hand,** and now two hands. The left hand in the simulation is the right hand mirrored; there is no photo or measurement of it.
- **The knuckle pocket is tighter than the old corner cut.** Each pocket is 10.8 mm wide and 5.1 mm deep, round a little finger the model makes 13.9 mm wide. The board is on three sides of that knuckle at 5.4 mm. The right-hand board passed it on one side at 5.3 mm. Whether this presses in a fist is not modelled **[calc: fit report]**.
- **The corner beyond each pocket overhangs the edge of the hand** beside the little finger. It cannot be cut off: the other hand's palm socket is on it.
- **A finger tail lies over top-face parts.** The index or little finger's tail to S1 or S4 crosses the palm mux of that corner (1.2 mm tall) and its 16 pulldowns. The sockets it already crosses are 1.5 mm tall.
- **Two worst-case margins are thin [calc]:** the index finger's tail has 5.5 mm spare in a fist on either hand, the left middle finger 5.3 mm, against a limit of 5.0.
- **The planes are cut more than before.** Drive lanes cross both inner layers between the sockets and along the bottom edge, and run down both side edges on the two outer faces. They wall off the top third of the board and the lower left zone (which holds the module's 3.3 V pins). Each plane is tied across those walls by two 0.5 mm top-face straps with one 0.2 mm-drill via at each end; apart from the straps the regions join only through gaps under 0.5 mm wide. Return paths and noise are not estimated.
- **56 of the 80 sense lines have a via** (80 vias): the 32 palm lines need one each to reach the top-face mux, and 24 of the S1, S4, TL and TR lines hop to the top face and back.
- **PB14 and PB15 are assumed free on the module.** Their ADC channels are sourced; whether WeAct's board ties anything to them was not checked.
- **0.15 mm gaps and 0.2 mm drills,** as on the right-hand board: expect a fab review. Several clearances sit at exactly 0.150 mm.
- **Both faces carry fine-pitch parts now** (TSSOP on top as well as underneath). This is a board for the fab to assemble, on both sides.
- **No mounting holes, no static protection** on the socket contacts.
- **Sense tails run under the board** between the edge and their sockets, pressed between board and glove.
- **Unused sockets stay on the board.** A hand leaves one palm pair and one thumb pair empty. They can be left unfitted.

## Reading stock FlexiTac pads (SO-101)

A stock pad plugs into a palm pair: drive ribbon into the 32 pin socket on top, sense ribbon into the 16 pin socket underneath, through the extenders and cables already bought. PL and PR are on different muxes and ADC pins, so **one board reads two stock pads at once** **[src: pad check section B]**. The right-hand board could read one.

- **Firmware:** `firmware/flexitac_compat/` now reads this board (rewritten 2026-11-24): glove mode for either hand and stock mode for one or two pads, table-driven from `pinmap.json`. Checked in simulation and compiles for the STM32 (core 3.1.0); never run on hardware. After every board build, run `python3 firmware/flexitac_compat/gen_map.py`: the router may give a contact a different driver output or mux channel.

## Files

| File | What |
|---|---|
| `sym.py` | Socket positions, outline and module position; what is mirrored and what is not |
| `parts.py` | Placement of every other part, the drive joins, pin assignments |
| `geom.py` | Geometry helpers and the grid router (with twinned routing) |
| `plan.py` | Lays every pad, track and via; writes `plan.json`. Ends with an exact clearance audit |
| `gen_board.py` | Turns `plan.json` into `touchy-glove-board.kicad_pcb` (run with KiCad's Python) |
| `fit_both_hands.py`, `verify.py`, `check_pads.py`, `check_layout.py` | The checks above; `check_layout.py` draws the placement boxes |
| `zoom.py` | Close-up picture of any region of a plan file |
| `pinmap.json` | For firmware: every socket contact's driver bit or mux channel, which sockets each hand uses, read back from the board |
| `taxel_map.json` | Every glove taxel's driver bit, mux and channel, one table per hand, if each tail is seated pin 1 to contact 1 |
| `fab/` | Fit report, rule-check report, audit logs, parts list, picture of the four layers, 1:1 prints of both faces. **No Gerbers: on purpose** |

There is no schematic. To change the board, edit `sym.py` or `parts.py` (or `plan.py`) and run `./build.sh`. Hand edits in KiCad are overwritten.

**How robust the routing is:** of eight trial builds with one part moved 0.3 to 0.5 mm, six routed completely and two left one or two lines unrouted (made before the plane straps were added). So a part move usually works and sometimes needs a second nudge; each build takes under a minute.

## Before this could be ordered

1. Check the fit on real hands, both of them: the 1:1 prints in `fab/` are for that. The simulation cannot stand in for this; it can only say the layout is consistent with one photo.
2. Lay the WeAct board (due Dec 5) and one of each socket on a print.
3. Decide the pulldown value before ordering, or leave the 80 resistors unfitted and fit them by hand at 0402.
4. Run the firmware on the real module, test pattern first (it compiles; it has never run).
5. Get a quote that names the 0.15 mm gaps, 0.2 mm drills, two-sided assembly and the pocketed outline. No price, stock or lead time has been checked for this board.
6. Decide how the board is fixed to the glove.

Licence note: the socket pinout convention and land pattern follow FlexiTac hardware, which is CC BY-NC 4.0.
