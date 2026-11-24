# touchy glove board

**Status: drawn 2026-11-24, Proposed. Do not order.** Every connection is routed, KiCad's rule check reports no errors, and three audits pass on the design files. Nothing here has been built, measured, tried on a hand, quoted or priced.

This is the one reader board for the glove (decision 6): it sits on the back of the hand, takes the twelve tails of the six sensor pads, and reads them with one plug-in WeAct STM32G431CBU6 board. The same board reads one stock FlexiTac pad (SO-101 job) through the palm's two sockets. The bench board in `hardware/rev1-reader/` is dropped (user, 2026-11-24).

![both faces](fab/board-top-and-underside.png)

Left: top face (away from the hand). Right: underside, drawn as seen through the board from the top.

## What it is

| | |
|---|---|
| Size | 80 x 68 mm with the corner over the little-finger knuckle cut off, 4 layers, 1.6 mm **[calc: outline from the glove model]** |
| Top face | Six 32 pin drive sockets (one per pad), the socket for the STM32 module, the drive ribbons and the control wiring |
| Underside | Six sense sockets (16 pin for the palm, 8 pin for each digit), four 74HC4067 muxes, four 74HC595 drivers, 56 pulldown resistors, capacitors |
| Inner layers | Ground plane and 3.3 V plane. The 32 drive lines also cross between sockets on these two layers |
| Circuit | The rev 1 architecture (design doc section 3): 32 drive lines from four shift registers, 56 sense lines each with its own pulldown, four muxes into four ADC pins (PA2, PA3 on ADC1; PA6, PA7 on ADC2) |
| Sockets | THD0515 series, bottom contact, 1.5 mm tall: `THD0515-32CL-SN` x6, `THD0515-16CL-SN` x1, `THD0515-08CL-SN` x5 **[src: THD drawing "THD0515-xxCL-xx" rev X2]** |
| Chips | 74HC595 in TSSOP-16 and 74HC4067 in TSSOP-24, 1.2 mm tall at most **[src: TI outlines PW0016A, PW0024A]**, so every underside chip is lower than the sockets beside it |

## Things that differ from earlier plans (all Proposed)

- **Which pad contact lands on which drive line or mux channel is free.** It is whatever let the traces run without crossing, and is written to `pinmap.json`. Firmware must read that table. Contact n is not line n anywhere on this board.
- **One set of four driver chips.** The 32 drive lines reach the six sockets in three ways: flat ribbons on the top face that pass straight through the pads (index to thumb, middle to ring), rows of vias under the palm, index, ring and little sockets, and 16-lane bundles on each inner layer that join those rows to each other and to the drivers.
- **All three socket sizes are one series.** The land patterns for the 8 and 16 pin parts are **[calc]** from the series drawing, with the pad sizes of the original FlexiTac board's 32 pin pattern. No 8 or 16 pin part has been laid on a print.
- **Small parts.** TSSOP chips and 0402 resistors and capacitors. With twelve 0.5 mm sockets on two faces as well, this is realistically a board for the fab to assemble. That conflicts with "fit the pulldowns by hand after the Velostat measurement": either the value is chosen before ordering, or the 56 resistors are left off and fitted by hand at 0402.
- **Two sockets moved from the glove model's spots:** the palm drive socket 1.5 mm toward the thumb, the little-finger drive socket 0.6 mm toward the knuckle. Each gains that much tail slack **[calc]**.
- **Sense sockets sit under or just behind their drive socket,** not 10 mm further along the tail. Each sense tail has 6 to 11 mm more slack than its drive tail **[calc]**.

## Checks, and what each one covers

Run `./build.sh` to redo all of them (about three minutes).

| Check | Result | Covers | Does not cover |
|---|---|---|---|
| KiCad rule check, 0.15 mm clearance (`fab/drc-report.txt`) | 0 errors, 0 unconnected. Warnings: 199 "isolated copper", 2 "dangling track" | Shorts, clearances, every net connected | Part bodies (courtyard checks are off), anything electrical |
| `verify.py` (`fab/verify-log.txt`) | 75 checks pass | Read back from the saved board by datasheet pin name: driver chain, every socket contact to a driver output or mux input, one pulldown per sense line, MCU pins. Chip footprints compared pad by pad with KiCad's library, flipped to the underside. MCU socket compared with rev 1's, which was checked against WeAct's picture | Footprints against physical parts |
| `check_pads.py` (`fab/pad-check-log.txt`) | 54 checks pass | Glove pads: tail width, pitch and contact length against the socket drawing; every taxel gets its own (driver output, mux, channel) for all four ways of seating a pad's two tails; no part under a sense tail; no pad inside another part's body. Stock pad: 384 taxels unique for both side positions of its 12 pin tail | Whether tails reach, which way up they arrive, fit on the hand |

