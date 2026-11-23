# Hardware design: whole-hand FlexiTac readout

**Status:** draft v0.8, 2026-11-23. Nothing built or measured yet. The rev 1 reading board exists as generated files in `hardware/rev1-reader/` (not ordered, not checked against real parts). Parts bought so far are in [orders.md](orders.md), and this version is brought into line with them. **Everything in here is a working draft and open to redesign**, including the MCU, the topology and the pad layout.
**Companion docs:** [reference-notes.md](reference-notes.md) (what the original does, with sources), [parts-list.md](parts-list.md) (what to buy) and [kicad-pcb-guide.md](kicad-pcb-guide.md) (how to draw the rev 1 board in KiCad, steps B1 to B3).

How to read the confidence tags:

| Tag | Meaning |
|---|---|
| **[src]** | Checked against the paper, schematic, BOM or firmware. Details in reference-notes. |
| **[calc]** | My arithmetic from sourced numbers. The formula is shown. |
| **[est]** | Came from the design chats or from memory of a datasheet. Not checked yet. |
| **[bench]** | Measured on real hardware. None yet. |

Rule for this doc: an **[est]** only becomes a fact when a datasheet page or a bench number replaces it.

---

## 1. Goal and requirements

FlexiTac demos a 12 x 32 pad on a gripper. I am demoing on a **human hand**, so I need full-hand coverage from one readout that is cheap and fast enough for the visuo-tactile pipeline.

| Requirement | Target | Why | Status |
|---|---|---|---|
| Coverage | 5 full-length fingers + palm | Grasp and release events happen along the whole finger, not just the tip | proposed |
| Taxel count | 1,360 as drawn (target was ~1,500) | 2 x 2.5 mm on all five digits, 4.5 x 4 mm on the palm. The generator takes one pitch per pad, so the finer-at-the-tip idea is dropped for rev 1 (4.6) | proposed |
| Frame rate | >= 100 Hz whole hand | Matches the original, so sim calibration and policies see the same rate | **agreed 2026-11-19** |
| Resolution | Raw 12-bit logged | Original throws away 2 of its 10 bits | proposed |
| Frame integrity | Detect every dropped or corrupt frame | Needed to time-align with video | proposed |
| MCU count | 1 | MCU is ~80% of the original unit cost, and N boards means N clocks to sync | proposed |
| Wearable | Pads on the palm side of a one-size cotton glove (amazon.ca B07ZMXNCQ5), board on the back of the hand or wrist | Human hand demo. Glove chosen by the user 2026-11-22 | **glove fixed, attachment and cable routing proposed (4.6)** |

The frame-rate target drives almost every other choice, so it gets settled first.

---

## 2. Where the original runs out

Full detail in [reference-notes.md](reference-notes.md). The short version:

- One ADC reads one taxel at a time. 100 Hz on 512 taxels means **19.5 µs per taxel**: 13 µs of conversion plus about 6.5 µs of loop and serial overhead. **[calc]**
- Frame time is therefore linear in cell count. The same scheme on the whole-hand grid of 1,792 cells (32 drive x 56 sense, section 4.6) gives about **29 Hz**. **[calc: 1,792 x 19.5 µs = 34.9 ms]**
- Their own hand solutions stay small: fingertip-only arrays of 74 to 332 taxels per finger on LEAP and Dex3, each sized for its own board, and one glove photo with no published specs. **[src]**

So the paper's design does not scale to a dense hand by just adding channels. The bottleneck is the serial conversion, and the fix has to attack that.

---

## 3. Rev 1 architecture

```
                 3.3 V (same rail as ADC reference)
                      |
   SPI + RCLK + OE    v
MCU ------------> 4x 74HC595 -----> 32 drive lines (shared bus, every pad)
 ^                                        |
 |                                   [ Velostat taxels ]
 |                                        |
 |                                  64 sense inputs (the hand uses 56), each
 |                                  with its own pulldown R to GND (before the mux)
 |                                        |
 |  select lines                          v
 +--------------> 4x CD74HC4067 (64 ch) --+--> mux A, B -> ADC1
 |                                        +--> mux C, D -> ADC2   (converted at the same instant)
 |
 +--> native USB (full speed) --> host
```

Scan loop, per frame:

```
for each drive line d in 0..31:        # 32 steps
    latch d high on the 595s           # every pad's column d goes live
    wait t_settle                      # all sense lines settle together, once
    for each mux channel c in 0..15:   # 16 steps
        ADC1 converts mux A then B, ADC2 converts mux C then D   # 4 lines per channel
```

Frame time: `T = D x [ t_settle + C x t_mux + (S / K) x t_conv ]`

- D = 32 drive lines, C = 16 mux channel changes per drive step, t_mux = settle after each change
- S / K = 64 mux inputs / 2 ADCs = 32 conversions per drive step (the generated board wires all 64 inputs, the hand pads use 56 of them, and the fingers use at most 28 of the 32 drive lines, so the table below is the worst case: skipping the unused inputs and steps only makes it faster)

| Case | t_settle | t_mux | t_conv | Per drive step | Frame | Rate | Tag |
|---|---|---|---|---|---|---|---|
| Chat's number (assumes mux settle is hidden) | 8 µs | 0 | 1 µs | 40 µs | 1.3 ms | ~780 Hz | [est] |
| Conservative | 20 µs | 3 µs | 5 µs | 228 µs | 7.3 ms | ~137 Hz | [calc] |
| What 100 Hz actually needs | 20 µs | 3 µs | **up to 7.6 µs** | 312 µs | 10 ms | 100 Hz | [calc] |

The last row is the useful one. **The 100 Hz target leaves about 7.6 µs per conversion.** Rev 1 does not need the aggressive 1 µs figure to work. It can start with long, safe ADC sampling times and tighten later. That is a lot of margin on the riskiest estimate in the design.

---

## 4. Layer by layer

Each layer: what the original does, what is wrong with that for a hand, the fix, and how I will know the fix worked.

### 4.1 MCU

- **Previous:** Arduino Nano (ATmega328P, 16 MHz, 8-bit). **[src]**
- **Gap:** one ADC, no native USB, 5 V only, and ~$25 of a ~$30 unit. One Nano per 512 taxels. **[src]**
- **Fix:** STM32G431. Two ADCs, DMA, timers, native USB, 3.3 V. **[est]** on the exact feature set until I have the datasheet open. Rev 1 uses a **WeAct STM32G431CBU6 core board** plugged into my PCB: two ordered 2026-11-20 at C$8.89 each, due 2026-12-05 **[src: [orders.md](orders.md)]**. Rev 2 puts the bare chip on the board.
- **Check on arrival:** the chip marking reads STM32G431CBU6, and the board's pins match `hardware/rev1-reader/pinmap.json`.
- **Evaluate:** scan runs with zero dropped conversions and CPU headroom to spare. Cost per taxel.

### 4.2 ADC

