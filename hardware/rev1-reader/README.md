# touchy reader board, rev 1

**Status:** generated 2026-11-22. Passes KiCad DRC and a connection audit (both re-run 2026-11-23 from a fresh `gen_board.py` run: same tracks, footprints, netlist and pin map as the committed board). **Not yet checked against real parts.** Nothing here has been built or measured.

**Dropped 2026-11-24 (user: ignore all other designs).** This board is not to be built, for the SO-101 job or anything else. The glove board in `hardware/glove-board/` replaces it and also reads a stock pad on its palm sockets. This folder is kept as history; `gen_board.py` here is still the source of the MCU socket table that the glove board's audit compares against. The order instructions below describe the board as generated and are not a to-do list. One correction to them: LCSC C2856801 is XUNPU `FPC-05F-16PH20`, not the TXGA part this board's 16 pin land pattern was copied for **[src: LCSC page, 2026-11-24]**.

A 99 x 69 mm, 4-layer board that reads a 32 x 64 resistive tactile grid with a plug-in WeAct STM32G431CBU6 core board. It implements the rev 1 architecture in `docs/hardware-design.md` (shared drive bus, one pulldown per sense line, four muxes into two ADCs).

## What to send to PCBWay

Upload **`fab/touchy-rev1-reader-gerbers.zip`**. It holds 11 Gerber layers and two drill files (plated and non-plated).

Order form settings:

| Field | Value | Note |
|---|---|---|
| Board type | Single pieces | |
| Size | 99 x 69 mm | |
| Layers | **4** | Stack: F.Cu signal / In1 GND / In2 3.3 V / B.Cu signal. Check the price before paying, see "Open points" |
| Material, thickness | FR-4, 1.6 mm | |
| Min track / spacing | 6/6 mil | Smallest on the board is 0.2 mm (8 mil) track and 0.2 mm gap |
| Min hole size | 0.3 mm | All vias are 0.6 mm pad / 0.3 mm drill |
| Surface finish | HASL lead-free or ENIG | ENIG is flatter for the 0.5 mm FFC pads, HASL is cheaper. Either works by hand |
| Copper | 1 oz outer | |
| Via process | Tenting vias | The Gerbers already cover vias with solder mask |
| Solder mask, silkscreen | any | |

No assembly service, no stencil. The paste layers are in the zip only because fabs expect them.

PCBWay limits were not read from their capabilities page. The 6 mil and 0.3 mm figures come from a web-search summary of it **[est]**. The quote form will reject the upload if they are wrong.

## Before you press order

These need you and real parts. None is checked by software.

1. **Print `fab/print-1to1-front.pdf` at 100% scale** (no "fit to page"). Measure the board outline: it must be 99 x 69 mm.
2. **Lay the WeAct board on the A1 socket holes.** All 48 pins must line up. The footprint is from WeAct's own drawing of the "mini" board (36.28 x 28.14 mm, two 2x12 headers), which is what the AliExpress listing 1005006552207317 shows.
3. **Lay an FFC connector on J1 and on J2** if you have them. The land patterns were copied from the original FlexiTac board's Gerbers and fit only **THD0515-32CL-SN (LCSC C283153)** and **FFC05001-16SBB124W5M (LCSC C2856801)**. Another maker's 0.5 mm connector will not fit.
4. **Decide if these connector positions are acceptable.** They were placed for routing, not from the hand-wiring step (A5 in the design doc). All six connectors sit on the bottom edge.
5. **Open `touchy-rev1-reader.kicad_pcb` in KiCad** and look at it in the 3D viewer once.

Added by the final review, 2026-11-23 (**Proposed**):

