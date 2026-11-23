# touchy reader board, rev 1

**Status:** generated 2026-11-22. Passes KiCad DRC and a connection audit. **Not yet checked against real parts.** Nothing here has been built or measured.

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

## Connectors

| Ref | Part | What it carries |
|---|---|---|
| J1 | 32-pin FFC, front | Drive lines. Pin n = SCn, same pinout as the original board, so a stock pad's drive tail plugs in as before |
| J6 | 32-pin FFC, **back**, optional | The same 32 drive lines, for a second pad. **Pin n = SC(33-n)** because the part is mirrored |
| J2 | 16-pin FFC | Sense 0-15 into mux A. Stock pad port: pin n = SRn |
| J3, J4, J5 | 16-pin FFC | Sense 16-31, 32-47, 48-63 into mux B, C, D |

This is a **proposed** answer to open decision [6] (pad-to-board connection): 64 sense inputs on four generic 16-pin connectors and the drive bus on two 32-pin connectors. Hand pads that need a different split will need an adapter or a respin.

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

`pinmap.json` lists every drive line (chip, output, shift position) and every sense line (connector pin, mux, channel, pulldown) for the firmware. The firmware should use it as a lookup table.

## Assembly notes

Parts are in `fab/bom.csv`. Everything is on the front except J6.

- **Order of work:** the eight ICs first, then FFC connectors, then resistors and capacitors, sockets last.
- **R1-R64 (pulldowns) sit at 1.27 mm row pitch** beside each mux, on standard 0603 pads. It is tight. Solder each mux before its resistors.
- **R1-R64 can wait.** The value is still open (decision [2]). The board can be ordered now and the resistors fitted after the Velostat measurement.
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

Written into `docs/hardware-design.md` v0.8 and `docs/parts-list.md` v2.3 on 2026-11-23:

- No USB-C on the reader board. The WeAct board's own connector is used.
- Dev-board sockets are hand-soldered, not placed by the fab. Assembly is by hand throughout, and the fab is PCBWay.
- Decision [5] closed: WeAct STM32G431CBU6 mini. Decision [9]: the pin map above, still marked Proposed there.
- 64 pulldowns and 64 wired sense inputs. The hand pads use 56 of them.
- Mux selects are on PA0/PA1/PA4/PA5, latch on PB7, output enable on PB9.
- Second drive connector J6 on the back, mirrored pin order.
- 595 bit order is the same as the original board: SC1 is QA of the first chip in the chain.

**Open in the design doc (decision [6]):** the hand pads were drawn for six ports of one 32-pin and one 16-pin connector each. This board has two drive and four sense connectors, so it takes two pads at once. A whole hand needs adapters or a respin.