- **Previous:** 10-bit, clocked at 1 MHz truncated to 8 bits. **[src]** That clock is above the 50 to 200 kHz I recall the ATmega datasheet asking for at full accuracy **[est]**.
- **Gap:** one line at a time, accuracy traded for speed, bits discarded.
- **Fix:** two 12-bit ADCs in dual simultaneous mode. Two sense lines sampled at the same instant.
- **Open risk:** the "1 µs per conversion from a 10k source" claim is **[est]**. A rough RC check supports it (5 pF sample cap x 10k = 50 ns, and 12 bits needs about 9 time constants, so ~0.5 µs), but ST's datasheet has a table of maximum source resistance per sampling time and it is more conservative than raw RC. Check that table before trusting anything under ~5 µs. Section 3 shows 100 Hz needs only 7.6 µs.
- **Evaluate:** rest noise per taxel in LSB. ADC1 vs ADC2 striping under 1% after calibration. Confirm ST erratum ES0431 dual-mode issues do not show up **[est]**.

### 4.3 Sense-line termination

- **Previous:** one pulldown (R1) **after** the mux, on the ADC node. Unselected sense lines float. **[src]**
- **Gap:** a sense line only gets a defined voltage once the mux selects it. For a hand, the bigger problem is that this forces the scan order in 4.4.
- **Fix:** one pulldown on **every** sense line, before the mux. After each drive step all the lines settle in parallel, so settling is paid 32 times per frame, not once per taxel.
- **Cost of the fix:** every pressed taxel on the live drive line now draws current all the time. See section 5.
- **Value is open.** 10k is carried over from the original BOM, but the right value depends on the Velostat taxel resistance range, which nobody has published. `V = Vdd x R_pd / (R_pd + R_taxel)`, so R_pd should sit near the middle of the taxel's working resistance range. **Measure a Velostat sample before the board order** (copper tape and a multimeter is enough for a first number).
- **On the generated board:** R1 to R64, one on each of the 64 mux inputs, 10k as a placeholder, 0603 pads at 1.27 mm row pitch beside each mux **[src: `hardware/rev1-reader/fab/bom.csv`, README]**. Assembly is by hand, so they can be left off and fitted after the Velostat measurement.
- **Evaluate:** smear test: press one taxel, check the next one in scan order stays at baseline. Sweep t_settle down until smear appears.

### 4.4 Mux topology and scan order

- **Previous:** one 4067 into one ADC pin. Loop is mux outer, drive inner: 16 mux switches and 512 drive steps per frame. **[src]** The 32 x 32 board adds a second mux on the same ADC node. **[src]**
- **Gap:** 16 or 32 sense lines per board, strictly one at a time.
- **Fix:** 4x 4067 (64 channels. The hand uses 56 and the generated board wires all 64. Three muxes would give 48, which is not enough). Loop flipped to **drive outer, mux inner**, which per-line termination makes possible. Two mux outputs per ADC.
- **Open decision, select lines.** The chat described shared select lines *and* "one mux switches while the other converts". Those two cannot both be true: with shared selects all four muxes switch together. Options:
  - **Shared selects (4 pins):** one switch gives 4 lines. Mux settle is paid 16 times per drive step. Simple.
  - **Two select groups (8 pins):** group X switches while group Y converts. Hides the mux settle entirely. Costs 4 pins.
  - **Recommendation:** shared selects for rev 1. The mux common node settles in a few µs **[est]** and the 100 Hz budget already includes it (section 3), so interleaving is not needed. Revisit only if the frame-rate target goes up.
- **On the generated board:** shared selects on PA0, PA1, PA4, PA5 (one port, one register write). Mux A and B commons go to ADC1 (PA2, PA3), C and D to ADC2 (PA6, PA7). Each common has a 0 Ω link (R65 to R68) and an empty capacitor footprint (C9 to C12) for trying an input filter. Mux channel c of mux X reads sense index 16 x X + c **[src: `hardware/rev1-reader/pinmap.json`]**.
- **Evaluate:** read a taxel right after a mux switch and again after a long wait. They should match. Frame time should match the formula in section 3.

### 4.5 Drive lines

- **Previous:** 4x 74HC595 bit-banged on D2/D3, RCLK tied to SRCLK, #OE grounded. **[src]** The double clock at row start exists because the output latch lags the shift register by one clock.
- **Gap:** no control of when outputs change relative to the ADC, and one board drives one pad.
- **Fix:** 595 chain on hardware SPI with separate RCLK and OE pins, so the drive edge is a timer event. **Shared drive bus:** drive line j goes to every pad, so one step energises column j on all six pads.
- **On the generated board [src: `pinmap.json`, README]:** shift clock on PB3 (SPI1_SCK), data on PB5 (SPI1_MOSI), latch on PB7, output enable on PB9 with a 10k pull-up (R69) so every drive line is off until firmware enables it. The board names the drive lines `SC1` to `SC32`, as the original does. Where these docs say `DRV0` to `DRV31`, `DRVn` is `SC(n+1)` **(proposed naming)**. Bit order is the original's: shift 32 bits MSB first, and the last bit clocked lands on QA of U1, which is `SC1`. The bus leaves on two connectors: J1 on the front (pin n = SCn) and J6 on the back, which is mirrored (pin n = SC(33-n)).
- **Evaluate:** scope the drive edge against the ADC trigger. A pad with fewer than 32 drive lines should just show masked steps.

### 4.6 Sensor topology: the hand FPCs

- **Previous:** one 12 x 32 pad at 2 mm, 24 x 64 mm, about 15 cm². **[src]**
- **Gap:** a hand needs full finger length on five digits plus the palm, on a glove, with tails that do not lie on another pad.
- **Fix (Proposed, generated, not ordered):** four FPC designs, six pads, **1,360 taxels on 32 drive x 56 sense lines**. Files in `hardware/fpc/`. Rebuild with `python3 hardware/fpc/generate.py`.

#### The hand it is sized for

"Standard hand" here is the midpoint of the male and female means in Greiner 1991, *Hand Anthropometry of U.S. Army Personnel* (NATICK/TR-92/011, 1,003 men and 1,304 women, hand flat). The values were read off scanned pages, so each is good to about 1 mm. Midpoints are **[calc]**, the F and M columns are **[src]**.

| Measurement (mm) | Female mean | Male mean | Midpoint used | F 5th | M 95th |
|---|---|---|---|---|---|
| Hand length | 180.7 | 194.1 | 187 | 165.3 | 210.9 |
| Hand breadth at the knuckles | 79.5 | 90.4 | 85 | 73.5 | 97.6 |
| Palm length (base of middle finger to wrist crease) | 100.9 | 110.5 | 106 | 92.0 | 120.8 |
| Wrist breadth | 57.0 | 65.8 | 61 | 51.5 | 73.5 |
| Thumb length | 63.5 | 69.7 | 66.6 | 55.8 | 77.5 |
| Index length | 69.6 | 75.3 | 72.5 | 61.9 | 83.5 |
| Middle length | 77.2 | 83.8 | 80.5 | 69.1 | 92.9 |
| Ring length | 72.2 | 79.2 | 75.7 | 64.2 | 88.0 |
| Little length | 58.3 | 64.7 | 61.5 | 50.8 | 72.8 |
| Breadth at the last joint: index / middle / ring / little | 17.3 / 17.1 / 15.8 / 14.7 | 20.1 / 19.8 / 18.5 / 17.4 | 18.7 / 18.5 / 17.2 / 16.1 | little 12.9 | index 22.8 |
| Thumb breadth at its joint | 20.6 | 24.0 | 22.3 | 18.6 | 26.4 |