The warnings: the "isolated copper" items are slivers of plane between the inner-layer lanes, which KiCad removes. The two dangling tracks are 0.1 to 0.4 mm stubs beside a via.

## Known weaknesses

- **Nothing shows it fits a hand.** Socket positions come from the glove model, which is [calc] from one camera photo and guessed finger depths. A rigid 80 x 68 mm board on a curved hand, twelve latches worked by hand at these spacings, and tails lying over the ends of neighbouring sockets (as in the model) are all untested.
- **Routing only completes in some placements.** The underside wiring is found by a grid router in `plan.py`. Of twelve small shifts of the palm mux, two routed completely. Any part move needs a new search, so treat the placement as fragile.
- **28 of the 56 sense lines hop to the top face, 76 vias in all** (little finger 36, palm 26, thumb 12, middle 2). It passes the rule check, but it is not a tidy analog layout.
- **The planes are cut by the drive bundles.** A wall of lanes runs across both inner layers from the palm socket to the right edge. The upper part of each plane joins the lower part only through a strip about 4 mm wide at the thumb-side edge **[src: `fab/inner-layer-1.png`]**. Noise from this is not estimated.
- **0.15 mm gaps and 0.2 mm drills.** PCBWay's standard table allows 0.1 mm gaps and 0.2 mm drills with a 0.15 mm ring; its "advanced, normal" table asks 6 mil (0.152 mm) on outer layers **[src: capabilities page, read 2026-11-24]**. The 0.5 mm via with a 0.2 mm drill meets the ring. Expect a fab review, and check the price for 0.2 mm drills.
- **No mounting holes.** How the board is held to the glove is not designed.
- **USB-C leaves toward the little finger,** not toward the wrist. The module did not fit the other way.
- **No static protection** on the socket contacts.
- **Sense tails run under the board** for up to about 27 mm between the edge and their sockets, pressed between board and glove.

## Reading a stock FlexiTac pad (SO-101)

One stock pad plugs into the palm's pair: drive ribbon into J1 (top face), sense ribbon into J7 (underside), through the extenders and cables already bought. `check_pads.py` section B confirms the lines.

- **`firmware/flexitac_compat/` does not run on this board as written.** It assumes contact n = drive line n and mux channel = row + 4 on mux A at PA2. Here the drive order and the channels are lookups from `pinmap.json`. The sketch has not been changed or re-simulated.
- A second stock pad needs a second board: only the palm has a 16 pin sense socket.

## Files

| File | What |
|---|---|
| `parts.py` | Placement of every part, in the glove model's back-of-hand frame (mm, x toward the little finger, y toward the fingers) |
| `geom.py` | Geometry helpers and the grid router |
| `plan.py` | Lays every pad, track and via; writes `plan.json` |
| `gen_board.py` | Turns `plan.json` into `touchy-glove-board.kicad_pcb` (run with KiCad's Python) |
| `verify.py`, `check_pads.py`, `check_layout.py` | The audits above; `check_layout.py` draws the placement and lists overlaps |
| `pinmap.json` | For firmware: every socket contact's driver bit or mux channel, read back from the board |
| `taxel_map.json` | Every glove taxel's driver bit, mux and channel, if each tail is seated pin 1 to contact 1 |
| `fab/` | Rule-check report, audit logs, parts list, 1:1 prints of both faces. **No Gerbers: on purpose** |

There is no schematic. To change the board, edit `parts.py` (or `plan.py`) and run `./build.sh`. Hand edits in KiCad are overwritten.

## Before this could be ordered

1. Print `fab/print-1to1-top.pdf` and `fab/print-1to1-underside.pdf` at 100% and lay them on the back of the hand, with paper tails.
2. Lay the WeAct board (due Dec 5) and one of each socket on the print.
3. Decide hand assembly or fab assembly, and with it the pulldown value question.
4. Adapt the firmware to `pinmap.json` and re-run its simulation.
5. Get a quote that names the 0.15 mm gaps, 0.2 mm drills and the cut corner.
6. Decide how the board is fixed to the glove.

Licence note: the socket pinout convention and land pattern follow FlexiTac hardware, which is CC BY-NC 4.0.
