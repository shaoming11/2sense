# Designing the rev 1 reading board in KiCad, step by step

**Status:** draft v0.2, 2026-11-22. Follows [hardware-design.md](hardware-design.md) v0.7. Like that doc, **everything here is a working draft.** If the design changes, this guide changes with it.

**Scope:** the rev 1 reading board only (design steps B1 to B3 in hardware-design section 8.2). The sensor FPCs are not drawn by hand in KiCad. They come out of `flexitac-gen`.

**Your install:** KiCad 10.0.8 is in `/Applications/KiCad` **[src: read from the app bundle today]**. Most of the videos in section 9 use KiCad 9 or older. The workflow is the same, but some menus and icons have moved.

**Not checked:** menu paths below are written from memory of KiCad and may be named slightly differently in 10.0.8 **[est]**. The same goes for general claims about fab pricing (such as setup fees on "extended" parts): read the fab's current page.

Tags are the same as the design doc: **[src]** checked, **[calc]** arithmetic, **[est]** from memory and not checked, **[bench]** measured.

---

## 0. What a PCB design actually is

Five stages. Each one has a check at the end, and you do not move on until it passes.

| Stage | KiCad tool | You produce | Check before moving on |
|---|---|---|---|
| 1. Decide | none (the design doc) | Pin map, interface contract | Every net has a name and a destination |
| 2. Schematic | Schematic Editor | What connects to what | ERC clean, every pin accounted for |
| 3. Footprints | Footprint assignment | Which physical package each symbol is | Each footprint compared against its datasheet drawing |
| 4. Layout | PCB Editor | Where parts sit and how copper connects them | DRC clean, 3D view looks right, 1:1 paper print fits real parts |
| 5. Fab outputs | Plot / fab plugin | Gerbers, drill, BOM, pick-and-place | The fab's own preview shows every part the right way round |

The schematic is the source of truth. The layout is derived from it and KiCad will not let the two disagree silently. That is why you fix mistakes in the schematic and push them to the board, never the other way.

## 1. What is blocked, and what is not

You can draw most of the schematic today. Four open decisions block specific steps:

| Decision (design doc section 7) | Blocks | What to do meanwhile |
|---|---|---|
| [5] Dev board | Socket symbol and footprint (step 3.4) | Draw everything else. Leave the socket as a placeholder sheet |
| [9] Pin map | Which MCU pins the nets land on (step 3.4) | Use net labels (`MUX_A`, `SPI_SCK`…). Labels do not care which pin they end at |
| [2] Pulldown value | Value field of 56 resistors | Put `10k` in and mark it TBD in a schematic text note. The footprint does not change |
| Interface contract (design doc 8.3): which `SNS` nets each pad and the stock port use | Net names on the connectors and mux inputs (steps 3.2, 3.5) | Use the Proposed mapping in 3.2. Renaming nets later is cheap in the schematic, expensive after layout |
| [6] Pad-to-board connection | Hand-pad connector count, pin counts, positions (steps 3.5, 5.2) | **Proposed 2026-11-22** (design doc 4.6, 8.3): six identical ports, each a 32 pin drive + 16 pin sense connector, the same pair as the stock pad. Positions still wait on cable routing (step A5). **Do not order the board until this is agreed and the positions are set** |

Step B1 (pin map) is the first real task. Open the STM32G431 datasheet pin table and the dev board's pinout side by side and fill in a table with these rows. All pin names below are what to look for, not answers.

| Function | Count | What to check in the datasheet |
|---|---|---|
| ADC1 inputs for mux A, B | 2 | Pins with an `ADC1_INx` function, broken out on the dev board |
| ADC2 inputs for mux C, D | 2 | Pins with an `ADC2_INx` function. Avoid pins shared with ADC1 unless intended |
| SPI SCK, MOSI to the 595 chain | 2 | One SPI peripheral, pins free on the dev board |
| 595 RCLK, OE | 2 | Any GPIO. A timer output pin for RCLK if the drive edge will be a timer event |
| Mux select S0 to S3 | 4 | Four GPIOs **on one port**, so one register write changes all four at once |
| USB D+, D- | 2 | The MCU's USB pins, and whether the dev board already uses them |
| SWD, reset | 3 | Leave alone |

## 2. Set up the project