Cross-check: ANSUR II (2012) gives hand length within 1 mm of these and hand breadth 1.2 mm narrower. Its palm length is 6 to 8 mm longer because it measures to a different wrist landmark. **[src]**

The glove gives no dimensions to design to. The listing says one size, 21.8 cm long, cotton and polyester, "slightly stretchable", with no size chart. Reviews call it loose and mention thick seams along the fingers. **[src: amazon.ca listing B07ZMXNCQ5, read 2026-11-22]** So the pads are sized to the hand, and the loose glove is why they are fixed at the fingertip (below).

#### What the generator forced

`flexitac-gen` takes one pitch per pad, makes rectangles, and limits a tail to 80 mm. Running it on the draft 8 x 30 finger pad changed the layout **[src: generator output]**:

| Finger pad layout | Board width across the finger | Where the extra width sits | Where the tails go |
|---|---|---|---|
| Draft: tail at the finger base, 8 x 30 at 2 mm | 22.7 to 24.3 mm | Trace lanes down both sides of the field | Onto the palm, on top of the palm pad |
| **Chosen: tail off one long side** | 21.9 mm | 6.4 mm of trace fan-in on one side only | Round the side of the finger to the back of the hand |

Neither board is narrower than a finger: the index is 18.7 mm wide at its last joint, and an 8-line field is 15 mm before any traces. Width does not separate the two layouts. The tails do: ten tails from the finger bases would lie on the palm pad and press on its taxels. So the side tail is chosen for where the tail goes, and it costs a strip of traces wrapped onto one side of each finger.

#### The three designs

All numbers are generator output **[src]** unless tagged.

| | Long finger | Short finger | Thumb | Palm |
|---|---|---|---|---|
| Used on | index, middle, ring | little | thumb | palm |
| Grid | 28 across-finger lines x 8 lengthwise lines | 24 x 8 | 18 x 8 | 22 across-palm lines x 16 wrist-to-finger lines |
| Pitch | 2.5 mm along the finger, 2 mm across | same | same | 4 mm along the hand, 4.5 mm across |
| Taxels | 224 | 192 | 144 | 352 |
| Taxel field | 68.5 x 15 mm | 58.5 x 15 mm | 43.5 x 15 mm | 69.5 x 86 mm |
| Board body without tail | 71.6 x 21.9 mm | 61.6 x 21.3 mm | 46.6 x 20.5 mm | 76.6 x 93.2 mm |
| Drive FPC | 28 lines, 32 pin tail, 25 mm | 24 lines, 32 pin tail, 25 mm | 18 lines, 32 pin tail, 25 mm | 22 lines, 32 pin tail, 30 mm |
| Sense FPC | 8 lines, 16 pin tail, 35 mm | 8 lines, 16 pin tail, 35 mm | 8 lines, 16 pin tail, 35 mm | 16 lines, 16 pin tail, 40 mm |
| Tail exit | middle of one long side | middle of one long side | middle of one long side | wrist end |
| Design file | `designs/finger_long.json` | `designs/finger_short.json` | `designs/thumb.json` | `designs/palm.json` |

Totals **[calc]**: 3 x 224 + 192 + 144 + 352 = **1,360 taxels**. Sense lines 5 x 8 + 16 = **56**. Drive lines: at most 28 of the 32.

Choices inside that table, each open to change:

- **Uniform 2.5 mm along the finger.** The earlier plan was 2 mm at the tip and 3 mm below. One pad cannot have two pitches in the generator, and 32 drive lines at 2 mm cover only 64 mm of an 80 mm middle finger.
- **Two finger lengths, not one or four.** One shared length would have to fit the little finger and would leave 20 mm of the middle finger bare. Four lengths means four designs to order. Two gives the fit below.
- **The thumb gets its own shorter pad** (decision 7). The generator always puts the tail in the middle of the long side. On the 58.5 mm short pad that is 21 to 37.5 mm from the tip, and the thumb's one joint is at about 33 mm, so the tail would wrap round the joint. An 18-line pad puts the tail at 13.5 to 30 mm, on the end segment, and stops 23 mm short of the thumb's base.
- **Palm at 16 sense lines so it uses a 16 pin tail** like the stock pad. That set the 4.5 mm pitch across the palm.
- **Every tail is 32 pin (drive) or 16 pin (sense), the stock pad's pair.** Unused contacts are isolated. The 32 pin and 16 pin cables already ordered fit every pad, and any pad can be tested alone on a stock-style port.
- **The two tails of a pad sit on top of each other.** They are 10 mm different in length so the two connectors do not stack.
- **No masked cells.** Taxels over the joint creases are kept and can be ignored in firmware.
- **Pads sit on the outside of the glove**, so objects press on the laminate and not through fabric, and the tails never pass through the cloth.

#### Where the joints and the tails land

Two sources place the joints differently, by two to three drive lines. Distances are from the fingertip, in mm, for the standard hand **[calc]**. "X-ray" is joint position as a fraction of finger length (Buryanov & Kotiuk 2010, 66 adults) times the lengths above. "Skin" is the midpoint of Greiner's surface link lengths; his index-finger rows do not add up to his own index total, so treat that column with suspicion.

| Digit | Last joint, X-ray / skin | Middle joint, X-ray / skin | Drive tail covers | Tail lands on |
|---|---|---|---|---|
| Index | 20 / 27 | 43 / 49 | 26 to 42.5 | Middle segment. Touches the middle joint on the X-ray numbers, overlaps the last joint by 1 mm on the skin numbers |
| Middle | 21 / 27 | 48 / 53 | 26 to 42.5 | Middle segment, 1 mm over the last joint on the skin numbers |
| Ring | 21 / 28 | 47 / 51 | 26 to 42.5 | Middle segment, 2 mm over the last joint on the skin numbers |
| Little | 21 / 25.5 | 41 / 42 | 21 to 37.5 | Middle segment on the X-ray numbers. **4.5 mm over the last joint on the skin numbers** |
| Thumb | 33 / 33 (one joint) | none | 13.5 to 30 | End segment, 3 mm clear of the joint |

The sense tail is narrower (8.5 mm) and sits inside the drive tail's span. The tail position is the least certain part of the fit: every finger is within a few mm of a joint, and the two sources disagree by more than that. **This is the first thing to look at on the paper mock-up.** If a tail sits on a joint, change the line count of that pad to move it.