6. **Check 2 must compare pin names, not only hole positions.** Holes that line up do not show a socket drawn in mirror image. With the WeAct board on the print, USB-C pointing at the right board edge, compare the names printed on the WeAct board with what the socket expects. The spelling on the board may differ (WeAct may print `A2` for PA2, `G` for GND) **[est: nobody has seen this board's printing yet]**; what matters is the same pins in the same places. Anchors to find **[src: `gen_board.py`]**: the 3.3 V and GND pins are at the USB end of the header nearest the muxes (bottom), and 5 V and GND at the USB end of the top header; PA2 and PA6 are in the bottom header's outer row, 9th and 7th pin from the USB end; PB3 is in the top header's inner row, 9th from the USB end. If the A pins are on the top header or the order runs the other way, stop and ask before ordering: a wrong socket cannot be fixed in firmware.

**Socket checked against WeAct's own picture, 2026-11-23 (later):** the top-view render in WeAct's repo (`WeActStudio.STM32G431CoreBoard`, `Images/0.png`) shows the 2x12 board with USB-C at one end and these labels **[src: image, read by eye]**: ADC header outer row `3V3 GND B11 V+ B1 C4 A6 A4 A2 A0 C15 C13`, inner row `3V3 GND B10 B2 B0 A7 A5 A3 A1 NRST C14 VB`; other header inner row `VCC GND B13 B15 A8 A10 A12 C10 B3 B5 B7 B9`, outer row `VCC GND B12 B14 C6 A9 A11 A15 C11 B4 B6 B8`. That is the socket in `gen_board.py` pin for pin, turned half a turn, not mirrored **[est: assumes the label line nearer the board edge is the outer row]**. Left for arrival: hole spacing on the 1:1 print, and that the board delivered is this 2x12 one. WeAct also sells a long, narrow STM32G431CBU6 board with single-row headers (`Images/1.png`), which does not fit this socket.
7. **Fit all 16 pulldowns on each mux in use** (R1 to R16 for J2, R33 to R48 for J4), not only the 12 the firmware reads by default. A stock sense tail has 12 contacts in a 16 way path; if the cable or tail ends up the other way round it lands on channels 0 to 11, and channels 0 to 3 would have no pulldown. With all 16 fitted either seating works and only the firmware's `rowOffset` changes.
8. **Stand the board on M3 standoffs.** J6 is on the back and the socket pins come through, so it cannot lie flat.
9. **Both FFC connector parts are bottom-contact** **[src: flexitac-gen connector notes in each pad bundle's `ORDER_NOTES.txt`]**: a cable goes into J1, J2 and J4 with its contacts facing the board, and into J6 (on the back) with its contacts facing the board from that side. Both ends of every cable are free on the bench, so a cable that arrives the wrong way up is given a half twist; that reverses its pin order, which the firmware settings absorb **[est: reasoning, not traced; it needs room for the twist, and the extenders' contact side is unknown until they arrive]**.
10. **Push the stock pad's 12 pin tail against one side wall of the 16 way extender slot.** The tail is 6.5 mm wide in an 8.5 mm slot **[src: stock Gerbers]**. Against a wall its contacts line up with 12 of the 16 **[calc: both have a 0.5 mm margin]**; in the middle it lands two pins over, and half a pitch off it can bridge neighbouring contacts.

## Connectors

| Ref | Part | What it carries |
|---|---|---|
| J1 | 32-pin FFC, front | Drive lines. Pin n = SCn, same pinout as the original board, so a stock pad's drive tail plugs in as before |
| J6 | 32-pin FFC, **back**, optional | The same 32 drive lines, for a second pad. **Pin n = SC(33-n)** because the part is mirrored |
| J2 | 16-pin FFC | Sense 0-15 into mux A. Stock pad port: pin n = SRn. The stock pad's own sense tail is 12 pin and 6.5 mm wide (measured on its Gerbers), narrower than this 8.5 mm slot, so which 12 contacts it lands on depends on which side it is pushed to. Not traced |
| J3, J4, J5 | 16-pin FFC | Sense 16-31, 32-47, 48-63 into mux B, C, D |

This layout was one answer to decision [6] (pad-to-board connection): 64 sense inputs on four generic 16-pin connectors and the drive bus on two 32-pin connectors. **Decision 6 was settled the other way on 2026-11-23** (one glove board, twelve sockets), which is why this board is not the glove's board. It is built for the SO-101 job only (top of this file).

## MCU pins

Checked against ST datasheet DS12589 and WeAct's schematic.

| Signal | Pin | Why |
|---|---|---|
| Mux A, B common | PA2, PA3 | ADC1_IN3, ADC1_IN4 |
| Mux C, D common | PA6, PA7 | ADC2_IN3, ADC2_IN4 |
| Mux select S0..S3 | PA0, PA1, PA4, PA5 | One port, so one register write sets all four. Next to the muxes |
| 595 shift clock | PB3 | SPI1_SCK |
| 595 serial in | PB5 | SPI1_MOSI |
| 595 latch (RCLK) | PB7 | Separate from the shift clock. Timer output capable |
| 595 output enable | PB9 | Active low, 10k pull-up (R69) keeps all drive lines off at boot |

USB goes through the WeAct board's own USB-C, which is wired to the MCU's USB pins. The reader board has no USB connector. 3.3 V comes from the WeAct board's regulator.

The socket's `VREF+` pad is left unconnected on purpose. On the WeAct board the ADC reference is already fed: 3.3 V goes through a ferrite (FB1) to VDDA, and VDDA through a 0 Ω link (R6) to VREF+ (WeAct schematic V1.0 for the 2x12 QFN48 board, read 2026-11-23). None of the twelve pins used here has an LED, button or pull resistor on it on that board.

Net names on this board are 1-based: `DRV1` to `DRV32` are `SC1` to `SC32`. The design doc's `DRV0` to `DRV31` are 0-based, so doc `DRVn` is board net `DRV(n+1)`.

`pinmap.json` lists every drive line (chip, output, shift position) and every sense line (connector pin, mux, channel, pulldown) for the firmware. The firmware should use it as a lookup table.

## Assembly notes

Parts are in `fab/bom.csv`. Everything is on the front except J6.

- **Order of work:** the eight ICs first, then FFC connectors, then resistors and capacitors, sockets last.
- **R1-R64 (pulldowns) sit at 1.27 mm row pitch** beside each mux, on standard 0603 pads. It is tight. Solder each mux before its resistors.
- **R1-R64 can wait.** The value is still open (decision [2]). The Velostat measurement does not hold up a board order: the resistors are fitted by hand afterwards, unless the value comes out extreme enough to change the board (design doc 4.3). (What holds up the order is decision 6, see the top of this file.)
- **R65-R68 are 0 ohm links** between each mux and its ADC pin. A solder blob works. **C9-C12 stay empty** unless you want to try an ADC input filter.
- **A1:** solder two 2x12 female sockets to the board and the 2x12 pin headers to the WeAct board, pins down. USB-C points to the right board edge. The silkscreen marks which side the ADC header goes.
- Test points: MUX A-D (the four ADC inputs), SC32 (one drive line, for the droop measurement), GND and 3V3 (1 mm holes for a wire loop).

## How this was made, and what that means for edits

There is **no KiCad schematic**. `gen_board.py` holds the netlist, placement and routing and writes the `.kicad_pcb`.

- To change the board, edit `gen_board.py` and run `./build.sh`. It regenerates the board, audits it and rebuilds `fab/`.
- `build.sh` overwrites hand edits made in the KiCad PCB editor.
- Do not run "Update PCB from Schematic" in KiCad. With no schematic it would strip the nets.

## What was checked

| Check | Result |
|---|---|
| KiCad DRC, clearances and shorts, at the project rules (0.15 mm) and again at 0.2 mm | 0 violations |
| KiCad DRC, unconnected items | 0 |
| DRC sensitivity: a planted short and a deleted track | Both reported |
| `verify.py`: every functional connection read back from the saved board and compared with the 74HC595, CD74HC4067 and WeAct pin names | All pass |
| Drill counts | 101 vias + 50 component holes plated, 4 mounting holes non-plated, as expected |

Not checked:

- **Part-to-part fit.** Courtyard and silkscreen DRC checks are switched off, because the custom footprints have no courtyards and the pulldowns are closer than KiCad's default courtyards allow.
- **Footprints against physical parts** (the list above).
- **Anything electrical.** No simulation, no bench.

## Open points

- **4 layers was only proposed in the design doc.** It costs more than 2 layers at most fabs. Get the PCBWay quote first. A 2-layer version would need a re-route.
- **Only two of the four mounting holes are at corners** (the 595 column and the connectors take the top-left and bottom-right). Holes are at (4.5, 5), (38, 49), (94, 44) and (94, 64.5) mm from the bottom-left corner.
- **Licence:** the FFC land patterns and pinout follow FlexiTac hardware, which is CC BY-NC 4.0.

## In the design docs

This board is described and reviewed in `docs/hardware-design.md` section 4.13, and its parts are in `docs/parts-list.md` section 2. The review's main finding: the board has two drive and four sense connectors, where the six hand pads need twelve, so it is a bench board for a stock pad or one or two hand pads. How the whole hand connects was settled on 2026-11-23 (decision [6]): a glove board with twelve sockets, not this one.