1. Create `hardware/rev1-reader/` in this repo. In KiCad: File → New Project there. Commit the `.kicad_pro`, `.kicad_sch` and `.kicad_pcb` files. Add `*-backups/` and `fp-info-cache` to `.gitignore`.
2. **Enter the fab's limits before drawing anything.** PCB Editor → Board Setup → Design Rules → Constraints. Copy minimum track width, clearance, via drill and annular ring from the fab's published capabilities page. Do not use numbers from memory or from a video, fabs change them.
3. **Layer count. Proposed: 4 layers** (signal / ground / 3.3 V / signal), over 2 layers. Reason: 88 sensor lines run between eight ICs and the connectors. On 2 layers those tracks cut the ground pour into strips, and the analog readings depend on a solid ground under the sense traces. Cost difference: get it from the fab's quote before deciding. Revisit if the quote is much higher or the board turns out sparse.
4. Set up net classes in Board Setup now, so widths apply automatically later: `Power` (3V3, 5V, GND), `Sense` (SNS*, MUX_*), `Drive` (DRV*), `USB` (D+, D-), `Default`.
5. Use hierarchical sheets, one per block. It keeps each page readable and matches the design doc:
   - `drive.kicad_sch`: the 595 chain
   - `sense.kicad_sch`: pulldowns and muxes
   - `mcu.kicad_sch`: dev board socket
   - `power_usb.kicad_sch`: USB-C, rails, filtering
   - `connectors.kicad_sch`: stock-pad port, hand-pad connectors, test points

## 3. Draw the schematic, block by block

General habits that save hours:

- Connect by **net label**, not by long wires. Two wires with the same label are the same net.
- Name buses consistently: `DRV0`…`DRV31`, `SNS0`…`SNS55`. The firmware and the interface contract use the same names.
- Put a 100 nF capacitor next to every IC's supply pin **in the schematic, drawn beside the chip it belongs to**. At layout you then know which cap goes where.
- Every unused pin gets an explicit "no connect" flag (the X tool). ERC then tells you about pins you forgot, not pins you skipped on purpose.

### 3.1 Drive block (4x 74HC595)

Design doc 4.5. Symbol `74xx:74HC595` is in the stock library **[src: present in the 10.0.8 library]**.

1. Place four. Chain them: `QH'` (serial out) of each to `SER` of the next.
2. `SRCLK` of all four together → `SPI_SCK`. `SER` of the first → `SPI_MOSI`.
3. `RCLK` of all four together → `DRV_RCLK`. **Not tied to SRCLK.** That separation is the point of the redesign (the original ties them, reference-notes section 2).
4. `OE` of all four together → `DRV_OE`, plus a pull-up resistor to 3.3 V. `OE` is active low, so the pull-up keeps all 32 outputs off while the MCU boots. **Proposed**: the original grounds it.
5. `SRCLR` → 3.3 V.
6. Outputs → labels `DRV0`…`DRV31`. Write the bit order down in a text note: which chip and which output is `DRV0`. The firmware needs it.
7. One 100 nF per chip. One test point on one drive line (for the droop measurement, design doc section 5).

### 3.2 Sense block (56 pulldowns, 4x CD74HC4067)

Design doc 4.3 and 4.4. Symbol `74xx:CD74HC4067M` is in the stock library **[src]**.

1. Place one resistor from `SNS0` to GND. Set value `10k` (placeholder, decision [2]), footprint 0603, add the LCSC field (section 4). Then copy it 55 times. Fill fields before copying, not after.
2. Place four muxes. **Proposed mapping** (design doc 8.3: palm and stock pad on `SNS0`…`SNS15`, then thumb, index, middle, ring, little with 8 lines each): mux A takes `SNS0`…`SNS15`, B takes 16…31, C takes 32…47, D takes 48…55. Mark the eight unused inputs on mux D as tied to GND, not floating.
3. `S0`…`S3` of all four together → `MUX_S0`…`MUX_S3` (shared selects, decision [4]).
4. Enable pin (`E`, active low) → GND, so the muxes are always on.
5. Commons → `MUX_A`, `MUX_B` (to ADC1) and `MUX_C`, `MUX_D` (to ADC2).
6. Test point on each common. One 100 nF per chip.
7. **Proposed:** on each mux common, an unpopulated ("DNP") footprint for a series resistor and a capacitor to ground. They cost nothing left empty and let you try an ADC input filter at the bench without a board respin. Fit a 0 Ω link in the series position by default.

### 3.3 Power and USB

Design doc 4.7 and 4.8.