#### Fit on the standard hand **[calc]**

| Pad on | Field length / digit length | Covered |
|---|---|---|
| Index | 68.5 / 72.5 | 94% |
| Middle | 68.5 / 80.5 | 85% (12 mm bare at the base) |
| Ring | 68.5 / 75.7 | 90% |
| Little | 58.5 / 61.5 | 95% |
| Thumb | 43.5 / 66.6 | 65% (23 mm bare at the base, see the thumb note above) |
| Palm | 76.6 mm body in an 85 mm breadth, 93.2 mm body in a 106 mm palm length | 4 mm spare each side, 13 mm spare in length |

Who it does not fit **[calc]**:

- **Small hands.** A 5th percentile female index finger is 61.9 mm, so the long pad overhangs onto the palm by about 10 mm. Her hand is 73.5 mm wide, 3 mm narrower than the palm pad. Her little finger is 12.9 mm wide at the last joint, 2 mm narrower than the field.
- **Large hands.** On a 95th percentile male middle finger (92.9 mm) the long pad covers 74%.
- **The palm pad is the wrong shape at the wrist end.** Its trace lanes make it widest there: about 71 mm at the finger end and 76.6 mm at the wrist end **[src: generator outline]**. A hand narrows the other way, to 61 mm at the wrist crease. The pad stops about 13 mm short of the wrist crease, where the hand is wider than at the crease, but how much wider is not in the tables **[est]**. The pad also lies across the thumb muscle, which moves. Expect the pad to buckle there when the hand cups. Check on the paper mock-up before ordering.

#### On the glove (Proposed, untested)

- **Which side:** all pads on the palm side. A finger pad can be turned end for end, which moves its tail to the other side of the finger and reverses the drive-line order (firmware map). So the same design works on either hand: index tail on the thumb side, little-finger tail on the outer side, middle and ring tails through the gaps between fingers.
- **Bending:** the laminate does not stretch and the palm side of a finger gets shorter when it bends. A pad glued along its whole length would buckle at each joint. **Proposal:** fix each finger pad at the fingertip only and hold the rest under two or three loose fabric loops, so the pad slides toward the palm as the finger closes **[est: not tested, and the slide distance is not known]**.
- **The fan-in strip on the side of the finger** bends edge-on when the finger bends, which a flat FPC resists. This is the main mechanical risk of the side tail. If the mock-up shows it wrinkling, the fallback is a 6-line field (11 mm) so the whole board stays on the palm side.
- **Tail to board:** a 25 to 35 mm tail should reach the back of the finger **[est: about 18 mm of wrap on a 20 mm finger, not checked on a hand]**, not the back of the hand. Each tail then needs an FFC extender and a cable with slack over the knuckle (step A5). Twelve extenders on a glove is bulky. **Only four are ordered** (two 32 pin, two 16 pin) **[src: [orders.md](orders.md)]**, enough for two pads, so this routing needs four more of each before a whole hand can be wired. The alternative is redrawing the tails as long L shapes by hand in rev 2.
- **Lamination:** the palm body (76.6 x 93.2 mm) fits one A6 sheet (105 x 148 mm) **[calc]**.

#### Evaluate

- **Before any order:** print `hardware/fpc/build/print_1to1_fingers.pdf` and `print_1to1_palm.pdf` (A4) at 100% (check the 50 mm bar), cut the outlines, and tape them to the glove while wearing it. Make a fist. Look for: pads overhanging, the palm pad buckling at the thumb, the side strip wrinkling, tails that cannot reach.
- Crosstalk test: press two taxels on one sense line, measure the shift on a third unpressed one.
- Coverage map against the MANO hand regions.

- **Why crosstalk does not grow with the hand:** each sense line only touches its own pad's 18 to 28 taxels, about the same as a stock pad's 32.

### 4.7 Power and analog rail

- **Previous:** 5 V from the Nano, no decoupling capacitors anywhere on the board. **[src]**
- **Gap:** a 5 V divider into a 3.3 V ADC is out of range, and supply noise goes straight into the reading.
- **Fix:** 595s, muxes and pulldowns all on the 3.3 V rail that is also the ADC reference. The reading is then a ratio and supply drift cancels. 100 nF on every IC, ground plane, filtered VDDA, an analog test point.
- **On the generated board [src: `fab/bom.csv`, README]:** eight 100 nF capacitors, one per IC, and one 10 µF bulk capacitor. Four layers with a ground plane and a 3.3 V plane (4 layers is still Proposed). 3.3 V comes from the WeAct board's regulator. Test points on the four mux commons, on `SC32`, on GND and on 3.3 V.
- **Open:** the reader board has **no ferrite or VDDA filter**. Whether the WeAct board filters its VDDA, and whether its ADC reference is the same 3.3 V the dividers run from, is not recorded anywhere in the repo. Check WeAct's schematic before trusting the ratio argument above.
- **Side effect to check:** HC logic at 3.3 V is slower and has higher on-resistance than at 5 V **[est]**. That feeds the droop in section 5.
- **Evaluate:** rest noise on USB power vs a bench supply. A small difference means the rail is fine.

### 4.8 Link to host