1. USB-C receptacle (a 16-pin USB 2.0 type). `CC1` and `CC2` each get their own 5.1 kΩ to GND. Without them a USB-C host will not supply power.
2. `D+`/`D-` → the MCU's USB pins through the socket. Both `D+` pins of the receptacle join, both `D-` pins join.
3. `VBUS` → the dev board's 5 V input. **Check first** how the dev board selects its power source, and that two USB cables (its own connector plus yours) cannot back-feed each other. The dev board is the WeAct STM32G431CBU6 core board (decision [5], closed 2026-11-23), so check this on WeAct's schematic.
4. The 595s, muxes and pulldown returns all run from the **same 3.3 V that the ADC uses as reference** (design doc 4.7). On rev 1 that rail comes from the dev board's regulator. Look up that regulator's current rating and compare it with the worst-case drive current from design doc section 5.
5. Bulk capacitor (10 µF) where 3.3 V enters your board. Test points on 3.3 V and GND.
6. Add a `PWR_FLAG` symbol on each rail that enters through a connector. Otherwise ERC reports "power input not driven".

### 3.4 Dev board socket (blocked on [5] and [9])

1. Make your own symbol: one box with a pin for every header pin of the dev board, named as the board's silkscreen names them. Do not reuse a generic header symbol, it hides the names.
2. Make the footprint from the dev board's mechanical drawing: two rows of 2.54 mm holes at the board's row spacing.
3. **Print the footprint 1:1 on paper and push the real dev board's pins through it.** Row spacing is the classic error here.
4. Wire the labels from 3.1 to 3.3 to the pins chosen in step B1.

### 3.5 Connectors

1. **Stock-pad port:** one 32-pin (drive) and one 16-pin (sense) 0.5 mm FFC connector, wired with the original pinout. Read the pin order off `references/guide-doc/files/tactile_reading_board_32x16.pdf`, do not assume pin 1 = line 0. **Proposed:** the port's 16 sense lines land on `SNS0`…`SNS15` (mux A) and its 32 drive lines on `DRV0`…`DRV31`, so a stock pad exercises one ADC path end to end.
2. The stock library has generic 0.5 mm FFC footprints (Hirose FH12, TE, Amphenol, 16 and 32 way) **[src: present in 10.0.8]**, but the parts in the parts list are different manufacturers (LCSC C283153, C2856801). **Draw or import the footprint for the exact part** from its datasheet. Do not assume a same-pitch footprint from another maker fits: the mounting tabs differ.
3. **Three things kill FFC designs. Check each against the datasheet and the physical cable:**
   - **Contact side.** Top-contact or bottom-contact connector, against which face of the FPC tail has the gold fingers.
   - **Pin 1 end.** A cable with contacts on the same side at both ends ("A type") and one with opposite sides ("B type") reverse the pin order differently. Trace line 0 from pad, through extender, through cable, to the connector, on paper.
   - **Mirroring.** A footprint drawn from the wrong view is mirrored and cannot be fixed after fabrication.
4. Hand-pad connectors, **proposed** (decision [6], design doc 8.3): five more copies of the stock-pad pair, one per finger, with all 32 drive pins on the shared `DRV` bus and only the 8 signal-carrying sense pins wired to `SNS`. The stock-pad port doubles as the palm port. Which 8 of the 16 sense contacts carry signals comes from each pad's `pinout.csv` (in `hardware/fpc/build/*__project_review_bundle.zip`), not from assumption.

### 3.6 Finish the schematic

1. Tools → Annotate Schematic (assigns R1, U1…).
2. Inspect → Electrical Rules Checker. Fix or consciously waive every item. Zero unexplained warnings.
3. Read each sheet against the design doc's section 3 diagram, line by line.
4. Plot a PDF and commit it. This is the output of step B2.

## 4. Assign and verify footprints

1. Tools → Assign Footprints. Starting points, **each to be verified against the part's datasheet package drawing**:

   | Part | Package on the parts list | Stock footprint to compare against | Tag |
   |---|---|---|---|
   | SN74HC595NSR | TI "NS", a 16-pin SOP wider than standard SOIC | `Package_SO:SO-16_5.3x10.2mm_P1.27mm` | [est] verify body width |
   | CD74HC4067M96 | 24-pin wide SOIC | `Package_SO:SOIC-24W_7.5x15.4mm_P1.27mm` | [est] verify |
   | Resistors, capacitors | 0603 | `Resistor_SMD:R_0603_1608Metric`, `Capacitor_SMD:C_0603_1608Metric` | standard |
   | USB-C | depends on the LCSC part chosen | match by exact part number | pick part first |

   The 595 is the trap: the "NS" package and the common narrow SOIC-16 look the same in a symbol and do not fit each other's pads.
2. Add a field named `LCSC` to every symbol with the part's LCSC number (C496123, C191873, and so on, from the parts list). The assembly BOM is generated from this field. Use Tools → Edit Symbol Fields to fill it as a table.
3. Tool to look at **[est, not used here yet]**: `easyeda2kicad` converts an LCSC part number into a KiCad symbol and footprint. Still compare the result with the datasheet.

## 5. Lay out the board

Open the PCB Editor, then Tools → Update PCB from Schematic. Everything lands in a pile with thin "ratsnest" lines showing what must connect.

### 5.1 Order of work

Placement is most of the job. Routing a well-placed board is easy and routing a badly placed one is impossible.

1. **Board outline** on `Edge.Cuts`. Add mounting holes now.
2. **Connectors first.** Their positions come from step A5 (where the tails arrive from the hand), not from what is convenient for routing. This is the reason the board cannot be ordered before A5.
3. **Dev board socket.** Keep its USB and debug connectors reachable.
4. **Muxes next to the sense connectors, with the 56 pulldowns between connector and mux.** Each sense line should go connector → resistor → mux input with no detours.
5. **595s next to the drive connector.**
6. **Decoupling caps** touching the supply pin of their own IC, on the same side of the board.
7. Test points at the board edge where a scope probe can reach.

### 5.2 Routing rules for this board

| Rule | Why |
|---|---|
| Layer 2 is unbroken ground. No tracks on it | Every signal's return current flows directly under it. Gaps force it to detour, and that is where noise comes from |
| Sense traces and mux commons stay away from `SPI_SCK`, `DRV_RCLK` and the drive lines | Those switch at full swing while the ADC is sampling the sense side |
| Mux commons to ADC pins: as short as possible | High-impedance nodes. Everything they run past couples in |
| Do not run sense traces parallel to drive traces on adjacent layers | Same reason. Cross at right angles if they must cross |
| USB `D+`/`D-` routed as a pair, short, same length, over ground | Full-speed USB is forgiving at this length, but keep the pair together |
| A ground via next to every decoupling cap's ground pad | Short path from cap to plane |
| Power tracks wider than signal tracks | Set by the `Power` net class from step 2 |

Route in this order: USB pair, mux commons, decoupling, sense lines, drive lines, digital control, then pour the remaining copper as ground on the outer layers and stitch it to layer 2 with vias.

### 5.3 Silkscreen

Label every connector with its function and pin 1. Label every test point with its net name. Print the board name, revision and date. Mark which way the dev board plugs in. On the bench you read the board, not the schematic.

## 6. Check the layout

1. Inspect → Design Rules Checker. Zero errors, and zero unconnected items.
2. View → 3D Viewer. Look for connectors facing inward, parts overlapping, the dev board colliding with FFC latches.
3. **Print the top layer 1:1** and lay the real parts on it: dev board, FFC connectors if you have them, an FFC cable in its connector.
4. Walk the three FFC checks from 3.5 again, now on the real layout.
5. Confirm each design-doc "evaluate" test has the test point it needs: ADC inputs (4.2), a drive line (section 5), 3.3 V and GND (4.7).

## 7. Generate fab files

1. Gerbers and drill files: File → Fabrication Outputs. Use the layer list and settings from **the fab's own KiCad instructions**, they publish one.
2. BOM with the `LCSC` column, and the component placement (position) file.
3. **[est, verify in the Plugin and Content Manager]:** there is a community "Fabrication Toolkit" plugin that produces Gerbers, BOM and position file for JLCPCB in one click.
4. Upload all three. **In the fab's assembly preview, check the rotation and pin 1 of every IC and both FFC connectors.** Rotation conventions differ between KiCad and fab part libraries, and a wrong rotation is assembled exactly as shown.
5. Check each LCSC part is in stock and whether it is a "basic" or "extended" part, since extended parts carry a setup fee (design doc 4.11 says to watch this).
6. Commit the exact files you uploaded, tagged with the revision.

## 8. Before pressing order

- [ ] Decisions [2], [5], [6], [9] are closed, or their placeholders are deliberate
- [ ] Connector positions come from step A5
- [ ] ERC and DRC clean
- [ ] Every footprint checked against its datasheet, dev board socket checked on paper
- [ ] FFC contact side, pin 1 and cable type traced end to end for the stock pad
- [ ] Fab preview rotations checked
- [ ] Someone else, or you after a night's sleep, has read the schematic PDF once

## 9. Videos