- **Previous:** UART into the Nano's USB bridge at 2 Mbaud, about 200 kB/s, which caps a 514 byte frame at 389 Hz. **[calc]**
- **Gap:** a whole-hand frame is 2,040 bytes (1,360 taxels packed at 12 bits) to 3,584 bytes (the full 32 x 56 grid at 2 bytes a cell). At 200 kB/s that is 56 to 98 Hz. **[calc]**
- **Fix:** native full-speed USB, roughly 1 MB/s in practice **[est]**. At 100 Hz the unpacked frame needs about 360 kB/s, so it fits with margin. **[calc]**
- **Board detail, checked:** the ordered WeAct board's USB-C is wired to the MCU's own USB pins **[src: `hardware/rev1-reader/README.md`, which records the check against WeAct's schematic]**. The board has no debugger on it. Still to confirm on the real board when it arrives. **The reader board has no USB connector of its own**: the host cable plugs into the WeAct board.
- **Evaluate:** sustained bytes/s on the host, zero gaps in the frame counter over 10 minutes.

### 4.9 Firmware and scan engine

- **Previous:** `analogRead` loop, bytes sent mid-scan, `AA 55` header that can also occur in data, no counter, timestamp or checksum. **[src]**
- **Gap:** 6.5 µs of CPU overhead per taxel, no way to detect a dropped frame or align frames to video.
- **Fix:** timer-triggered scan with DMA. Each frame carries a counter, a µs timestamp and a CRC, with framing that cannot be faked by data. Masked cells skipped. Double buffer into USB.
- **Evaluate:** frame rate and jitter from timestamps. CRC failure count. Row-to-row skew is fixed and known.

### 4.10 Calibration and normalisation

- **Previous:** baseline is the median of the first 30 frames. Each frame is divided by its own max. **[src]**
- **Gap:** dividing by the frame max destroys absolute force. Baseline is never updated.
- **Fix:** ADC self-calibration at boot. Rolling baseline that only updates with no contact. Per-taxel gain from a force calibration. One fixed normalisation shared with sim. Raw values always logged.
- **Evaluate:** known weights give repeatable readings per taxel over time and agree across taxels. Baseline drift over a session.

### 4.11 Cost and scale

- **Previous:** ~512 taxels per ~$30 unit, $25 of it the Nano. **[src]**
- **Fix:** readout cost scales with drive lines + sense lines (32 + 56 = 88 for the hand; the generated board carries 32 + 64 = 96), not with taxels (1,360). One MCU.
- **Evaluate:** the real assembly quote. Watch setup fees and the count of unique parts.

---

## 5. Known regression: drive-line droop

Rev 1 makes one kind of crosstalk worse, and it is worth being upfront about.

- **Unchanged:** crosstalk along a sense line. Each line's divider is wired as before.
- **Worse:** droop along a drive line. The live drive line is one 595 output with some output resistance. Every pressed taxel on it draws current through that resistance, so the "high" level sags and every taxel on that column reads low together.
- Rev 1 raises that current twice over: all sense lines are now terminated (4.3), and one drive line now feeds up to 56 sense lines across six pads (4.5), not 16 on one pad.
- **Size [est]:** ~25 pressed taxels at ~0.2 mA through ~70 Ω is ~0.35 V, about 10% low on that column.
- **Why it matters:** it is load-dependent, so per-taxel calibration cannot remove it. Pressing the palm makes fingertips on the same column read lighter, during exactly the grasps the demo is about.

The pulldown value ties three things together, which is the main tradeoff in this design:

| Lower R_pd | Higher R_pd |
|---|---|
| Faster settling, easier ADC drive | Slower settling |
| More current, **more droop** | Less droop |
| Sensitive at high force | Sensitive at light touch |

Options:

| Option | Cost | Notes |
|---|---|---|
| A. Software correction | Free | Estimate droop per step as R_out x sum of sense currents (each is V_i / R_pd) and scale the column back up. Needs R_out measured once. |
| B. One 595 set per pad, wired in parallel | ~20 more 595s, board area | Same firmware. Each output only loads one pad. |
| C. Buffer each drive line | 32 buffer channels | Low output resistance at the source of the problem. |

**Recommendation:** build rev 1 with A, and put test points on a drive line so the droop can be measured directly under a full grasp. Choose B or C for rev 2 only if the measured error after correction is too large. Reason: A costs nothing and the 10% figure is an estimate from an assumed output resistance.

---

## 6. Corrections to the design chats

Checking the chats against the schematic and firmware changed these points:

| Chat said | Source says | Effect |
|---|---|---|
| Pulldown after the mux is "inferred from the BOM" | Confirmed on both schematics | Now a fact |
| Pulldown is 10k | Schematics draw 20k, BOMs and paper say 10k | Use 10k as baseline, but measure a real board |
| RCLK tied to SRCLK is "inferred" | Confirmed on the schematic and by the firmware's double clock | Now a fact |
| Mux common "has to recharge on every switch" in the original | Original switches the mux only 16 times per frame. It is the drive line that changes 512 times | Rev 1's gain is the flipped loop plus parallel settling, not fewer mux switches |
| Shared selects and interleaved mux settling | Mutually exclusive | See 4.4 |
| No decoupling caps (inferred) | Confirmed, the BOM has five lines | Now a fact |
| ~800 Hz scan | Depends on an unchecked 1 µs conversion and on hidden mux settling | 100 Hz needs only 7.6 µs per conversion, see section 3 |

---

## 7. Open decisions

| # | Decision | Options | My recommendation | Blocks |
|---|---|---|---|---|
| 1 | ~~Frame-rate target~~ | | **Agreed: 100 Hz** (2026-11-19) | closed |
| 2 | Pulldown value | 10k / other | Measure a Velostat sample with copper tape and a multimeter before the board order. If that does not happen in time, fit 10k. The board is hand-assembled, so R1 to R64 can also be left off and fitted after the measurement | 64 resistors on the generated board, droop size |
| 3 | Droop fix | A software / B parallel 595s / C buffers | A for rev 1 | 595 count (4 vs ~24) |
| 4 | Mux select wiring | shared / two groups | **Proposed: shared**, as drawn on the generated board (PA0, PA1, PA4, PA5) | Pin budget |
| 5 | ~~Dev board~~ | | **Closed 2026-11-23: WeAct STM32G431CBU6 core board**, two ordered 2026-11-20 ([orders.md](orders.md)). The Nucleo-G431KB is dropped | closed |
| 6 | Pad-to-board connection | (a) six ports, 2 tails per pad, 12 connectors on the board / (b) one shared drive FPC for the whole hand with a single 32 pin tail, plus a sense tail per pad / (c) the generated board as it is (2 drive + 4 sense connectors) plus adapters / (d) something else | **Open, and the two halves disagree.** The pads (4.6) were drawn for (a). The generated board has only J1 and J6 for drive and J2 to J5 for sense, so it takes **two pads at once with no adapter [calc: two drive connectors]**. A whole hand on it needs a drive fan-out (six 32 pin tails into two connectors) and a way to put two finger sense tails, 8 lines each, into one 16 pin connector. Routes: respin the board with twelve connectors (a), build the two adapters (c), or redraw the pads (b). **Proposed:** order nothing for the hand until this is picked. The stock-pad bench test does not depend on it | Whole-hand wiring, hand FPC order, any board respin |
| 7 | Thumb pad | reuse finger design / own design | **Proposed: own design, an 18-line pad.** Reuse fails: the shared short pad's tail lands on the thumb's joint (4.6) | FPC design count (4 designs) |
| 8 | How pads mount on a human hand | glove / adhesive / straps | **Glove: user's choice 2026-11-22** (one-size cotton, amazon.ca B07ZMXNCQ5). **Proposed** attachment: pad fixed at the fingertip only, held by loose fabric loops further down, so it can slide when the finger bends (4.6). Not tested | Tail routing, step A5 |
| 9 | Pin map | which MCU pins reach ADC1 and ADC2 | **Proposed:** the map in `hardware/rev1-reader/pinmap.json`, drawn for the ordered WeAct board (mux commons on PA2, PA3, PA6, PA7; selects on PA0, PA1, PA4, PA5; 595 on PB3, PB5, PB7, PB9). 12 I/O. Its README records a check against ST datasheet DS12589 and WeAct's schematic. Not checked on a real board | Firmware, rev 1 board |

---

## 8. Plan

### 8.1 Revisions

- **No stock board build.** Agreed 2026-11-19: the rev 1 board is small enough to design straight away, so building the original board and Nano first would only add two weeks.
- **Stock pads as the test article.** Order the original 12 x 32 FPC pads now (Gerbers exist). They are the first thing rev 1 reads, while the hand FPCs are still being drawn.
- **Rev 1:** new reading board with a socket for the WeAct STM32G431CBU6 core board (ordered, decision 5). **Generated 2026-11-22** in `hardware/rev1-reader/`: 99 x 69 mm, 4 layers, a bare board from PCBWay with every part soldered by hand. Not ordered. As generated it reads a stock pad, or any two pads at once. It does not take the whole hand without adapters or a respin (decision 6). It must read **both** a stock pad and the hand pads. Validates the risky parts: shared drive bus, per-line termination, flipped scan, dual ADC firmware.
- **Rev 2:** bare G431 on the board, same pins and firmware, plus whatever droop fix and pulldown value rev 1's measurements call for.

**Not fixed in rev 1 on purpose:** crosstalk within one sense line. The real fix is a transimpedance stage holding every sense line at a fixed voltage, which is 56 op-amp channels. Rev 1 measures how bad it is, and that decides whether rev 2 pays for it.

### 8.2 Design steps

The pads and the board only meet at the connectors. Fix that interface first and the two can then be designed in parallel.

| Step | What | Output | Depends on |
|---|---|---|---|
| **0** | **Interface contract.** Number of drive lines, sense lines per pad, connector count, pin counts, pinout, which pad plugs in where | One table (section 8.3) | nothing |
| **A1** | Hand measurements. **Done from published tables for a standard hand (4.6).** Still to do: print the 1:1 sheets, cut them out and lay them on the glove while it is worn. Choose where the board sits | Table in 4.6, paper mock-up | nothing |
| **A2** | Taxel grid per pad. **Done (proposed):** `hardware/fpc/designs/*.json` | Grid spec per pad, fits step 0 | 0, A1 |
| **A3** | FPC electrodes. **Done:** `python3 hardware/fpc/generate.py` builds both FPCs of each pad, all DRC checks pass | Gerber ZIPs in `hardware/fpc/build/` | A2 |
| **A4** | FPC outline and tails. Shape each pad to the finger or palm, route traces to gold fingers, add stiffeners | Final Gerbers, DRC clean | A3, A5 |
| **A5** | Wiring. How each tail gets from the palm side of the hand to the board, cable or extender per tail, strain relief over joints | Tail lengths and exit directions | A1 |
| **B1** | MCU pin map. **Done (proposed):** `hardware/rev1-reader/pinmap.json`. USB needs no pins on the reader board | Pin table. Its README records a check against ST datasheet DS12589 and WeAct's schematic | 0 |
| **B2** | Netlist. **Done, with no KiCad schematic:** the netlist lives in `gen_board.py`, and `verify.py` reads every connection back from the saved board | `netlist.json`, `pinmap.json` | 0, B1 |
| **B3** | PCB layout. **Generated:** DRC clean, no footprint checked against a real part. **Connectors were placed for routing, all six on the bottom edge, not from A5** | `fab/`: Gerber zip, drill files, BOM, 1:1 prints. No pick-and-place file, assembly is by hand | B2, A5 |
| **C1** | Firmware scan engine and frame format | Runs on the bare dev board | B1 |
| **C2** | Host reader, logging, calibration | Reads frames, checks counter and CRC | C1 |
| **D** | Order, assemble, bring-up. Run each layer's "evaluate" test from section 4 | Bench numbers replace the [est] tags | all |

Order of work: **0 first.** Then track A (pads) and track B (board) in parallel. Track C can start as soon as the dev board arrives (due 2026-12-05), before any custom hardware exists.

What takes a day and what does not:

- B2 is about a day. The circuit is 8 logic chips, 64 pulldowns and connectors.
- A1, A4 and A5 are the slow part. They are mechanical problems (fit, bending, cable routing on a moving hand), and they decide where the board's connectors go.
- So the board can be drawn in a day but should not be ordered until A5 has fixed the connector positions. The generated board skipped that: its connector positions are a pre-order check (item 4 in its README), next to the paper-print and part-fit checks.

### 8.3 Interface contract (Proposed)

| Item | Value | Status |
|---|---|---|
| Drive lines on the bus | 32. Long finger pads use 28, short 24, palm 22, thumb 18 | proposed |
| Sense inputs on the board | 64 (4x 4067), all 64 wired, each with its own pulldown. The hand uses 56 | generated board |
| Pad connectors on the board | **Generated board:** 2 drive connectors (J1 front, J6 back and mirrored, both carry all 32 lines) and 4 sense connectors (J2 to J5, 16 pins each). **The pads were drawn for 6 ports of one 32 pin + one 16 pin connector each.** These do not match | **open, decision 6** |
| Pads at once, no adapter | 2 **[calc: two drive connectors, each pad needs one]**. Two sense connectors stay free | generated board |
| Stock pad | Drive tail into J1 (pin n = `SCn`), sense tail into J2 (pin n = `SRn` = mux A channel n-1). Original FlexiTac pinout | generated board **[src: `pinmap.json`]** |
| Sense inputs per connector | The board wires all 16 pins of every sense connector. A finger sense tail uses pins 1 to 8, so it leaves 8 inputs of its connector unused. The hand needs 5 x 8 + 16 = 56 inputs but six sense connectors if every tail plugs in directly, and the board has four | open, decision 6 |
| Sense mapping | **Generated board:** J2 = `SNS0` to `SNS15` on mux A, J3 = `SNS16` to `SNS31` on mux B, J4 = `SNS32` to `SNS47` on mux C, J5 = `SNS48` to `SNS63` on mux D. The earlier plan (thumb, index, middle, ring, little packed 8 each into `SNS16` to `SNS55`) cannot be plugged into this board without an adapter | generated board **[src: `pinmap.json`]**; hand mapping open |
| MCU pins | Mux commons PA2, PA3 (ADC1), PA6, PA7 (ADC2). Selects PA0, PA1, PA4, PA5. 595 clock PB3, data PB5, latch PB7, output enable PB9 | proposed, decision 9 |
| Finger pads, drive tail (32 pin) | Pin k carries across-finger line k, counted from one end of the pad. Pins above the line count (29 to 32, 25 to 32, 19 to 32) are isolated | **[src: `pinout.csv` in each review bundle]** |
| Finger pads, sense tail (16 pin) | Pins 1 to 8 carry lengthwise lines 8 down to 1 (line 1 is the one farthest from the tail). Pins 9 to 16 isolated | **[src: `pinout.csv`]** |
| Palm, drive tail (32 pin) | **Not in line order.** Pins 1 to 11 carry lines 1, 3, 5 … 21 and pins 12 to 22 carry lines 22, 20 … 2 (line 1 is at the finger end). Pins 23 to 32 isolated. Firmware needs a lookup table | **[src: `pinout.csv`]** |
| Palm, sense tail (16 pin) | Pin k carries line k | **[src: `pinout.csv`]** |
| Which end is pin 1 once the pad is turned over and cabled | Not traced | open, step A5 |
| Same pinout as the stock pad? | Not checked. The generator is built for the FlexiTac reader connectors, but compare its `pinout.csv` with the stock Gerbers before sharing a port | open |
| Cables on order | 32 pin: B type (contacts on opposite faces), 250 mm, 10 pcs. 16 pin: A type (same face), 150 mm, 10 pcs. Both 0.5 mm, the guide's spec for the stock pad | **ordered [src: [orders.md](orders.md)]** |
| Extenders on order | 2x 32 pin and 2x 16 pin, 0.5 mm. Top- or bottom-contact not known until they arrive | **ordered [src: [orders.md](orders.md)]** |
| Do those cable types suit each hand-pad tail and board connector? | Not checked. The cable types are now fixed by the order, so the tails and connector sides have to be made to match them, or different cables bought | open, step A5 |
| Gold finger pitch | 0.5 mm, as the original | carried over |

---

## 9. Decision log

Newest first. Each entry: what was decided, what it was traded against, what would change my mind. Rows marked **Proposed** are Claude's recommendations waiting on your yes or no. The rest came out of the design chats. **Nothing here is locked: any row can be reopened.**

| Date | Decision | Chosen over | Reason | Revisit if |
|---|---|---|---|---|
| 2026-11-23 | Dev board is the WeAct STM32G431CBU6 core board (decision 5 closed, user: bring the design into line with what was ordered) | ST Nucleo-G431KB | Two are already bought at C$8.89 each and due 2026-12-05. Its USB-C goes to the MCU's own USB pins, so the reading board needs no USB circuit [src: `hardware/rev1-reader/README.md`]. No debugger on board | The board that arrives is not a G431CBU6, or firmware debugging needs a probe (then add an ST-LINK, not a different board) |
| 2026-11-22 | **Proposed (as generated):** rev 1 board has 64 wired sense inputs on four generic 16 pin connectors and the drive bus on two 32 pin connectors, J1 and a mirrored J6 on the back | Six ports of 32 + 16 pins (the row below) | Reason not recorded with the board files. It reads a stock pad as the original board does, and every mux input is usable | It has to carry the whole hand: then pick a route in decision 6 |
| 2026-11-22 | **As generated, supersedes the fab-placed sockets row below:** bare board from PCBWay, every part soldered by hand, sockets included. No assembly service, no stencil | Fab assembly from LCSC stock (JLCPCB-style), as the parts list assumed until v2.2 | Reason not recorded with the board files. Consequences: every part in `fab/bom.csv` has to be bought separately, 0603 pulldowns at 1.27 mm row pitch and 0.5 mm FFC connectors are soldered by hand, and the pulldowns can wait for the Velostat measurement | Hand-soldering the 0.5 mm connectors goes badly, or an assembly quote turns out cheap |
| 2026-11-22 | **As generated:** no USB-C on the reader board, USB goes through the WeAct board's own connector | A USB-C receptacle on the reader board wired to the MCU's USB pins (old recommendation under decision 5) | The WeAct board's USB-C already goes to the MCU's USB pins [src: `hardware/rev1-reader/README.md`], so a second connector adds parts and a back-feed risk for nothing | Rev 2 with the bare chip, which needs its own connector |
| 2026-11-22 | **As generated:** the board is written by a script (`gen_board.py`: netlist, placement, routing), with no KiCad schematic | Drawing schematic and layout by hand as in kicad-pcb-guide | Reason not recorded with the board files. One file is the source of truth and `verify.py` reads every connection back from the saved board. Cost: no ERC, and hand edits in the PCB editor are overwritten by the next build | The board needs edits that are easier by hand than in code |
| 2026-11-22 | **Proposed, not met by the generated board (decision 6):** every hand pad uses the stock 32 pin + 16 pin tail pair, twelve connectors on the board | Native pin counts per pad (8, 16, 18, 22, 24, 28), or one shared drive FPC | One connector type and one cable type, the cables already ordered fit, any pad tests alone on any port. Costs 8 dead contacts per finger sense tail and board edge | The board will not fit on the back of the hand |
| 2026-11-22 | **Proposed:** palm pad 22 x 16 at 4 x 4.5 mm, sense lines 62 → 56 | 20 x 22 at 4 to 5 mm | 16 sense lines fit a 16 pin tail, and the 76.6 mm body fits the 85 mm standard hand with the side traces included. The draft 80 mm field came out 85 mm wide with its traces [src: generator] | Palm resolution is too coarse, or the mock-up shows the rectangle does not sit on the palm |
| 2026-11-22 | **Proposed:** two finger pad lengths (28 and 24 lines at 2.5 mm) plus an 18-line thumb pad | One shared design, one per digit, or the thumb on the short pad | Covers 85 to 95% of each finger of the standard hand. The thumb cannot share: the tail of the short pad lands on its joint. Its own pad covers 65% | A per-digit design is cheap at the fab, or the tails can be redrawn off-centre by hand |
| 2026-11-22 | **Proposed:** finger pad tails exit the long side, not the base | Tail at the base as in the stock pad | Base exit puts ten tails on the palm pad, where they would press on its taxels. Side exit sends them to the back of the hand. Board width is about the same either way, 21.9 against 22.7 to 24.3 mm [src: generator] | The side fan-in strip wrinkles when the finger bends |
| 2026-11-22 | Pads mount on a one-size cotton glove, amazon.ca B07ZMXNCQ5 (user's choice) | Adhesive or straps | User already owns them. No size chart, so pads are sized to published hand data, midpoint of male and female means | The glove is too loose to hold the pads in place |
| 2026-11-22 | **Superseded the same day by the generated board (hand assembly, row above), cost figures no longer apply.** Fab places the dev-board pin sockets (through-hole) in the rev 1 assembly order (agreed) | Hand-soldering them | Every board arrives ready to plug in, and the cost is small: at JLCPCB's listed manual-assembly rate of about US$0.0164 per joint plus a US$3.50 hand-soldering fee per order [src: JLCPCB price page, not quoted for this board], 5 boards with 48 socket pins each come to about US$7.44 plus the sockets [calc: 5 x 48 x 0.0164 + 3.50; 48 pins is two 2x12 headers on the ordered WeAct board, src: `hardware/rev1-reader/README.md`] | The quote comes out much higher, or the socket part is not stocked at LCSC |
| 2026-11-19 | **Proposed:** 4-layer rev 1 board (signal / GND / 3.3 V / signal) | 2 layers | 88 sensor lines (94 when this was logged) between eight ICs would cut a 2-layer ground pour into strips under the sense traces. See kicad-pcb-guide 2 | The fab quote is much higher, or the board is sparse enough for 2 layers |
| 2026-11-19 | **Proposed:** pull-up on the 595 OE line | OE grounded as in the original | Keeps all 32 drive outputs off while the MCU boots | never, it is one resistor |
| 2026-11-19 | **Proposed:** unpopulated series R + shunt C footprints on each mux common | No filter footprints | Lets an ADC input filter be tried at the bench without a respin. 0 Ω link by default | Board area is too tight |
| 2026-11-19 | **Proposed (on the generated board: J2 on mux A, then J3 to J5 on B to D, 16 inputs each, see 8.3):** stock-pad sense port on mux A (`SNS0` to `SNS15`), hand sense lines fill A to D in order | Leaving the mapping to layout | The schematic needs some mapping to be drawn. Belongs in the interface contract (8.3), still open | The pad-to-board decision [6] changes connector count |
| 2026-11-19 | Skip the stock board build, go straight to rev 1 (agreed) | Building an original pad + board + Nano first | The rev 1 circuit is about a day of design, and stock pads on a backward-compatible rev 1 give the same test article | Rev 1 fails in a way that needs a known-good reference |
| 2026-11-19 | **Proposed (on the generated board the stock-pad port is J1 + J2, see 8.3):** rev 1 carries a stock-pad port | Hand-only connectors | Lets the board be tested before the hand FPCs exist | Board area is too tight |
| 2026-11-19 | Design to 100 Hz, not to max speed (agreed) | Chasing ~800 Hz | 100 Hz leaves 7.6 µs per conversion, which removes the riskiest estimate from the critical path | Pipeline needs faster touch than video |
| 2026-11-19 | Dev board socket in rev 1, bare chip in rev 2 | Bare chip straight away | If rev 1 fails, the fault is in the new analog design, not in USB or clocks | Confident in MCU bring-up and want to save a spin |
| 2026-11-19 | One MCU for the whole hand | One board per pad | MCU is ~80% of unit cost, and six boards means six clocks to sync | Droop or wiring turns out unmanageable |
| 2026-11-19 | **Proposed:** software droop correction first | Parallel 595s | Free, and the droop size is still an estimate | Measured residual error is too high |
| 2026-11-19 | Drop the ATmega328P | Keeping the Nano | PCB and firmware are being redone anyway, so its ecosystem advantage is gone | never |

---

## 10. Engineering principles (running list for the writeup)

Each one points at where it showed up in this design.

1. **Find the bottleneck before optimising.** 19.5 µs per taxel is 13 µs of ADC and 6.5 µs of overhead. A faster link would have fixed nothing. (2)
2. **Derive the requirement, then spend the margin.** Working backwards from 100 Hz shows 7.6 µs per conversion is enough, so the design does not depend on a 1 µs claim. (3)
3. **Check the primary source.** The schematic contradicted the chat on scan order and disagreed with its own BOM on the resistor. (6)
4. **Every fix has a cost. Name it.** Per-line termination buys parallel settling and pays in drive-line droop. (5)
5. **Know what cost scales with.** Readout cost follows lines (88), not taxels (1,360), and unit cost follows MCU count. (4.11)
6. **Stage the risk, but only where it buys something.** Rev 1 keeps a known-good MCU and a known-good pad. The stock board build was dropped because it tested nothing the new board would not. (8)
11. **Fix the interface first.** Pads and board only meet at the connectors, so agreeing that table lets them be designed in parallel. (8.2)
7. **Pair every fix with a test that could fail.** Each layer has an "evaluate" line. (4)
8. **Measure before choosing.** The pulldown value and the droop fix both wait on bench numbers. (7)
9. **Make errors cancel by construction.** Dividers and ADC reference on one rail, so supply drift drops out. (4.7)
10. **Defer the expensive fix until data asks for it.** 56 op-amp channels wait on a crosstalk measurement. (8)
12. **Run the tool before trusting the sketch.** The draft finger pad (8 x 30, tail at the base) looked fine as a grid. The generator showed 7 mm of traces beside a 16 mm field and ten tails landing on the palm pad. Routing, not taxel count, set the layout. (4.6)
15. **Check the fit in every dimension the part has.** Length and width said the thumb could share the little finger's pad. The tail position said no: it landed on the joint. (4.6)
13. **Standardise the interface, then spend the waste on purpose.** Every pad uses the stock 32 + 16 pin pair. That leaves 8 dead contacts on each finger sense tail, and buys one connector type, one cable type, and a board that tests any pad on any port. (4.6, 8.3)
14. **Design to a population, then say who it does not fit.** The pads are sized to the midpoint of the male and female means, and 4.6 lists which hands overhang. (4.6)
16. **Once a part is bought, write it back into the design.** The dev board was ordered while its decision was still open, because it was cheap and two weeks away. The doc kept saying "either board" until the order was read back in and the decision closed. (7, decision 5)
17. **When two halves are designed in parallel, compare them at the interface before ordering either.** The pads were drawn for six ports. The board was generated with two drive connectors and four sense connectors. Each passed its own checks, and only laying the two side by side showed that a whole hand does not plug in. (7 decision 6, 8.3)

---

## 11. Changelog

- **v0.8, 2026-11-23:** the generated rev 1 board (`hardware/rev1-reader/`) written in. 64 wired sense inputs and 64 pulldowns on the board (the hand still uses 56). Pin assignments, drive-line names and bit order added to 4.4 and 4.5. No USB-C on the reader board. Bare board from PCBWay, hand assembly, which supersedes the fab-placed sockets. No KiCad schematic, the board is script-generated. **Decision 6 reopened:** the board's 2 drive + 4 sense connectors do not match the six ports the pads were drawn for. VDDA filtering marked open. Steps B1 to B3 marked done or generated. Principle 17 added.
- **v0.7, 2026-11-23:** brought into line with what has been ordered ([orders.md](orders.md)). Decision 5 closed: WeAct STM32G431CBU6 core board. Decision 9 now points at the pin map drawn for that board (proposed). USB wiring of the dev board recorded as checked on paper (4.8). Interface contract lists the cables and extenders on order. Socket pin count 40 → 48 in the assembly-cost row. Principle 16 added.
- **v0.6, 2026-11-22:** hand FPCs designed for a standard hand on the user's glove: four pad designs (long finger, short finger, thumb, palm), 1,360 taxels, 32 drive x 56 sense. Section 4.6 rewritten, sense-line count 62 → 56 throughout, decisions 6 to 8 and the interface contract filled in as proposals, steps A1 to A3 done. Design files and build script in `hardware/fpc/`.
- **v0.5, 2026-11-22:** the fab places the dev-board pin sockets (decision log).
- **v0.4, 2026-11-19:** added [kicad-pcb-guide.md](kicad-pcb-guide.md). Four proposals from it logged in section 9: 4-layer board, OE pull-up, DNP filter footprints, draft sense-line mapping. No agreed decision changed.
- **v0.3, 2026-11-19:** stock board build dropped. Rev 1 reads stock pads as its first test article. Added design steps and an interface contract (section 8).
- **v0.2, 2026-11-19:** frame-rate target agreed at 100 Hz. Open decision 1 closed.
- **v0.1, 2026-11-19:** first draft from the design chats, checked against the paper, both reading-board schematics, BOMs and firmware.