All links found by search on 2026-11-19. I have not watched them, so the "why" column is from titles and channel descriptions, and durations are as YouTube listed them.

### Watch first: KiCad itself

| Video | KiCad version | Length | Why |
|---|---|---|---|
| [DigiKey, "KiCad 9.0 – Getting Started", Part 1](https://www.youtube.com/watch?v=0WCi1rhueH4) of 7 ([playlist](https://youtube.com/playlist?list=PLEBQazB0HUyQ5YJSdCBb79orXaR3Uk5vm)) | 9 | 7 short parts, 4 to 18 min each | The basic loop on a tiny project: schematic, custom symbol, footprint, layout, Gerbers and BOM |
| [EmbeddedU, "Kicad 10 Made Simple From Zero Experience To A Real PCB"](https://www.youtube.com/watch?v=g3vxpdG1chs) | 10 | 2:10 | Same ground in the version you have installed, so the menus match |
| [The Design Graveyard, "Learn KiCAD10 in 7 steps"](https://www.youtube.com/watch?v=3NSjzMN1xyc) | 10 | 0:32 | Shorter alternative to the one above |

Pick one of the KiCad 10 videos or the DigiKey series. You do not need all three.

### Then: a full MCU board, start to finish

| Video | KiCad version | Length | Why |
|---|---|---|---|
| [Phil's Lab #165, "KiCad 9 Hardware Design Tutorial (TI MSPM0) (1/2 Schematic)"](https://www.youtube.com/watch?v=O-zNn5k5Bn4) | 9 | 1:56 | Schematic for an MCU board with USB and power. Different MCU, same decisions as section 3 |
| [Phil's Lab #166, "(2/2 PCB)"](https://www.youtube.com/watch?v=igQWdVGZGpI) | 9 | 2:32 | Placement and routing of that board. Maps onto section 5 |
| [Phil's Lab #65, "KiCad 6 STM32 PCB Design Full Tutorial"](https://www.youtube.com/watch?v=aVUqaB0IMh4) | 6 | 1:40 | An STM32 with USB through to JLCPCB assembly. Old menus, but it is the same chip family. Most useful for rev 2, when the bare chip goes on the board |

### Design process and fundamentals

| Video | Length | Why |
|---|---|---|
| [Phil's Lab #87, "How To Learn PCB Design"](https://www.youtube.com/watch?v=aODkA2mrimQ) | 0:19 | His learning path and resource list. Watch before the long ones |
| [Phil's Lab #88, "Mixed-Signal Hardware/PCB Design Tips"](https://www.youtube.com/watch?v=v6fTa6LRJLI) | 0:18 | Analog next to digital, which is this board. Shown in Altium, the ideas are tool-independent. Sponsored video |
| [Rick Hartley, "How to Achieve Proper Grounding"](https://www.youtube.com/watch?v=ySuUZEjARPY) (Altium) | 2:20 | Why the ground plane rule in 5.2 exists. Long, the most-cited talk on the subject |
| [Robert Feranec with Rick Hartley, "Ground in PCB Layout - Separate or Not Separate?"](https://www.youtube.com/watch?v=vALt6Sd9vlY) | 1:03 | Whether to split analog and digital ground. Relevant to the VDDA and sense-side layout |
| [element14, "How Do ADCs Work?"](https://www.youtube.com/watch?v=g4BvbAKNQ90) | 0:10 | Background for design doc 4.2 |

### Ordering assembled boards

| Video | Length | Why |
|---|---|---|
| [Predictable Designs, "How to order assembled PCB boards using KiCad"](https://www.youtube.com/watch?v=xtjz5a2VKNY) | 0:14 | Section 7, start to finish |
| [Signal Drift, "Designing a PCB in KiCad for JLCPCB Assembly"](https://www.youtube.com/watch?v=0RzE770XXYA) | 0:32 | Designing with the fab's part library in mind from the start |

**Suggested order:** Phil's Lab #87 → one KiCad 10 beginner video, following along with a throwaway project → Phil's Lab #165 while drawing section 3 → #166 while doing section 5 → Hartley before routing the sense side → an ordering video before section 7.

Written reference: the official [Getting Started in KiCad](https://docs.kicad.org/9.0/en/getting_started_in_kicad/) (link is the 9.0 edition, check for a 10.0 one).

## 10. Changelog

- **v0.2, 2026-11-22:** hand FPCs designed (design doc 4.6). Sense lines 62 → 56, six identical 32 + 16 pin ports proposed, sense mapping follows the interface contract.
- **v0.1, 2026-11-19:** first draft.
