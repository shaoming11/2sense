# Hardware design: whole-hand FlexiTac readout

**Status:** draft v0.26, 2026-11-25. Nothing built or measured yet. **The pads are to be hand-made, not flex circuits (user's decision, 2026-11-25), and the forearm board is redrawn for hand-wired pads: `hardware/forearm-board-wired/`, section 4.17** (Proposed, rule check clean, not ready to order; hand-made pads are untested, `hardware/diy-pad/`). Section 4.6 still describes the flex pad designs, which remain the reference for where the sensing points are; 4.12 and 4.16 describe flat tails and the flat-cable board and are history. **Before that: the board moved to the forearm (user's decision, 2026-11-24): `hardware/forearm-board/`, section 4.16**, worn on either forearm just below the wrist in a printed bracelet (`hardware/bracelet/`). Rule check clean and audits pass on the files; the fit is a simulation from one photo of a right hand; it is not ready to order. **The two-handed hand board of section 4.15 (`hardware/glove-board/`) is superseded and kept**; so are the right-hand board of 4.14 and the bench board of 4.13 (dropped 2026-11-24). Where a section still describes a board on the back of the hand, it is history. A plain-language walk through the board: [pcb-explained.md](pcb-explained.md). **New chat? Read [HANDOFF.md](HANDOFF.md) first.** Parts bought so far are in [orders.md](orders.md). **Everything in here is a working draft and open to redesign**, including the MCU, the topology and the pad layout.
**Companion docs:** [reference-notes.md](reference-notes.md) (what the original does, with sources), [parts-list.md](parts-list.md) (what to buy), [kicad-pcb-guide.md](kicad-pcb-guide.md) (notes on drawing the board by hand, now superseded by the generated board) and [`hardware/rev1-reader/README.md`](../hardware/rev1-reader/README.md) (the generated reader board and how to order it).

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
| Taxel count | 1,648 as drawn (target was ~1,500) | 2 x 2.5 mm on all five digits, 4.5 x 4 mm on the palm. The generator takes one pitch per pad, so the finer-at-the-tip idea is dropped for rev 1 (4.6) | proposed |
| Frame rate | >= 100 Hz whole hand | Matches the original, so sim calibration and policies see the same rate | **agreed 2026-11-19** |
| Resolution | Raw 12-bit logged | Original throws away 2 of its 10 bits | proposed |
| Frame integrity | Detect every dropped or corrupt frame | Needed to time-align with video | proposed |
| MCU count | 1 | MCU is ~80% of the original unit cost, and N boards means N clocks to sync | proposed |
| Wearable | Pads on the palm side of a one-size cotton glove (amazon.ca B07ZMXNCQ5), board on the forearm just below the wrist, in a printed bracelet (4.16) | Human hand demo. Glove chosen by the user 2026-11-22 | **glove fixed, attachment and cable routing proposed (4.6)** |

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
- S / K = 64 mux inputs / 2 ADCs = 32 conversions per drive step (the generated board wires all 64 inputs, the hand pads use 56 of them, so the table below is the worst case: skipping the 8 unused inputs only makes it faster)
- **Forearm board (4.16):** four muxes, all 64 inputs wired, two on each ADC (a hand uses 56 of them). So S / K is still 4 x 16 / 2 = 32 conversions per drive step and the table below stands **[calc]**. (The superseded hand board of 4.15 had five muxes and read a hand through four.)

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
- **Value is open.** 10k is carried over from the original BOM, but the right value depends on the Velostat taxel resistance range, which nobody has published. `V = Vdd x R_pd / (R_pd + R_taxel)`, so R_pd should sit near the middle of the taxel's working resistance range. **Measure a Velostat sample when it arrives** (copper tape and a multimeter is enough for a first number). The step-by-step procedure is [velostat-test.md](velostat-test.md). The measurement does not hold up the board order, because the resistors are fitted by hand afterwards, with two exceptions that would change the board itself:
  - **A high value may not settle in time.** After each mux switch the common node recharges through the pulldown, with time constant about `R_pd x C` where C is the mux common-node capacitance plus the ADC pin. With C assumed at 100 pF **[est: read the real figure from the CD74HC4067 datasheet, not done]**, 10k gives 1 µs and 47k gives 4.7 µs, against the 3 µs `t_mux` in section 3 and roughly 9 time constants for 12 bits. Section 3 has slack to move (conversions can be much shorter than 7.6 µs), but if a large pulldown is needed the fix is a buffer on each mux common, and **the generated board has no footprint for one**.
  - **A low value raises droop** (section 5). If that pushes the droop fix to option B or C, the board changes.
  - A third thing to know before the test: the copper-tape electrodes are far larger than a taxel (1 x 1 mm on the digits, 2 x 2 mm on the palm), so the tape number is a starting point, and the palm and digits may want different values. Mux A (palm) has its own 16 resistors, so that is possible on this board.
- **On the generated board:** R1 to R64, one on each of the 64 mux inputs, 10k as a placeholder, 0603 pads at 1.27 mm row pitch beside each mux **[src: `hardware/rev1-reader/fab/bom.csv`, README]**. Assembly is by hand, so they can be left off and fitted after the Velostat measurement.
- **On the hand-wired forearm board (4.17, current):** R1 to R56, one on each of the 56 wired sense lines, standing next to its header pin, 0402, 10k placeholder, plus R57, the pull-up on the driver output enable **[src: `hardware/forearm-board-wired/fab/bom.csv`]**. The measurement that sets the value should be made on a hand-made patch, not only on copper tape: a round wire on Velostat may read differently from a flat stripe **[est]**.
- **On the flat-cable forearm board (4.16, superseded):** R1 to R64, one on each of the 64 mux inputs, 0402, 10k placeholder ("value open"), plus R65, a 10k pull-up on the driver output enable **[src: `hardware/forearm-board/fab/bom.csv`]**. The board is meant for two-sided assembly (not quoted), so the value, or leaving them unfitted, has to be decided before an assembled order. The test that sets it: [velostat-test.md](velostat-test.md).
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
- **On the generated board [src: `pinmap.json`, README]:** shift clock on PB3 (SPI1_SCK), data on PB5 (SPI1_MOSI), latch on PB7, output enable on PB9 with a 10k pull-up (R69) so every drive line is off until firmware enables it. The board names the drive lines `SC1` to `SC32`, as the original does. Where these docs say `DRV0` to `DRV31`, `DRVn` is `SC(n+1)` **(proposed naming)**. **Off-by-one trap:** the board's own net names are 1-based, `DRV1` to `DRV32`, with board net `DRVk` = `SCk` **[src: `hardware/rev1-reader/netlist.json`]**. So this doc's `DRVn` is the board's net `DRV(n+1)`. Firmware should index by `shift_bit` in `pinmap.json`, not by either name. Bit order is the original's: shift 32 bits MSB first, and the last bit clocked lands on QA of U1, which is `SC1`. The bus leaves on two connectors: J1 on the front (pin n = SCn) and J6 on the back, which is mirrored (pin n = SC(33-n)).
- **Evaluate:** scope the drive edge against the ADC trigger. A pad with fewer than 32 drive lines should just show masked steps.

### 4.6 Sensor topology: the hand FPCs

- **Previous:** one 12 x 32 pad at 2 mm, 24 x 64 mm, about 15 cm². **[src]**
- **Gap:** a hand needs full finger length on five digits plus the palm, on a glove, with tails that do not lie on another pad.
- **Fix (generated, not ordered; sizes still Proposed):** four FPC designs, six pads, **1,648 taxels on 32 drive x 56 sense lines**. Files in `hardware/fpc/`. Rebuild with `python3 hardware/fpc/generate.py`.
- **This is the second sizing.** The first (v0.6) was sized to the midpoint of the male and female means and printed on paper. The user tried it on 2026-11-23: palm pad too small to reach the knuckles, thumb pad too short, finger pads about right but not covering the fingertip ends.

#### The hand it is sized for

The user's hand, estimated from four phone photos of it lying next to the printed 1:1 pads, comes out close to the male means in Greiner 1991, *Hand Anthropometry of U.S. Army Personnel* (NATICK/TR-92/011, 1,003 men, hand flat). So the pads are now sized to those means. **[src]** for the table, read off scanned pages and good to about 1 mm.

| Measurement (mm) | Male mean, used | From the photos **[est]** |
|---|---|---|
| Hand length | 194.1 | about 190 |
| Hand breadth at the knuckles | 90.4 | about 92 |
| Palm length (base of middle finger to wrist crease) | 110.5 | not visible |
| Thumb / index / middle / ring / little length | 69.7 / 75.3 / 83.8 / 79.2 / 64.7 | thumb 63 to 71, middle 81 to 88, little about 66 |
| Breadth at the last joint: index / middle / ring / little | 20.1 / 19.8 / 18.5 / 17.4 | about 18 on one finger |
| Thumb breadth at its joint | 24.0 | about 21 |
| Thumb joint, distance from the tip | 34.5 | about 33 |

How good the photo numbers are: the photos were taken close up with the hand palm down, so the hand sits nearer the lens than the paper and the palm-side creases are hidden. Each estimate is good to about 5 mm. They are enough to pick "male mean" over "midpoint" and not enough to tune a pad by 2 mm. **A ruler on three things would replace them:** index width at the last joint, thumb length from web to tip, palm width across the knuckles.

The glove gives no dimensions to design to. The listing says one size, 21.8 cm long, cotton and polyester, "slightly stretchable", with no size chart. Reviews call it loose and mention thick seams along the fingers. **[src: amazon.ca listing B07ZMXNCQ5, read 2026-11-22]**

#### What the generator forced

`flexitac-gen` takes one pitch per pad, makes rectangles, makes only straight tails (up to 200 mm on its surface template, 80 mm on the generic one), and always puts the tail in the middle of the edge it leaves from. Running it on the draft 8 x 30 finger pad changed the layout **[src: generator output]**:

| Finger pad layout | Board width across the finger | Where the extra width sits | Where the tails go |
|---|---|---|---|
| Tail at the finger base | 22.7 to 24.3 mm at the base, 16.4 mm at the tip | Trace lanes down both sides, growing toward the base | Toward the palm |
| Tail off one long side | 21.9 to 22.7 mm | 6.4 to 7.2 mm of trace fan-in on one side only | Round the side of the finger to the back of the hand |

Width does not separate the two. The tails do:

- **Four fingers: side tail.** Base tails from four fingers would lie on the palm pad and press on its taxels.
- **Thumb: it wears a long finger pad (user's decision, 2026-11-23).** The user wants the thumb's tail to wrap round the thumb between its two joints, the way a finger's tail sits on the finger's middle segment. The long finger pad does that: its tail lies 26 to 42.5 mm from the tip, and the thumb's joints are at about 26 and 57 mm **[calc from est: `hardware/glove-model/`]**. So the separate thumb design is dropped. History: a base tail (v0.8 to v0.15), then for an hour a 29-line pad with a side tail, whose tail (22 to 39 mm) lay across the nearer joint. **Changed 2026-11-24:** the thumb has its own design file again, `thumb.json`, with the same 8 x 32 matrix as the long finger pad and only its tails different (200 / 210 mm, because it crosses the wrist 42 degrees off the arm's axis and needs about 175 mm **[calc: `forearm_report.txt`]**). Where it sits on the thumb is unchanged.

#### The four designs

All numbers are generator output **[src: `hardware/fpc/build/summary.json`]** unless tagged. Tails were lengthened on 2026-11-24 for the forearm board (4.16).

|  | Long finger | Thumb | Short finger | Palm |
|---|---|---|---|---|
| Used on | index, middle, ring (3 pads) | thumb | little | palm |
| Grid | 32 across-finger lines x 8 lengthwise lines | same matrix | 28 x 8 | 25 lines x 16 lines. As taped by the user, the 25 run from wrist to fingers and the 16 across the palm |
| Pitch | 2.5 mm along the finger, 2 mm across | same | same | 4 mm along the hand, 4.5 mm across |
| Taxels | 256 | 256 | 224 | 400 |
| Taxel field | 78.5 x 15 mm | same | 68.5 x 15 mm | 69.5 x 98 mm |
| Board body without tail | 81.6 x 22.7 mm | same | 71.6 x 21.9 mm | 105.3 long, 71.0 mm wide at the far end and 77.4 mm at the tail end |
| Drive FPC | 32 lines, 32 pin tail, **290 mm** | 32 lines, 32 pin tail, **200 mm** | 28 lines, 32 pin tail, **290 mm** | 25 lines, 32 pin tail, **280 mm** |
| Sense FPC | 8 lines, **8 pin** tail (4.5 mm wide), **300 mm** | 8 pin, **210 mm** | 8 pin, **300 mm** | 16 lines, 16 pin tail (8.5 mm wide), **290 mm** |
| Tail exit | middle of one long side | same | same | one short end. **On the glove the pad is turned a quarter turn** (long side parallel to the knuckles) so this end faces the thumb |
| Design file | `designs/finger_long.json` | `designs/thumb.json` | `designs/finger_short.json` | `designs/palm.json` |

Totals **[calc]**: 3 x 256 + 256 + 224 + 400 = **1,648 taxels**. Sense lines 5 x 8 + 16 = **56**. Drive lines: all 32 used by the long finger pads and the thumb. Longest FPC outline 395.3 mm (the palm's sense sheet); the generator reports the fab's outline limit as 234 x 490 mm **[src: comment in `hardware/fpc/generate.py`, `summary.json`]**. No fab has been asked whether it will make tails this long.

Choices inside that table, each open to change:

- **Every finger pad is 5 mm longer than the finger part it covers, to curl over the fingertip.** Pinching loads the end of the finger, not only the flat. A flat sheet bends one way at a time, so it can curl over the end but cannot also wrap the sides of the tip.
- **The four finger pads grew by 10 mm, 5 at each end.** The user reported the tail position on the first print as about right. Adding the same length at both ends keeps the tail where it was on the finger and adds 5 mm of cover at the base.
- **Uniform 2.5 mm along the finger.** One pad cannot have two pitches in the generator. The long pad now uses all 32 drive lines, so it cannot get longer without a coarser pitch.
- **Two finger lengths, not one or four.** One shared length would have to fit the little finger and would leave the middle finger short. Four lengths means four designs to order.
- **Palm at 16 sense lines so it fills a 16 pin tail**, the stock reader's sense connector. The pitch across is 4.5 mm. A 5 mm version (84.9 mm wide) was printed on 2026-11-23 and curled over the edges of the user's palm: hand breadth is a caliper width that includes the rounded edges, and the flat of the palm is narrower.
- **Drive tails are 32 pin on every pad. Sense tails are 8 pin on the five digits and 16 pin on the palm (agreed 2026-11-23, decision 6).** Until then every sense tail was 16 pin, the stock reader's connector, with 8 dead contacts on each digit. Unused drive contacts are isolated. (The stock pad's own sense tail is 12 pin and 6.5 mm wide **[src: stock top-FPC Gerber outline, measured 2026-11-23; reference-notes]**, so it sits loose in a 16 pin, 8.5 mm slot. Only the palm's 16 pin tail fills that slot.) Under the 4.12 proposal the hand tails plug straight into the board, so the 32 pin and 16 pin cables already ordered are only needed for the stock pad; the 32 pin cable would also fit any hand pad's drive tail, and the 16 pin cable the palm's sense tail, on the bench. Nothing on order fits an 8 pin tail.
- **Fab review flags, not DRC failures.** The generator's `ORDER_NOTES.txt` for each pad lists coverlay openings far longer than JLCPCB's general 20 mm guidance: up to 79.1 mm on the long finger, 69.1 mm on the short finger, 71.6 mm on the thumb and 98.6 mm on the palm **[src: `ORDER_NOTES.txt` in each review bundle]**. The stock pad that JLCPCB accepted had openings up to 63.4 mm **[src: same file]**, so all four hand designs go past what is known to have been built. **These figures were read before the tails were lengthened (2026-11-24) and have not been re-read for the new lengths.** "Passes DRC" in this doc means the generator's own checks, not fab acceptance. Expect an engineering query from the fab, and ask before paying.
- **The two tails of a pad sit on top of each other and run all the way to the board** (4.12). They are 10 mm different in length so the two connectors do not stack.
- **No masked cells.** Taxels over the joint creases are kept and can be ignored in firmware.
- **Pads sit on the outside of the glove**, so objects press on the laminate and not through fabric, and the tails never pass through the cloth.

#### Fit on the hand it is sized for **[calc]**

Finger and thumb fields are 5 mm longer than the cover shown, for the fingertip curl.

| Pad on | Cover along the digit / digit length | Covered |
|---|---|---|
| Index | 73.5 / 75.3 | 98% |
| Middle | 73.5 / 83.8 | 88% (10 mm bare at the base) |
| Ring | 73.5 / 79.2 | 93% |
| Little | 63.5 / 64.7 | 98% |
| Thumb (long finger pad) | 73.5 mm from the tip. The user's thumb is about 57 mm from tip to its base joint and about 90 mm to the wrist end of its bone **[est: camera]** | Covers the thumb and runs about 17 mm past the base joint onto the ball of the thumb |
| Palm | Turned a quarter turn: 105.3 mm across the palm, 77.4 mm from wrist to fingers | **Worked on the user's hand when taped on (2026-11-23).** The camera estimate of the palm (about 82 mm wide, 104 mm long, **[est]**) says the pad should overhang the sides by about 10 mm each and leave about 25 mm of palm length bare; the try-on is the better evidence |

#### Where the joints and the tails land

Two sources place the joints differently, by two to three drive lines. Distances are from the fingertip, in mm **[calc]**. "X-ray" is joint position as a fraction of finger length (Buryanov & Kotiuk 2010, 66 adults) times the male mean lengths. "Skin" is Greiner's male surface link lengths; his index-finger rows do not add up to his own index total, so treat that row with suspicion.

| Digit | Last joint, X-ray / skin | Middle joint, X-ray / skin | Drive tail covers | Tail lands on |
|---|---|---|---|---|
| Index | 21 / 28 | 44 / 51 | 26 to 42.5 | Middle segment. 2 mm over the last joint on the skin numbers |
| Middle | 22 / 28 | 50 / 55 | 26 to 42.5 | Middle segment, 2 mm over the last joint on the skin numbers |
| Ring | 22 / 30 | 49 / 54 | 26 to 42.5 | Middle segment, 4 mm over the last joint on the skin numbers |
| Little | 22 / 27 | 43 / 45 | 21 to 37.5 | Middle segment on the X-ray numbers. **6 mm over the last joint on the skin numbers** |
| Thumb | 34 / 34.5 (the joint in the thumb); on the user's hand about 26, and the base joint about 57 **[est: camera]** | none | 26 to 42.5 | Between the thumb's two joints, as the user asked. It starts within a millimetre of the nearer joint by these estimates, so check it on the hand |

The sense tail is narrower (4.5 mm on the digits) and sits inside the drive tail's span. The four side tails are in the same place on the finger as on the first print, which the user judged about right, but that was by eye on paper. If a tail sits on a joint, change the line count of that pad to move it.

#### Known problems (untested)

- **The palm pad now crosses the crease where the fingers fold down.** It reaches to about 5 mm from the finger bases. The first version stopped short and the user wanted the knuckles covered. Expect it to buckle or lift there in a fist.
- **The palm pad is widest at its tail end** (77.4 mm, against 71.0 mm at the far end), because its trace lanes grow toward the tail **[src: generator outline]**. Turned a quarter turn, the tail end is the thumb side, so the wider end lies over the thumb muscle, which moves.
- **The thumb's tail starts right at the joint in the thumb** (26.0 mm against a joint at about 26.3 mm, both estimates). Sliding the pad 2 or 3 mm less far over the thumb tip moves the tail clear. The pad also runs about 17 mm past the thumb's base joint, onto the ball of the thumb, where the hand creases.
- **The thumb tails** go round the side of the thumb, fold once, and run down the back of the thumb to the hand (4.12). How they take the thumb swinging across the palm is not checked.
- **The fan-in strip on the side of each finger** bends edge-on when the finger bends, which a flat FPC resists. If the mock-up shows it wrinkling, the fallback is a 6-line field (11 mm) so the whole board stays on the palm side.
- **It is sized to one hand.** A mean female index finger is 69.6 mm, so the long pad overhangs onto the palm by about 4 mm, and her hand is 79.5 mm wide against a 77.4 mm palm pad **[calc]**.

#### On the glove (Proposed, untested)

- **Which side:** all pads on the palm side. A finger pad can be turned end for end, which moves its tail to the other side of the finger and reverses the drive-line order (firmware map). So the same design works on either hand: index tail on the thumb side, little-finger tail on the outer side, middle and ring tails through the gaps between fingers.
- **Bending:** the laminate does not stretch and the palm side of a finger gets shorter when it bends. A pad glued along its whole length would buckle at each joint. **Proposal:** fix each finger pad at the fingertip only and hold the rest under two or three loose fabric loops, so the pad slides toward the palm as the finger closes **[est: not tested, and the slide distance is not known]**.
- **Tail to board:** see 4.12 and 4.16. The tails are 200 to 300 mm long and plug straight into the board on the forearm, with no extenders.
- **Lamination:** the palm body (77.4 x 105.3 mm) fits one A6 sheet (105 x 148 mm) with 14 mm of border each side **[calc]**.

#### Evaluate

- **Before any order:** print `hardware/fpc/build/print_1to1_hand.pdf` (three A4 pages) at 100% (check the 50 mm bar), cut the outlines, and tape them to the glove while wearing it. Make a fist. Look for: tails on a joint, the palm pad lifting at the finger crease or the thumb, the side strips wrinkling, tails that cannot reach.
- Crosstalk test: press two taxels on one sense line, measure the shift on a third unpressed one.
- Coverage map against the MANO hand regions.

- **Why crosstalk does not grow with the hand:** each sense line only touches its own pad's 25 to 32 taxels, about the same as a stock pad's 32.

### 4.7 Power and analog rail

- **Previous:** 5 V from the Nano, no decoupling capacitors anywhere on the board. **[src]**
- **Gap:** a 5 V divider into a 3.3 V ADC is out of range, and supply noise goes straight into the reading.
- **Fix:** 595s, muxes and pulldowns all on the 3.3 V rail that is also the ADC reference. The reading is then a ratio and supply drift cancels. 100 nF on every IC, ground plane, filtered VDDA, an analog test point.
- **On the generated board (4.13) [src: `hardware/rev1-reader/fab/bom.csv`, README]:** eight 100 nF capacitors, one per IC, one 10 µF bulk capacitor, and test points on the four mux commons, one drive line, GND and 3.3 V. 3.3 V comes from the WeAct board's regulator.
- **Checked on paper 2026-11-23, closes the open point here:** the reader board has no ferrite or VDDA filter of its own, and does not need one. On the WeAct board 3.3 V feeds VDDA through a ferrite (FB1, 1 kΩ at 100 MHz) with 10 nF and 1 µF on VDDA, and VDDA feeds VREF+ through a 0 Ω link (R6) with 100 nF on VREF+ **[src: WeAct schematic V1.0 for the 2x12 QFN48 board, `Hardware/QFN48/WeAct-STM32G431CxUxCoreBoard_V10_SchDoc.pdf` in WeActStudio.STM32G431CoreBoard]**. So the ADC reference is the same 3.3 V rail the dividers run from, behind a ferrite, and the ratio argument holds for slow drift. The reader board leaves the socket's VREF+ pad unconnected, which is correct. R6 being fitted is read from the schematic (no "NC" mark) and should be looked at on the real board.
- **Side effect to check:** HC logic at 3.3 V is slower and has higher on-resistance than at 5 V **[est]**. That feeds the droop in section 5.
- **Evaluate:** rest noise on USB power vs a bench supply. A small difference means the rail is fine.

### 4.8 Link to host

- **Previous:** UART into the Nano's USB bridge at 2 Mbaud, about 200 kB/s, which caps a 514 byte frame at 389 Hz. **[calc]**
- **Gap:** a whole-hand frame is 2,472 bytes (1,648 taxels packed at 12 bits) to 3,584 bytes (the full 32 x 56 grid at 2 bytes a cell). At 200 kB/s that is 56 to 82 Hz. **[calc]**
- **Fix:** native full-speed USB, roughly 1 MB/s in practice **[est]**. At 100 Hz the unpacked frame needs about 360 kB/s, so it fits with margin. **[calc]**
- **Board detail, checked:** the ordered WeAct board's USB-C is wired to the MCU's own USB pins **[src: `hardware/rev1-reader/README.md`, which records the check against WeAct's schematic]**. The board has no debugger on it. Still to confirm on the real board when it arrives. **The reader board has no USB connector of its own**: the host cable plugs into the WeAct board.
- **Evaluate:** sustained bytes/s on the host, zero gaps in the frame counter over 10 minutes.

### 4.9 Firmware and scan engine

- **Previous:** `analogRead` loop, bytes sent mid-scan, `AA 55` header that can also occur in data, no counter, timestamp or checksum. **[src]**
- **Gap:** 6.5 µs of CPU overhead per taxel, no way to detect a dropped frame or align frames to video.
- **Fix:** timer-triggered scan with DMA. Each frame carries a counter, a µs timestamp and a CRC, with framing that cannot be faked by data. Masked cells skipped. Double buffer into USB.
- **Evaluate:** frame rate and jitter from timestamps. CRC failure count. Row-to-row skew is fixed and known.
- **What exists (2026-11-24):** `firmware/flexitac_compat/` is none of the above. It is a plain table-driven `analogRead` loop in the stock frame format, for the forearm board (re-pointed from the hand board on 2026-11-24), checked in simulation only. The scan engine in the Fix line is still to do.

### 4.10 Calibration and normalisation

- **Previous:** baseline is the median of the first 30 frames. Each frame is divided by its own max. **[src]**
- **Gap:** dividing by the frame max destroys absolute force. Baseline is never updated.
- **Fix:** ADC self-calibration at boot. Rolling baseline that only updates with no contact. Per-taxel gain from a force calibration. One fixed normalisation shared with sim. Raw values always logged.
- **Evaluate:** known weights give repeatable readings per taxel over time and agree across taxels. Baseline drift over a session.

### 4.11 Cost and scale

- **Previous:** ~512 taxels per ~$30 unit, $25 of it the Nano. **[src]**
- **Fix:** readout cost scales with drive lines + sense lines (32 + 56 = 88 for the hand; the generated board carries 32 + 64 = 96), not with taxels (1,648). One MCU.
- **Evaluate:** the real assembly quote. Watch setup fees and the count of unique parts.

### 4.12 Pad-to-board wiring

- **Previous:** a stock pad's two short tails each plug into an extender board, and an FFC cable runs from there to the reading board. **[src: guide]**
- **Gap:** copied to a hand, that is twelve extenders and twelve cables on a glove. Checked against a finger, it does not work at all (below).
- **Fix (Proposed 2026-11-23, untested):** no extenders and no cables. Every tail is drawn long enough to reach the board and plugs straight into it. **The board sat on the back of the hand when this was written. Since 2026-11-24 it sits on the forearm (4.16), so the tails are about twice as long and the route table is updated. Other text in this section describes the hand-mounted board.**

#### Why the short-tail version failed

Checked on a 20 mm wide finger, about 63 mm round **[est: circumference taken as π x breadth]**:

| Check | Result |
|---|---|
| Where the tails end | The tail leaves the pad 14.7 mm round from the middle of the finger's underside. The back of the finger is 31.5 mm round. So a 25 mm tail ends 8 mm past the back, and the 35 mm one 18 mm past it, down the far side **[calc]** |
| Direction | A side tail runs round the finger. An extender passes the signal straight on, still round the finger. Nothing turned it toward the wrist |
| Space | Two extender boards had to sit on the back of one finger segment, about 20 x 24 mm. Extender sizes were never checked |

This is why v0.7 was not ordered.

#### The route for each tail

`flexitac-gen` allows tails up to 200 mm on its surface template **[src: generator profile `jlc-fpc-surface-v1`]**. That cap is lifted in `hardware/fpc/generate.py` (`TAIL_CAP_MM` 320), and all four designs pass the generator's DRC at the lengths below **[src: `summary.json`]**. Lengths needed are **[calc]** from the glove model and one photo of a right hand (`hardware/glove-model/out/forearm_report.txt`, worst case: fist and wrist bent forward). That report was the first estimate, made before the rows were placed, and its answer for the drive tail was 270 mm. Once the rows were placed, the fit check left less than the 5 mm limit of spare on the longest tails at 270 / 280, so the finger pads were lengthened to 290 / 300 (smallest spare now 6.4 mm **[calc: `hardware/forearm-board/fab/fit-forearm.txt`]**). The forearm board's own fit check is the test, not a try-on.

| Pad | Tails (drive / sense) | Route | Length needed [calc] | Folds |
|---|---|---|---|---|
| Index, middle, ring | 290 / 300 mm | Off the side of the middle segment, round to the back of the finger, one 45° fold, along the finger to the knuckle, across the back of the hand, then on along that finger's line over the wrist to its socket in a row on the forearm board (4.16) | 226.5 to 252.7 nominal, 231.6 to 257.7 worst of the sweep (hand-dependent) | 1 |
| Little | 290 / 300 mm | Same | 202.0 nominal, 207.1 worst | 1 |
| Thumb | 200 / 210 mm (own design) | As a finger: between the thumb's two joints, one fold, down the thumb, across the wrist 42 degrees off the arm's axis from the thumb side to a turned socket | about 175 | 1 |
| Palm | 280 / 290 mm | **The user's route (2026-11-23):** the pad is turned a quarter turn, the tail passes through the gap between thumb and index finger onto the back of the hand. **New 2026-11-24:** one 45° fold there turns it toward the wrist, then it runs down the middle of the back of the hand and over the wrist to one socket on the board's centre line, the same for both hands. It now crosses the wrist | about 233 | 1 (new, not tried) |

- **The sense tail is 10 mm longer than the drive tail on every pad,** so the two connectors can sit one behind the other.
- **A 45° fold is how a straight strip turns a corner.** It also turns the strip over, which matters for the contact face (below). Fold round something about 2 mm thick, not to a hard crease **[est: general flex-circuit practice of bend radius at least ten times the thickness, not checked against JLCPCB's guidance]**.
- **Slack.** The back of a finger gets longer when it bends. The tails are fixed at the pad and at the board and must be free to slide in between, held by loose loops. The 25 mm allowance is a guess.

#### At the board

- **Twelve connectors are needed (agreed layout, decision 6):** six 32 pin (drive), one 16 pin (palm sense) and five 8 pin (digit sense). The 32 and 16 pin parts are the stock reader's, both bottom-contact **[src: generator profile, from the FlexiTac reader BOM and connector drawings]**. **The 8 pin part is not chosen.** It must be 0.5 mm pitch and take a 4.5 mm wide, 0.3 mm thick tail; the generator sized the 8 pin tail by the same rule as the other two (width 0.5 x (N + 1) mm) but has no drawing of an 8 pin connector behind it **[src: `ORDER_NOTES.txt`]**. Pick the part and check its drawing before the FPCs are ordered. Top- or bottom-contact is a free choice here and should be made together with the contact-face trace below.
- **Forearm board (4.16): fourteen sockets on the board, twelve in use on a hand.** Seven 32 pin (drive), one 16 pin (palm sense) and six 8 pin (finger and thumb sense).
- **Two-handed hand board (4.15, superseded): sixteen connectors on the board, twelve in use on a hand.** Eight 32 pin (drive), two 16 pin (palm sense) and six 8 pin (finger and thumb sense); the other hand's palm and thumb pairs stay empty.
- **Contact faces.** The two FPCs of a pad face each other copper to copper, so their tails arrive with contacts facing opposite ways **[src: flexitac-gen INTEGRATION.md]**. One of each pair has to be turned over. **Proposal:** put the 32 pin connectors on one face of the board and the sense connectors (16 pin and 8 pin) on the other, so neither tail is twisted. The alternative is a half twist in one tail.
- **All six pads are now built the same way round (2026-11-23).** The proposal above only works if the drive tail is the same sheet of the stack on every pad. It was not: on the fingers the drive FPC was the bottom sheet, on the thumb and palm the top sheet **[src: `pinout.csv`, `physical_side` column]**. `thumb.json` and `palm.json` now set `role_mapping` to top = columns, bottom = rows, with the two tail lengths swapped so the sense tail is still the longer one. After the rebuild the drive FPC is the bottom sheet and the sense FPC the top sheet on all four designs; outlines, tail lengths per role, pin order and the generator's checks are unchanged **[src: `summary.json` and `pinout.csv` compared before and after]**. **Put back the same day for the palm only:** the user routes its tail through the gap between thumb and index finger with no fold (route table above), where the other five tails have one. One fold fewer means the opposite stack order is wanted, which is what the palm had before the swap. So `palm.json` is back to its original (drive FPC on top, no `role_mapping`). The thumb then got a long finger pad (below), which has the drive FPC on the bottom by default, so no design carries a `role_mapping` any more: the five digit pads have drive on the bottom and one fold, the palm has drive on top and no fold. With the drive sheet of the five digit pads against the glove, all six drive tails then arrive contacts-down and all six sense tails contacts-up **[calc: one flip per fold, `hardware/glove-model/`]**. This makes the six pads agree at the board. It does not say which face meets the board: that still depends on which way up the pads sit on the glove and on each tail's folds.
- **Palm, changed 2026-11-24.** The palm tail now has one fold, like the five digit tails, so it flips like them. The mounting rule becomes the same for every pad: the wide-tail sheet goes against the glove. The sentence above about the palm having no fold and the opposite stack order describes the earlier route. Worked out from fold counts **[calc: `forearm_report.txt`]**, not tried.
- **Each fold flips both tails together,** so the pair stays opposite. Which face ends up toward the board after the route's folds has to be traced per pad before the board is drawn. **Not done.**
- **Board position.** On the forearm board every tail arrives at the wrist end: finger tails along their finger's line, the thumb tail 42 degrees off the arm's axis from the thumb side, the palm tail down the centre line. A flat tail cannot turn in its plane, so those lines fix where the sockets can go (4.16).
- **The stock pad** still uses its extender and cables into the palm port.

#### Not worked out

- Whether twelve connectors, the dev board socket and the rest fit on the back of a hand. The generated board (4.13) is 99 x 69 mm with six connectors, already wider than the hand, so a glove board needs a different layout. **This happened:** the board moved to the forearm (4.16), the finger tails needed more than 200 mm, and the generator's cap was lifted.
- Whether a folded tail survives being bent thousands of times next to the fold.
- Which contact face each tail presents after its folds, and pin 1 at the board.
- Fabrication cost of FPCs 172 to 235 mm long **[src: `summary.json` outlines]**. Not quoted. Six files (two per design), each its own fab order line.
- Whether the fab accepts the long coverlay openings (4.6).

#### Evaluate

- Print `hardware/fpc/build/print_1to1_hand.pdf` (three A4 pages), cut out, tape each pad on the glove, and fold each tail along its route with a pen as the fold former. Each tail should reach one spot on the back of the hand with a loop of slack while making a fist.
- A laminated stock pad taped along a finger tests bending and sliding on the real material before any custom order.

### 4.13 The rev 1 reader board that exists, and how it fits the hand

A reader board was generated on 2026-11-22 in `hardware/rev1-reader/`, before the hand FPCs were designed. Facts below are from its README, generator script and pin map **[src]**. Nothing is ordered or built, and no footprint has been checked against a physical part.

| Item | As generated |
|---|---|
| Size and stack | 99 x 69 mm, 4 layers (signal / GND / 3.3 V / signal) |
| Drive | 4x SN74HC595 on SPI, separate latch and output-enable, pull-up on output-enable. Two 32 pin connectors on the same 32 lines: J1 on the front (pin n = line n), J6 on the back with the pin order reversed |
| Sense | 4x CD74HC4067, one 16 pin connector per mux (J2 to J5), all 64 inputs wired, a 10k pulldown on each (value still open, decision 2) |
| MCU | Socket for the WeAct STM32G431CBU6 mini board. Mux A and B to ADC1 (PA2, PA3), C and D to ADC2 (PA6, PA7). Selects on PA0, PA1, PA4, PA5. SPI clock PB3, data PB5, latch PB7, output-enable PB9 |
| USB | None on the reader board. The WeAct board's own USB-C is used |
| Assembly | By hand, including the dev-board sockets. Fab is PCBWay |
| Checks | KiCad DRC 0 violations, 0 unconnected. Connection audit passes (re-run 2026-11-23). No electrical test |

**How one frame is read on this board:** one drive line on, then the four muxes step together through 16 channels. At each channel ADC1 and ADC2 convert mux A and C at the same instant, then B and D. That is 32 paired conversions per drive line and 1,024 per frame, as in section 3.

#### Review, 2026-11-23

- **The circuit matches the architecture in section 3,** and the chip pinouts in the generator script are correct for the 74HC595 and CD74HC4067.
- **It cannot connect the whole hand.** The hand pads have six drive tails and six sense tails (4.6). The board has two drive connectors and four sense connectors. Each mux has one connector, a finger pad's sense tail fills one connector and uses 8 of its 16 pins, and two tails cannot share a connector. So the board reads at most two hand pads at once (limited by drive), or the palm and three fingers on sense alone.
- **It does not fit the wiring plan in 4.12.** That plan needs the board on the back of the hand. At 99 x 69 mm it is wider than the hand it would sit on (90.4 mm male mean), before the dev board is stacked on it.
- **All six connectors are on one edge,** placed for routing and not for where the tails arrive.
- So this is a bench board: a stock pad, or one or two hand pads at a time.

#### Sense mapping

Proposed for the hand (same as 8.3), against what this board can take:

| Mux | Proposed for the hand | This board |
|---|---|---|
| A, inputs 0 to 15 | Palm, 16 lines | J2: palm, or a stock pad |
| B, 16 to 31 | Thumb and index, 8 lines each | J3: one finger, 8 channels idle |
| C, 32 to 47 | Middle and ring | J4: one finger, 8 channels idle |
| D, 48 to 63 | Little, then 8 unused | J5: one finger, 8 channels idle |

Nothing electrical stops the proposed mapping. It needs two connectors on muxes B and C, each wired to half the channels, and six drive connectors in parallel. No chip changes.

#### Ways to connect all six pads (open, decision 6)

| Option | What changes | Cost |
|---|---|---|
| Redo the board for the glove | Twelve connectors placed where the tails arrive, on both faces or two edges, board sized for the back of the hand | Most work. Twelve connectors do not fit on the one 99 mm edge that holds six now. Should wait for the paper fold test |
| Passive hub board on the hand | Twelve tails plug into the hub, five ribbon cables run to this reader board on the forearm | Reader board unchanged, uses the cables already ordered. The hub needs seventeen connectors |
| One hand-shaped sensor sheet | The joining of fingers and palm happens in the copper. Two to five tails leave at the wrist | Removes the connector problem and nearly fits this board as is. Hand-drawn FPC with meandering routing, one hand size, a large panel, and any error redoes the whole sheet. The generator cannot make it |

**Proposed first, then dropped:** order this board as the bench board, use the six pads to learn sizes, bending and sliding, then choose between a glove board and a one-piece sheet.

**Agreed by the user 2026-11-23 (decision 6):** since nothing is built, skip this board and draw one for the glove. The generated board stays in the repo as the starting point for the glove board's script and is not ordered. Sense: one 16 pin socket for the palm (mux A) and five 8 pin sockets for the digits (thumb and index on B, middle and ring on C, little on D). Drive: six 32 pin sockets in parallel. The five digit sense tails become 8 pin, 4.5 mm wide. The palm's 32 + 16 pin sockets are the stock reader's pair, so a stock pad can still be read there (its 12 pin sense tail sits loose in the 16 pin socket, see 8.3).

#### Evaluate

- Its README's checks before ordering: print the board 1:1, lay the WeAct board on the socket holes, lay the two connector parts on their pads.
- Bring-up on a stock pad on J1 and J2, then one hand pad.

### 4.14 The right-hand glove board (superseded the same day by 4.15)

*Kept as the record of the first drawn board. Its files are in `hardware/glove-board-right/`.*

**Previous.** Decision 6 asked for one board on the back of the hand with twelve sockets. Until now it existed only as a socket layout in the glove model.

**Gap.** Twelve sockets take most of an 80 x 68 mm board, the knuckles are closer together than a 32 pin socket is wide, and the 32 drive lines have to reach six sockets that point three different ways. Drawn the way the bench board was (contact n = line n, one bus), the drive lines cross each other at every socket.

**Fix.** `hardware/glove-board-right/` (moved there when 4.15 replaced it; its README has the full description and the list of weaknesses).

| Item | As drawn |
|---|---|
| Size, stack | 80 x 68 mm with one corner cut, 4 layers **[calc: outline from the glove model]** |
| Sockets | Drive: six 32 pin on the top face. Sense: one 16 pin and five 8 pin on the underside, under or just behind their drive socket. All THD0515 series, bottom contact, 1.5 mm tall **[src: THD drawing]** |
| Drive wiring | One set of four 74HC595. Two flat ribbons on the top face pass through the socket pads (index to thumb, middle to ring); rows of vias under the palm, index, ring and little sockets are joined by 16-lane bundles on each inner layer |
| Sense wiring | Underside: socket, a row of eight 0402 pulldowns the lines pass between, mux. Three groups pass between the MCU header pins, two traces per gap |
| Contact order | Free. Each socket contact's driver bit or mux channel is read back from the board into `pinmap.json`; firmware uses the table |
| Mux groups | A: palm (16). B: index and thumb. C: middle and ring. D: little, 8 inputs spare |
| Parts | TSSOP-16 and TSSOP-24 chips (1.2 mm, lower than the sockets), 0402 passives |
| MCU | The rev 1 socket, moved without turning; same twelve pins. USB-C toward the little finger |

**Why the contact order had to become a table.** Any pad contact may be driven by any of the 32 outputs and read on any channel of its mux, as long as each taxel ends up with its own pair. Fixing the order was a habit carried over from the stock board, where one pad meets one connector. Letting it go is what allows 32 traces to run from socket to socket without crossing, and it costs one lookup in firmware.

**Evaluate.**
- Done on the files: KiCad rule check (0 errors), connection audit read back from the board (75 checks), pads against board (54 checks). **[src: `hardware/glove-board/fab/`]**
- Not done: a 1:1 print on the hand with paper tails; real sockets and the real STM32 board on the print; any electrical test; firmware that reads the table.
- Costs accepted in this draft, each open to change: small parts that point to fab assembly; inner planes cut by the drive bundles; 76 vias on sense lines; a placement the router only completes in some positions.

---

### 4.15 One board for both hands (Proposed, 2026-11-24; superseded by 4.16 the same day)

*Kept as the record of the hand-mounted two-handed board. Its files are in `hardware/glove-board/`. It is complete on paper and is still the only board that reads two stock pads at once. The board that is now the direction is 4.16.*

**Previous.** Section 4.14: a board shaped for the right hand, with its cut corner over the right little-finger knuckle and the thumb and palm sockets on one side.

**Gap.** The user wants to work with both hands and wants one board design. The right-hand board cannot be turned over (the module and the drive sockets would face the skin) and cannot simply be mirrored at the fab (chips and module are not mirror-symmetric). A bench board with cables to both hands was considered and set aside: 12 tails and 248 conductors a hand **[calc: 6 x 32 + 16 + 5 x 8]**.

**Fix.** `hardware/glove-board/` (its README has the full description and the list of weaknesses).

| Item | As drawn |
|---|---|
| Sockets | Eight drive (top) and eight sense (underside) pairs. Finger slots S1 to S4 are shared by both hands in opposite order. Thumb (TL, TR) and palm (PL, PR) are mirror pairs; a hand uses the pair on its thumb side |
| What is mirrored | S1/S4, TL/TR and PL/PR exactly, about x = -4.3 mm. S2 and S3 are not (they cannot share a row), so the left middle finger's socket is 14.6 mm further from its knuckle than the right's **[calc]** |
| Pads | Unchanged. Every tail leaves the middle of its pad, so a pad turned half a turn is the left-hand pad **[calc: `check_pads.py`]** |
| Outline | 80.8 x 68 mm rectangle with two pockets (radius 5.4 mm) round where each hand's little-finger knuckle sits. The right-hand board's corner cut cannot be used: the other hand's palm socket needs that corner |
| Module | Turned a quarter turn, centre of the board, USB-C toward the wrist |
| Muxes | Five. A: PL. B: S1 + TL. C: S2 + S3. D: S4 + TR. E: PR. Outputs on PA2, PA3, PA6, PB15, PB14. A hand uses four, two per ADC: 4 x 16 / 2 = 32 conversions per drive step, the figure section 3's table is built on **[calc]**. All 80 inputs are used, each with a pulldown |
| Why a fifth mux | The alternative was 16 palm sense lines across the board to share mux A. One more chip and 16 resistors made the two sides independent, which is what lets one side be the other's mirror image |
| Thumb drive lines | Along the left and right board edges, 16 lanes on the top face and 16 on the underside. A ribbon across the top face (as in 4.14) leaves no ground for vias beneath it, where that side's mux and pulldowns must sit |
| Palm corners | Palm mux on the top face. 16 vias bring the palm lines up; pulldowns and a ground bar on one side of that column, the mux on the other; the mux's other pins leave through a gap in the column. Drawn as fixed geometry |
| Planes | The drive lanes wall off two regions of both inner planes (everything above the S1 - S3 - S4 lanes, and the lower left zone with the module's 3.3 V pins). Each plane has two 0.5 mm straps on the top face across those walls. The build refills the planes at a 0.5 mm minimum width and fails if either falls apart |
| Routing | Left cluster routed "twinned": each step must be free on the left and at the mirror point on the right, and both are laid together |

**Evaluate.**
- Done on the files **[src: `hardware/glove-board/fab/`]**: two-hand fit simulation (80 checks), KiCad rule check (0 errors, 0 unconnected), connection audit read back from the board (96 checks), pads against board for both hands (97 checks, 1,648 taxels a hand, two stock pads on one board).
- The fit limits were fixed before looking at results and are the right-hand board's own worst figures: side offset 2 mm and angle 3 degrees **[est]**, fist slack 5 mm, knuckle 5.3 mm, tail over a neighbouring socket 4 mm **[calc]**. Passing means "no worse than 4.14 by these measures".
- Where it is worse than 4.14 and the limits do not show it: the pocket surrounds the little-finger knuckle on three sides (10.8 mm wide round a 13.9 mm finger **[calc]**); a corner overhangs the edge of the hand; a finger tail lies over the top-face palm mux; fine-pitch parts on both faces; drive lanes on all four layers.
- Not done: any real hand, left or right. The left hand is the right hand mirrored. Real parts on a print. Any electrical test. Firmware exists (`firmware/flexitac_compat/`, table-driven from `pinmap.json`, both hands and stock pads) but is only checked in simulation and compiled (STM32 core 3.1.0); it has not run on hardware.
- **How fragile the routing is:** less than 4.14, still not robust. Of eight trial builds with one part moved 0.3 to 0.5 mm (mux B, mux C, the S1, S2 or S3 pulldowns), six routed completely and two left one or two lines unrouted **[src: trial runs 2026-11-24, made before the plane straps were added]**. A build takes under a minute, against the hours of search 4.14 needed.
- **Open, not checked:** whether the WeAct module itself uses PB14 or PB15 for anything (only their ADC channels are sourced); whether KiCad's 199 "isolated copper" warnings are all plane slivers (the count is the same as on the 4.14 board, which suggests a reporting cap).

### 4.16 The forearm board (Proposed, 2026-11-24)

**Previous.** Section 4.15: one board on the back of the hand, 80.8 x 68 mm, eight socket pairs, five muxes, pockets round the little-finger knuckles.

**Gap.** The user decided to mount the board on the forearm just below the wrist, held by a 3D-printed bracelet with straps, instead of on the back of the hand, which "might be unstable" **[user, 2026-11-24]**. The user confirmed what that costs: 7 socket pairs, 4 muxes, one PCB for both arms, one new fold in the palm tail, tails of about 290 / 300 mm. The hand board also had weaknesses of its own (4.15): pockets surrounding a knuckle on three sides, a finger tail over a top-face mux, fine-pitch parts on both faces, drive lanes on all four layers.

**Fix.** `hardware/forearm-board/` (its README has the full description and the list of what is not known) and `hardware/bracelet/`. The model behind the decision is `hardware/glove-model/forearm_model.py` with its output `forearm_report.txt`.

| Item | As drawn **[src: `hardware/forearm-board/README.md`, `fab/bom.csv`]** |
|---|---|
| Size | 58 x 112.5 mm plain rectangle, 4 layers, 1.6 mm, four 3.2 mm mounting holes in the corners (M3) **[calc: `sym.py`]** |
| Sockets, top face | Seven 32 pin drive sockets, mouths toward the wrist: four finger rows R1 to R4 one behind the other down the arm, the palm socket PA behind them on the centre line, two thumb sockets TL and TR at the wrist end turned 42 degrees |
| Sockets, underside | Seven sense sockets just behind them: one 16 pin (palm), six 8 pin |
| A hand uses | Six of the seven pairs. Right hand: TL, PA, R1 to R4 = index, middle, ring, little. Left hand: TR, PA, R1 to R4 = little, ring, middle, index |
| Circuit | The section 3 architecture: 32 drive lines from four 74HC595, 64 sense inputs each with its own pulldown, four 74HC4067 muxes, every input used. Muxes on PA2 (U5), PA6 (U6), PB14 (U7), PB15 (U8), two on each ADC. PA3 is not used |
| Parts | 7 x 32 pin, 1 x 16 pin and 6 x 8 pin THD0515 sockets, 4 x TSSOP-16 driver, 4 x TSSOP-24 mux, 65 x 0402 resistors, 8 x 100n, 1 x 10u, two 2x12 header sockets for the WeAct module. Module on the top face, USB-C toward the elbow |
| Against the hand board | One mux, one 32 pin socket, one 16 pin socket and 16 pulldowns fewer; no chips on the top face; no pockets in the outline; mounting holes |
| Pads | Four designs, six pads, 1,648 taxels a hand (4.6). Tails 290 / 300 mm on the fingers, 280 / 290 on the palm, 200 / 210 on the thumb. The palm pad now mounts like the finger pads (4.12) |
| Bracelet | Tray 76.8 x 115.4 x 7.6 mm **[src: Fusion bounding box]**: board on four posts 4 mm above a 2 mm floor, four strap lugs with slots for two 20 mm straps, open wrist end. A 58 x 5.1 x 4 mm guide bar screws down on the two wrist-end posts and keeps the drive tails from lifting without pinching them. Screws: M3 machine screws into nuts held in pockets under the tray, from the kit the user picked: two M3 x 12 through the guide bar at the wrist end, two M3 x 8 at the elbow end, a washer under each head **[est]**. Never printed or worn |
| Firmware | `firmware/flexitac_compat/` re-pointed at this board: four muxes, one stock pad (in PA), tables generated from `pinmap.json`. Simulation passes; compiles (31,960 bytes of 131,072 flash, 10,116 of 32,768 RAM **[src: arduino-cli output]**); not run on hardware |

**Why it looks like this (what the routing taught).**

- **Rows, not a fan.** A flat tail cannot bend edgewise, so each finger tail runs on along its finger's line across the wrist. Those lines converge: at the first row they are 7.9, 7.2 and 5.5 mm apart, and a tail is 16.5 mm wide against a socket 21.3 mm wide **[calc: `forearm_report.txt`]**. The sockets cannot sit side by side, so they stand one behind the other and each tail lies over the sockets in front of its own. A physical constraint decided the layout before any routing.
- **Each finger row serves both hands.** A row sits halfway between the right hand's finger line and the mirrored left hand's. The worst sideways miss is 1.2 mm and the worst angle 0.9 degrees **[calc: `fab/fit-forearm.txt`]**. The thumb still needs a mirror pair, because its tail comes from the thumb side. The palm needs one socket because its new fold puts it on the centre line.
- **The thumb sockets were first fed by a 32 trace ribbon on the top face** from the first finger row. It would not clear the mounting pads and the other sockets. Feeding them on the two inner layers, up the left side under the ends of the finger sockets (where there are only surface pads and no holes), worked first time. Inner layers are free wherever there are no vias.
- **Sense lines that would not route were not a capacity problem.** The lines had been assigned to their pulldowns in mirrored order, so they had to cross. Reversing the order fixed it. Check the ordering before adding space.
- **The right side routed badly** (lines detouring under the module and between header pins) while the left routed cleanly. The fix was to copy the left's arrangement in mirror image (pulldown row above the lines' travel band, so lines turn up into it) rather than tune the right. Eight short top-face hops remain (8 vias); the longest sense line is 57 mm, the shortest 11 **[src: `plan.json`; calc]**.
- **A mounting hole was first put on the centre line at the wrist end.** Modelling the bracelet showed the palm tail runs exactly there on both faces, so the holes moved to the corners. The bracelet's first guide bar would also have sat on the thumb sockets' corners; that was found by checking it against the board plan. Designing the thing that holds the board found faults that the board's own checks could not.

**The cost of the move, stated plainly.**

- Only one 16 pin sense socket, so the board reads **one stock pad at a time** (the hand board read two). Two at once needs the hand board or a second forearm board.
- Tails about twice as long (the generator's 200 mm cap was lifted, and no fab has been asked about them).
- Seven tails lie over each other and over the sockets in front. Whether they can be plugged in by hand in that order is not modelled.
- Wrist slack is not designed. With the hand flat and the wrist bent back 70 degrees, about 85 mm of each finger tail has to bow up or slide **[calc: `hardware/forearm-board/fab/fit-forearm.txt`; the earlier model said 79]**; the bracelet has a guide bar and nothing more.
- The palm tail's new fold has not been tried, and it changes the one arrangement the user did try on a hand.

**Evaluate.**

| Check | Result **[src: `hardware/forearm-board/README.md`]** | Does not cover |
|---|---|---|
| `fit_forearm.py` | 46 checks pass, both hands. Smallest spare tail in a fist with the wrist bent forward: left index 6.4 mm, left middle 7.6 (limit 5.0) | A real arm. The wrist allowance (18 mm radius, 70 degrees) is an estimate. The wrist bent back is not checked |
| KiCad rule check, 0.15 mm clearance | 0 errors, 0 unconnected; 175 "isolated copper" warnings and 1 "dangling track" | Part bodies (courtyard checks are off), anything electrical |
| `verify.py` | 86 checks | That the datasheet pin tables typed into it are right for the parts |
| `check_pads.py` | 95 checks, 1,648 taxels on each hand | Which way round a tail really seats; anything mechanical |
| Firmware simulation | all cases pass | Hardware |

- **Not done:** any arm, left or right (the left is assumed to be the right's mirror image); plugging seven stacked tails by hand; the bracelet printed; any electrical test; a quote for two-sided assembly or for the long FPCs. PB14 and PB15 as ADC inputs rest on one source.
- **The pulldown value is still open:** see [velostat-test.md](velostat-test.md). Do not order.

### 4.17 The hand-wired forearm board (Proposed, 2026-11-25)

**Previous.** Section 4.16: the forearm board with fourteen 0.5 mm flat-cable sockets, placed and turned to meet the flat tails of flex pads.

**Gap.** The flex pads were priced at JLCPCB and are not being ordered: about US$140 to 176 for one cut-apart sheet of five, about US$450 as eight separate orders **[src and calc: [notebook.md](notebook.md), 2026-11-25]**. The user decided on 2026-11-25 to make the pads by hand (bare wires as the stripes, Velostat between two films: `hardware/diy-pad/`, untested) and agreed to replace the sockets with 2.54 mm holes. A hand-made pad ends in loose wires, and a 0.5 mm socket cannot take a wire.

**Fix.** `hardware/forearm-board-wired/` (its README has the full description and the list of what is not known). The circuit of section 3 is unchanged. Only the connectors and the layout changed.

| Item | As drawn **[src: `hardware/forearm-board-wired/README.md`, `fab/bom.csv`]** |
|---|---|
| Board | 60 x 126.4 mm, 4 layers, 1.6 mm, four M3 holes. 2 mm wider and 13.9 mm longer than 4.16's **[calc]** |
| Connectors | Seven identical 2 x 20 rows of 1.0 mm holes at 2.54 mm, J1 to J7. Pins 1 to 4 and 37 to 40: eight sense lines. Pins 5 to 36: the 32 drive lines, the same on every header |
| Pads to headers | Thumb J1, index J2, middle J3, ring J4, little J5, palm J6 with its sense lines 9 to 16 on J7. The same for both hands. 237 wires for one hand **[calc]** |
| Chips | 4 x 74HC595, 4 x 74HC4067, 56 pulldowns and a pull-up, all on the underside |
| Sense inputs | 56 wired, 8 mux inputs spare (4.16 had 64 wired, eight of them for the other hand's thumb socket) |

Why it could be redrawn from nothing rather than adapted:

- **The constraint behind 4.16's layout is gone.** A flat tail cannot bend edgewise, which put the sockets on the tails' lines, in rows, at angles, with a mirror pair for the thumb. A wire bends any way. So the headers are identical, stand in a plain stack, and serve either hand with no mirror pair.
- **Identical pin order makes the drive bus trivial.** Each drive line is one straight top-face track through the same pin of all seven headers, two tracks in each gap between pin columns. 4.16 needed ribbons between sockets, lanes on the inner layers and 128 vias on the 32 drive lines for the same job; here they have none **[calc: counted in the two `plan.json` files]**.
- **A through-hole is a connection between the faces.** The drivers sit behind J7 on the underside and reach the bus through J7's own pins. The inner layers are whole planes again, apart from the holes.
- **One face of small parts.** With nothing surface-mount on the top face, the fab places parts on one side only. Not quoted.
- **2.54 mm holes do not commit to a wiring method.** They take a soldered wire, a pin header or a ribbon-cable header. That is why the board could be drawn before the test pad is built: the pad's result can change the pulldown value and the wire, but not the holes.

What it costs:

- A bigger board, and 237 hand-soldered joints in place of twelve plugs.
- Sense tracks up to 118.8 mm long (57 mm in 4.16), 14 abreast in each margin on each face, 0.15 mm apart **[calc: `plan.json`]**, with unshielded wires beyond them. Each line has its pulldown at the header, so a line that is not being read sits near ground; the coupling between neighbours has not been worked out or measured **[est: not expected to matter at this scan rate]**.
- Each header row is 40 holes through both planes.
- The palm takes two headers.
- No stock FlexiTac pad can plug in. The flat-cable board is kept for that.
- The bracelet of 4.16 does not fit and is not redrawn.

**Evaluate.** Rule check 0 violations and 0 unconnected; `verify.py` 91 checks; `check_board.py` 39 checks, 1,648 sensing points on each hand; firmware simulation passes and the firmware compiles **[src: `fab/` logs, 2026-11-25]**. What would change it: the test patch failing (then there is nothing to wire to it), a wire or header choice that needs other hole sizes or spacing, or crosstalk on the long sense lines once measured.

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
| 2 | Pulldown value | 10k / other | Measure a Velostat sample with copper tape and a multimeter when it arrives (procedure: [velostat-test.md](velostat-test.md)). On the hand-wired board (4.17) the pulldowns are R1 to R56 and the proposal is that the fab fits the underside parts, so the value has to be known before an assembled order (or the resistors left off and fitted by hand later). It also matters if the value comes out high enough to need a buffer on the mux commons or low enough to force droop option B or C (4.3) | 56 resistors on the hand-wired board, droop size |
| 3 | Droop fix | A software / B parallel 595s / C buffers | A for rev 1 | 595 count (4 vs ~24) |
| 4 | Mux select wiring | shared / two groups | **Proposed: shared**, as drawn on the generated board (PA0, PA1, PA4, PA5) | Pin budget |
| 5 | ~~Dev board~~ | | **Closed 2026-11-23: WeAct STM32G431CBU6 core board**, two ordered 2026-11-20 ([orders.md](orders.md)). The Nucleo-G431KB is dropped. The generated reader board is built around it (4.13) | closed |
| 6 | Pad-to-board connection | (a) six pads, twelve tails into a glove board with twelve connectors / (b) the same pads into a passive hub, then cables to the generated reader board / (c) one hand-shaped sheet with a few tails at the wrist | **Agreed 2026-11-23: (a), one glove board.** A 16 pin palm socket, five 8 pin digit sockets and six 32 pin drive sockets in parallel, on a board on the back of the hand. The generated six-connector board is not ordered. The five digit sense tails are now 8 pin in the design files. Still open inside it: connector positions (fold test), the 8 pin connector part, contact face per tail, and whether it all fits on the back of the hand | Board layout (drawn: now the forearm board, 4.16) |
| 7 | ~~Thumb pad~~ | | **Closed 2026-11-23 by the user: the thumb wears a long finger pad**, so its tail sits between the thumb's two joints. `thumb.json` is deleted | FPC design count: 3 |
| 8 | How pads mount on a human hand | glove / adhesive / straps | **Glove: user's choice 2026-11-22** (one-size cotton, amazon.ca B07ZMXNCQ5). **Proposed** attachment: pad fixed at the fingertip only, held by loose fabric loops further down, so it can slide when the finger bends (4.6). Not tested | Tail routing, step A5 |
| 9 | Pin map | which MCU pins reach ADC1 and ADC2 | **Proposed:** the map in `hardware/rev1-reader/pinmap.json`, drawn for the ordered WeAct board (mux commons on PA2, PA3, PA6, PA7 on the bench board; on the superseded two-handed hand board PA2, PA3, PA6, PB15, PB14 (4.15); **on the forearm board PA2, PA6, PB14, PB15**, see 4.16; selects on PA0, PA1, PA4, PA5; 595 on PB3, PB5, PB7, PB9). 12 I/O. Its README records a check against ST datasheet DS12589 and WeAct's schematic. Not checked on a real board | Firmware, rev 1 board |
| 10 | How a hand-made pad's wires join the board (new 2026-11-25) | wires soldered straight into the holes / pin header and jumper wires / ribbon cable with a 40-way plug | **Proposed:** solder straight in for the first pad: lowest, cheapest, nothing to buy. The holes take all three, so the board does not wait on this (4.17) | Headers and plugs to buy; how tall the wiring stands on the arm |
| 11 | Pad construction (new 2026-11-25) | hand-made wire pads (`hardware/diy-pad/`) / flex pads of 4.6 after all | **User: hand-made.** Untested; the 8 x 12 test patch is the first step. Decision 6's flat tails and sockets no longer apply to the current board | Everything downstream of the pads |

---

## 8. Plan

### 8.1 Revisions

- **No stock board build.** Agreed 2026-11-19: the rev 1 board is small enough to design straight away, so building the original board and Nano first would only add two weeks.
- **Stock pads as the test article.** Order the original 12 x 32 FPC pads now (Gerbers exist). They are the first thing rev 1 reads, while the hand FPCs are still being drawn.
- **Rev 1:** new reading board with a socket for the WeAct STM32G431CBU6 core board (ordered, decision 5). **Generated 2026-11-22** in `hardware/rev1-reader/`: 99 x 69 mm, 4 layers, a bare board from PCBWay with every part soldered by hand. Not ordered. As generated it reads a stock pad, or any two pads at once. It does not take the whole hand without adapters or a respin (decision 6). It must read **both** a stock pad and the hand pads. Validates the risky parts: shared drive bus, per-line termination, flipped scan, dual ADC firmware. Review and options in 4.13. **Agreed 2026-11-23 (decision 6): this generated board is not ordered.** Rev 1 becomes a glove board with the same circuit and twelve sockets: drawn 2026-11-24 as the two-handed hand board (4.15), then as the forearm board (4.16). The cost, accepted: no cheap bench test of the circuit before the glove board is built.
- **Rev 2:** bare G431 on the board, same pins and firmware, plus whatever droop fix and pulldown value rev 1's measurements call for.

**Not fixed in rev 1 on purpose:** crosstalk within one sense line. The real fix is a transimpedance stage holding every sense line at a fixed voltage, which is 56 op-amp channels. Rev 1 measures how bad it is, and that decides whether rev 2 pays for it.

### 8.2 Design steps

The pads and the board only meet at the connectors. Fix that interface first and the two can then be designed in parallel.

| Step | What | Output | Depends on |
|---|---|---|---|
| **0** | **Interface contract.** Number of drive lines, sense lines per pad, connector count, pin counts, pinout, which pad plugs in where | One table (section 8.3) | nothing |
| **A1** | Hand measurements. **First paper try-on done 2026-11-23, pads resized to the user's hand from photos (4.6).** Still to do: three ruler measurements, a second try-on with the new sheets taped to the worn glove, and choosing where the board sits (decided 2026-11-24: forearm, 4.16) | Table in 4.6, paper mock-up | nothing |
| **A2** | Taxel grid per pad. **Done (proposed):** `hardware/fpc/designs/*.json` | Grid spec per pad, fits step 0 | 0, A1 |
| **A3** | FPC electrodes. **Done:** `python3 hardware/fpc/generate.py` builds both FPCs of each pad, all DRC checks pass | Gerber ZIPs in `hardware/fpc/build/` | A2 |
| **A4** | FPC outline and tails. Shape each pad to the finger or palm, route traces to gold fingers, add stiffeners | Final Gerbers, DRC clean | A3, A5 |
| **A5** | Wiring. **Proposed in 4.12:** long tails straight to a board (on the back of the hand when written, on the forearm since 2026-11-24, 4.16). Still to do: paper fold test, contact face and pin 1 per tail, strain relief | Tail lengths and exit directions | A1 |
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

This is the contract a glove board would need. The generated bench board (4.13) meets the drive bus, connector parts and palm rows, and has one sense connector per mux in place of the per-finger ports.

| Item | Value | Status |
|---|---|---|
| Drive lines on the bus | 32. Long finger pads and the thumb pad use 32, short 28, palm 25 | proposed |
| Sense inputs on the board | 64 (4x 4067), all 64 wired, each with its own pulldown. The hand uses 56 | generated board |
| Pad connectors on the board | **Generated board:** 2 drive connectors (J1 front, J6 back and mirrored, both carry all 32 lines) and 4 sense connectors (J2 to J5, 16 pins each). **The pads were drawn for 6 ports of one 32 pin + one 16 pin connector each.** These do not match | **open, decision 6** |
| Pads at once, no adapter | 2 **[calc: two drive connectors, each pad needs one]**. Two sense connectors stay free | generated board |
| Stock pad | Drive tail into J1 (pin n = `SCn`), sense tail into J2 (pin n = `SRn` = mux A channel n-1). Original FlexiTac pinout. The stock sense tail has 12 contacts in a 16 pin socket, so it reaches 12 of those inputs, and which 12 depends on the side it is pushed to (row below) | generated board **[src: `pinmap.json`]**; tail position open |
| Sense inputs per connector (generated board, not ordered) | The board wires all 16 pins of every sense connector. A finger sense tail, 16 pin when this board was reviewed, used pins 1 to 8, so it leaves 8 inputs of its connector unused. The hand needs 5 x 8 + 16 = 56 inputs but six sense connectors if every tail plugs in directly, and the board has four | open, decision 6 |
| Sense mapping | **Generated board:** J2 = `SNS0` to `SNS15` on mux A, J3 = `SNS16` to `SNS31` on mux B, J4 = `SNS32` to `SNS47` on mux C, J5 = `SNS48` to `SNS63` on mux D. The earlier plan (thumb, index, middle, ring, little packed 8 each into `SNS16` to `SNS55`) cannot be plugged into this board without an adapter | generated board **[src: `pinmap.json`]**; hand mapping open |
| Sense mapping wanted for the hand | Palm (and stock pad) `SNS0` to `SNS15` on mux A. Thumb, index, middle, ring, little take `SNS16` to `SNS55` in that order, 8 each | proposed |
| Pad ports on the glove board | 6 pads. (Forearm board, 4.16: seven 32 pin drive sockets, one 16 pin and six 8 pin sense sockets, a hand uses six pairs.) Each has a 32 pin drive connector. Sense connector: 16 pin for the palm, 8 pin for each of the five digits. 0.5 mm pitch. Proposed: drive connectors on one face of the board, sense connectors on the other (4.12) | **agreed 2026-11-23, decision 6**; faces proposed |
| MCU pins | Mux commons, forearm board: U5 PA2, U6 PA6, U7 PB14, U8 PB15, two on each ADC **[src: forearm-board README, citing `fab/verify-log.txt`]**. (Superseded two-handed hand board: A PA2, B PA3 (ADC1), C PA6, D PB15 (ADC2), E PB14 (ADC1) **[src: `hardware/glove-board/fab/verify-log.txt`]**.) (Bench board: PA2, PA3, PA6, PA7.) Selects PA0, PA1, PA4, PA5. 595 clock PB3, data PB5, latch PB7, output enable PB9 | proposed, decision 9 |
| Finger pads (the thumb wears one), drive tail (32 pin) | Pin k carries across-finger line k, counted from one end of the pad. On the short pad pins 29 to 32 are isolated | **[src: `pinout.csv` in each review bundle]** |
| Finger pads, sense tail (8 pin) | Pins 1 to 8 carry lengthwise lines 8 down to 1 (line 1 is the one farthest from the tail) | **[src: `pinout.csv`, rebuilt 2026-11-23]** |
| Thumb | Own design (`thumb.json`, since 2026-11-24), same matrix as the long finger pad: same pinout as the finger rows above. The firmware tables come out identical to the long finger pad's **[calc: generated `board_map.h`]** | **[src: `pinout.csv`]** |
| Palm, drive tail (32 pin) | **Not in line order.** Pins 1 to 13 carry lines 1, 3, 5 … 25 and pins 14 to 25 carry lines 24, 22 … 2 (line 1 is at the end away from the tail). Pins 26 to 32 isolated. Firmware needs a lookup table | **[src: `pinout.csv`]** |
| Palm, sense tail (16 pin) | Pin k carries line k | **[src: `pinout.csv`]** |
| Which end is pin 1 once the pad is turned over and cabled | Not traced | open, step A5 |
| Same pinout as the stock pad? | **Not the same tail on the sense side.** The stock pad's sense tail is 12 pin, 6.5 mm wide; the palm's is 16 pin, 8.5 mm, and the digits' are 8 pin, 4.5 mm **[src: stock top-FPC Gerber outline, measured 2026-11-23]**. In a 16 pin connector the stock tail can sit against either side wall, so which 12 inputs it reaches is not fixed by the parts. Drive tails are both 32 pin, 16.5 mm. Pin order against the stock Gerbers still not traced | open |
| Cables on order | 32 pin: B type (contacts on opposite faces), 250 mm, 10 pcs. 16 pin: A type (same face), 150 mm, 10 pcs. Both 0.5 mm, the guide's spec for the stock pad | **ordered [src: [orders.md](orders.md)]** |
| Extenders on order | 2x 32 pin and 2x 16 pin, 0.5 mm. Top- or bottom-contact not known until they arrive | **ordered [src: [orders.md](orders.md)]** |
| Do the hand pads need those cables and extenders? | Not under the 4.12 proposal: their tails plug straight into the board. The cables and extenders serve the stock pad, and the hub option in 4.13 would use the cables | proposed |
| Contact face of each tail at the board, after its folds | Not traced | open, step A5 |
| Gold finger pitch | 0.5 mm, as the original | carried over |

---

## 9. Decision log

Newest first. Each entry: what was decided, what it was traded against, what would change my mind. Rows marked **Proposed** are Claude's recommendations waiting on your yes or no. The rest came out of the design chats. **Nothing here is locked: any row can be reopened.**

| Date | Decision | Chosen over | Reason | Revisit if |
|---|---|---|---|---|
| 2026-11-25 | **User decided:** the pads will be hand-made, not flex circuits | Ordering the flex pads of 4.6 from JLCPCB | Quoted at about US$140 to 176 for one cut-apart sheet of five and about US$450 as separate orders, for one glove **[src and calc: notebook.md]**. The user wants something far cheaper | Hand-made pads fail the test patch (`hardware/diy-pad/`), or a much cheaper flex source turns up |
| 2026-11-25 | **User agreed:** redraw the forearm board now with plain 2.54 mm holes in place of every flat-cable socket (4.17) | Waiting for the test pad before touching the board (the user's own order of work earlier the same day) | The sockets cannot take wires whichever way the pad test goes, and 2.54 mm holes take a soldered wire, a pin header or a ribbon header, so the board does not depend on how the pads end up being wired. Nothing is ordered before the pad works | The chosen wire or header needs another hole size or spacing |
| 2026-11-25 | **Proposed:** seven identical 2 x 20 headers, sense pins at the two ends, the same headers for both hands; the palm on J6 plus J7's sense pins | Keeping 4.16's socket positions; separate drive and sense connectors; a wider palm header (2 x 24 does not fit across the board) | With wires the tail lines no longer fix anything. Identical pin order turns the drive bus into straight tracks with no vias, and 40 pins is a standard ribbon size | The palm's two headers prove awkward; a pad needs more than 8 sense lines |
| 2026-11-25 | **Proposed:** every surface-mount part on the underside; drivers behind J7 feeding the bus through J7's holes; muxes beside the module; pulldowns next to their header pins | Parts on both faces as in 4.16 | One face for the fab to assemble; no vias on the drive lines; inner layers left as planes. Costs sense tracks up to 118.8 mm and a board 13.9 mm longer | Crosstalk on the sense lines, once measured; the pulldowns prove too close (1.03 mm) to hand-soldered pins |
| 2026-11-24 | **User agreed:** via holes 0.3 mm in the same 0.5 mm via (was 0.2 mm), and JLCPCB as the board fab | 0.2 mm holes, chosen from PCBWay's table | At JLCPCB 5 bare boards are US$29.10 with 0.3 mm holes and US$66.89 with 0.2 mm **[src: quote calculator, 2026-11-24]**. No copper moves; the board was rebuilt and every check passes | The copper ring round each hole drops from 0.15 to 0.1 mm. JLCPCB lists that as standard; it is outside PCBWay's standard table, so a PCBWay order would need the holes put back. The rule check's ring limit was lowered to 0.1 mm to match |
| 2026-11-24 | **User's request:** M3 screws for the bracelet. Board holes 3.2 mm, wrist-end holes moved 0.2 mm toward the corners, posts 6.5 mm across with 3.4 mm through holes and nut pockets under the tray | M2.5 (2.7 mm holes), drawn first | The user asked for M3. It fits: the board rebuilt with the larger holes passes the same checks **[src: `hardware/forearm-board/fab/`]** | The guide bar's feet keep only 0.6 to 0.7 mm of plastic round the screw: if they crack |
| 2026-11-24 | **Proposed:** a 3D-printed bracelet (`hardware/bracelet/`): tray, four strap lugs for two 20 mm straps, a tail guide bar, M3 screws. Foam or fabric under the tray | A curved underside (needs an arm measurement and print supports); the board held with no holder | The board needs something that keeps it still and keeps the tails flat at the wrist end. A flat first shape is cheap to print and try. Modelling it also found two faults in the board and the first bar (below) | Straps do not hold it still when the wrist bends, 4 mm under the board is too little, or it is not comfortable |
| 2026-11-24 | **Proposed:** mounting holes in the four corners of the forearm board | A hole on the centre line at the wrist end (first draft) | The palm tail runs down the centre line on both faces, so a hole or post there would be under it. Found by modelling the bracelet, not by the board's own checks | The board outline changes |
| 2026-11-24 | **Proposed:** the thumb sockets are fed on the two inner layers, up the left side under the ends of the finger sockets | A 32 trace ribbon on the top face from the first finger row (4.15 style) | The ribbon would not clear the mounting pads and other sockets. Inner layers are free where there are no vias, and under the socket ends there are only surface pads. It routed first time | Inner-layer lanes show up as noise, or the planes are cut too much |
| 2026-11-24 | **Proposed:** one palm socket pair, so one stock pad at a time | Two palm socket pairs as on the hand board (two stock pads) | The new palm fold puts the palm tail on the centre line for both hands, so one socket serves both. Costs: the board reads one SO-101 stock pad, not two | Two stock pads on one USB port matter: then use the hand board or a second forearm board |
| 2026-11-24 | **Proposed:** finger tails 290 / 300 mm, palm 280 / 290, and thumb back as its own design (`thumb.json`, same 8 x 32 matrix, tails 200 / 210). The generator's 200 mm tail cap lifted (`TAIL_CAP_MM` 320) | The 200 mm cap with 150 mm tails; the thumb wearing the long finger pad file (decision of 2026-11-23, whose placement on the thumb is unchanged) | Tails cross the wrist: the model needs 202 to 258 mm for the fingers, about 175 for the thumb and about 233 for the palm **[calc]**. A separate file lets the thumb's tail be shorter. All six pads pass the generator's own checks; the fab's outline limit is reported as 234 x 490 mm | A fab refuses or prices tails this long, or the arm measurement shows less length is needed |
| 2026-11-24 | **Proposed:** sockets in rows down the arm, one behind the other, with each tail lying over the sockets in front of its own; finger rows shared by both hands | Sockets side by side (a fan) | A flat tail cannot bend edgewise, and the four finger lines converge to within 20.6 mm at the first row, so the tails overlap (37 mm for four tails that need 66 side by side) **[calc]**. The worst row sideways miss for the other hand is 1.2 mm | Tails cannot be plugged in by hand in that order, or a tail lying on a socket latch matters |
| 2026-11-24 | **User's decision:** mount the board on the forearm just below the wrist, held by a printed bracelet with straps; 7 socket pairs, 4 muxes, one PCB for both arms, one new fold in the palm tail, tails about 290 / 300 mm. `hardware/forearm-board/` replaces the hand board as the direction (the hand board stays) | The board on the back of the hand (4.15): "might be unstable" there | Removes the knuckle pockets, the chips on the top face and a mux, and 16 pulldowns. Costs: one stock pad at a time, tails twice as long, seven stacked tails, wrist slack not designed | A real arm shows the tails cannot be plugged in or managed, the straps are unstable, or two stock pads at once are needed |
| 2026-11-24 | **User's decision:** ignore all other designs. The bench reader board is dropped; the SO-101 stock pad is to be read by the glove board | Building the bench board for the SO-101 job (decided 2026-11-23) | One board to draw, check and order. The glove board's palm port is the stock reader's pair of sizes | The glove board slips and the SO-101 job cannot wait |
| 2026-11-24 | **Proposed:** the stock pad plugs into the palm's 32 + 16 pin sockets; two stock pads means two boards | A second 16 pin socket on the glove board | No room was looked for; boards come several to an order | Two pads on one USB port matter |
| 2026-11-24 | **Proposed:** which pad contact meets which drive line or mux channel is assigned for routing and read back into `pinmap.json` | Contact n = line n, as on the stock and bench boards | Six sockets facing three ways cannot share 32 lines in fixed order without crossing. Firmware pays one table lookup | The table proves error-prone in bring-up |
| 2026-11-24 | **Proposed:** one set of four drivers; drive lines cross between sockets on the two inner layers | Three sets of drivers (considered, more parts); a bus on an outer layer (no room) | Fewest parts, firmware unchanged in principle | The cut planes show up as noise, or droop needs more drive (section 5) |
| 2026-11-24 | **Proposed:** all sockets from the THD0515 series, 8 and 16 pin land patterns from the series drawing | TXGA 16 pin as on the original; an unchosen 8 pin | One drawing, one height (1.5 mm), and the 8 pin part has an LCSC number. The TXGA part's C-number in the repo turned out to be another maker's part | A THD part is out of stock or its drawing does not match the part in hand |
| 2026-11-24 | **Proposed:** TSSOP chips and 0402 passives on the underside | SOIC chips and 0603 as on the bench board | The underside has to stay lower than the 1.5 mm sockets, and the area is not there for the larger parts | The board is to be hand-assembled, or pulldowns must be fitted after the Velostat measurement |
| 2026-11-24 | **Proposed:** sense sockets under or just behind their drive sockets; palm drive socket 1.5 mm toward the thumb, little-finger drive socket 0.6 mm toward the knuckle | Sense sockets 10 mm further along the tail (glove model) | Room for the lines leaving each sense socket. Each sense tail keeps 6 to 11 mm more slack than its drive tail **[calc]** | The paper try-on shows the extra sense slack bunching under the board |
| 2026-11-24 | **User's decision:** one board design that is worn on either hand | A mirrored second board (two designs, two orders); a bench board with cables to both hands (24 flat cables) | One design to draw, check, order and keep spares of | The fit compromise (shared finger slots, pockets) fails on a real hand |
| 2026-11-24 | **User's decision:** fit is checked in simulation, not by paper try-on | Printing the 1:1 sheets first | The user has no time for try-ons. The simulation's limits are stated instead | Before any order: a real hand has to be involved at some point |
| 2026-11-24 | **Proposed:** mirror pairs for thumb and palm sockets; four finger slots shared in opposite order | Six sockets in compromise positions | A flat tail cannot bend sideways, so thumb and palm sockets must be where each hand's tail arrives. Finger tails arrive on four lines that are within 1 mm and 1 degree of mirror symmetry **[calc]** | A hand is less symmetric than the model's mirror |
| 2026-11-24 | **Proposed:** two knuckle pockets in a rectangular outline | The right-hand board's corner cut on both sides (the palm sockets sit on those corners); no relief at all | Keeps the board 5.4 mm from either hand's little-finger knuckle | The pocket presses on the knuckle from the sides |
| 2026-11-24 | **Proposed:** a fifth mux (E, on PB14) and mux D on PB15 | The two palm sockets sharing mux A over 16 lines across the board | Makes the two side clusters independent, so one is routed and the other is its mirror image. Also lets one board read two stock pads | The ADC pin table (one source) is wrong for PB14 or PB15 |
| 2026-11-24 | **Proposed:** thumb sockets fed by lanes along the board edges on both outer faces | Top-face ribbons from the finger sockets (4.14) | A ribbon leaves no room for vias beneath it; the edge strips had no other use | The outer-face lanes pick up or radiate noise next to the sense tails |
| 2026-11-24 | **Proposed:** palm muxes and their pulldowns on the top face, drawn as fixed geometry | On the underside, routed by the grid router | The underside of that corner holds the palm sense socket, S2's parts and the pocket. The router cannot pass a row of vias 1 mm apart | Top-side parts under a finger tail prove a problem, or two-sided assembly costs too much |
| 2026-11-23 | **User's decision:** build the bench reader board (`hardware/rev1-reader/`) after all, to read two stock FlexiTac pads on an SO-101 gripper with the STM32, using `firmware/flexitac_compat/`. This reverses the "not ordered" half of decision 6 for this one use; the glove still gets its own board | Two stock FlexiTac reading boards with two Arduino Nanos (proven, firmware exists); or two stock boards jumper-wired to the STM32 | The user wants their own board and the STM32 they already bought. The bench board was designed to read two stock pads at once, and it gives the circuit a real test before the glove board is drawn, which decision 6 had given up | Its footprints fail the fit checks when the STM32 board arrives, or the PCBWay quote is far above the stock boards |
| 2026-11-23 | **User's decision:** the thumb wears a long finger pad, so its tail wraps round the thumb between its two joints. The separate thumb design is deleted: three designs, 1,648 taxels | A base tail (as drawn since v0.8); and a 29-line pad with a side tail, tried first the same evening, whose tail lay across the thumb's joint | The user wants the thumb to work like the fingers, with the tail on the segment between the joints. The long pad's tail lands there (26 to 42.5 mm from the tip, joints at about 26 and 57 mm) **[calc from est]**. One design fewer to order | The pad's extra length on the ball of the thumb gets in the way, or the tail still catches the joint |
| 2026-11-23 | **From the user's own try-on:** the palm pad goes on turned a quarter turn (long side parallel to the knuckles), so its tail points at the thumb and passes through the gap between thumb and index finger with no fold. The pad design is unchanged. Its stack order is put back to the original, undoing the row below for the palm only | Tail at the wrist with one fold (as assumed until now); and a redrawn 20 x 16 pad with a side tail, which was built and then withdrawn the same evening when the user pointed out the existing pad already worked | The wrist route puts a 16.5 mm strip across the wrist crease. The user had already taped the existing pad the other way and it fitted. A try-on beats a redesign | The turned pad curls over the sides of the palm in use, or lifts when the hand closes |
| 2026-11-23 | **Agreed by the user:** thumb and palm pads rebuilt with the drive FPC as the bottom sheet of the stack (`role_mapping` top = columns, bottom = rows; tail lengths swapped), matching the finger pads | Leaving the files alone and mounting those two pads the other way up on the glove | A design review found finger and thumb/palm drive tails reaching the board with contacts facing opposite ways, so one face of the board could not take all six drive sockets. The swap costs nothing: same outlines, same pin order, same checks [src: rebuild] | The fold trace shows the thumb or palm tail needs the opposite face anyway (their routes have a different number of folds) |
| 2026-11-23 | **Agreed by the user** (after asking what a bench board is and whether its cables would limit the hand): go with the glove board, row below. Digit sense tails set to 8 pin in `finger_long.json`, `finger_short.json` and `thumb.json` and rebuilt: all pass the generator's checks, tails 4.5 mm wide, pin order unchanged | Bench board first | The bench board keeps the hand within about 15 cm of the desk and reads two pads, so it cannot show how the glove behaves in a grasp, which is what the user wants to learn. One board order, not two | The circuit turns out to need a respin that a bench board would have caught cheaply |
| 2026-11-23 | **Proposed, agreed the same day (row above), and it replaces the row below:** draw one board for the glove and skip the six-connector board. One 16 pin palm socket and five 8 pin digit sockets routed to the four muxes, six 32 pin drive sockets in parallel, and 8 pin sense tails on the digits | Ordering the generated board first as a bench board | Nothing is built yet, so the board can be drawn to fit the pads. Every finger keeps its own pad and no mux channel the hand needs is wasted | The fold test shows the tails cannot reach one board, or a one-piece sheet is chosen |
| 2026-11-23 | **Proposed:** order the generated reader board as a bench board, and decide the glove connection (glove board, hub, or one-piece sheet) after the six pads have been tried | Redoing the board now for twelve connectors | The board's circuit is right and it is needed to read a stock pad and the first hand pad. Connector positions for a glove board depend on the fold test, and a one-piece sheet would not need them | The fold test settles the tail routes early, or a one-piece sheet is chosen first |
| 2026-11-22 | Reader board generated by script: WeAct STM32G431CBU6 mini socket, no USB-C on the board, hand assembly, PCBWay (from `hardware/rev1-reader/README.md`, made in a separate session) | A USB-C on the reader board, fab-placed sockets, JLCPCB | The WeAct board's own USB-C reaches the MCU, and hand assembly needs no assembly order | A footprint fails the 1:1 print check |
| 2026-11-23 | **Proposed:** tails 100 to 160 mm long, plugged straight into a board on the back of the hand, with one 45° fold where a tail has to turn | 25 to 40 mm tails with an extender and FFC cable each | The short finger tails ended past the back of the finger, pointed round it, and needed two extender boards on one finger segment. The generator's surface template makes tails up to 200 mm and all four designs pass DRC [src: generator] | The fold cracks, the board does not fit on the back of the hand, or the long FPCs cost too much |
| 2026-11-23 | **Proposed:** pads resized to the user's hand (close to male means), replacing the male/female midpoint sizing: palm 25 x 16 at 4 x 4.5 mm (a 5 mm wide-pitch version curled over the palm edges on paper), finger pads 32 and 28 lines with 5 mm curled over the fingertip, thumb 29 lines with its tail at the base | Keeping the midpoint sizing | The user's paper try-on found the palm short of the knuckles and the thumb pad too short, and asked about covering the fingertip ends. Hand size estimated from photos to about 5 mm [est] | Ruler measurements disagree with the photos, or the second try-on shows the palm pad lifting at the finger crease |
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
5. **Know what cost scales with.** Readout cost follows lines (88), not taxels (1,648), and unit cost follows MCU count. (4.11)
6. **Stage the risk, but only where it buys something.** Rev 1 keeps a known-good MCU and a known-good pad. The stock board build was dropped because it tested nothing the new board would not. (8)
11. **Fix the interface first.** Pads and board only meet at the connectors, so agreeing that table lets them be designed in parallel. (8.2)
7. **Pair every fix with a test that could fail.** Each layer has an "evaluate" line. (4)
8. **Measure before choosing.** The pulldown value and the droop fix both wait on bench numbers. (7)
9. **Make errors cancel by construction.** Dividers and ADC reference on one rail, so supply drift drops out. (4.7)
10. **Defer the expensive fix until data asks for it.** 56 op-amp channels wait on a crosstalk measurement. (8)
12. **Run the tool before trusting the sketch.** The draft finger pad (8 x 30, tail at the base) looked fine as a grid. The generator showed 7 mm of traces beside a 16 mm field and ten tails landing on the palm pad. Routing, not taxel count, set the layout. (4.6)
15. **Check the fit in every dimension the part has.** Length and width said the thumb could share the little finger's pad. The tail position said no: it landed on the joint. (4.6)
19. **Two halves designed apart need a joint review.** The board and the pads were each checked on their own and each passed. Put side by side, the board had six sockets for twelve tails. (4.13)
17. **Trace the whole path before ordering any part of it.** The pads looked finished. Following one finger tail to its connector showed it ended on the wrong side of the finger, pointing the wrong way. The interface is part of the part. (4.12)
18. **Read the tool's limits, not the first error.** The 80 mm tail limit shaped two days of design. It belongs to one template; the other allows 200 mm. (4.12)
16. **When a fix has a bad side effect, change the constraint, not the size.** Shortening the thumb pad moved its tail off the joint and left the thumb a third bare. Moving the tail to the base removed the conflict. (4.6)
13. **Standardise the interface, then spend the waste on purpose.** Every pad uses the stock reader's 32 + 16 pin connector pair. That left 8 dead contacts on each finger sense tail, and bought one connector type, one cable type, and a board that tests any pad on any port. Reversed for the digits once the board was redrawn for the glove: there the dead contacts cost mux channels and board edge, and the standard bought nothing. A standard is worth its waste only while something uses it. (4.6, 8.3)
14. **A table is a starting point, a try-on is the answer.** The first pads were sized to the midpoint of published male and female means. One paper print on the real hand showed the palm and thumb too small in ten minutes, before any money was spent. (4.6)
20. **Once a part is bought, write it back into the design.** The dev board was ordered while its decision was still open, because it was cheap and two weeks away. The doc kept saying "either board" until the order was read back in and the decision closed. (7, decision 5)
21. **A tool's pass is only as wide as the tool's rules.** All four pads pass the generator's DRC, and the same generator's order notes say their coverlay openings are up to five times the fab's guidance. "Passes" has to name whose check it was. (4.6)

22. **Question the constraint nobody chose.** "Contact n is line n" came with the stock board and was never a requirement. Dropping it turned an unroutable board into a routable one, for the price of a lookup table. (4.14)
23. **A check is only independent if it could disagree.** The connection audit read pad numbers from footprints that the same script had drawn, so a mirrored chip would have passed. Comparing against the CAD library's own footprint closed that. (4.14)
24. **Routed is not finished.** The board passes its rule check with 76 vias on analog lines and planes cut in two. A tool's "done" says the rules are met, not that the design is good. (4.14)
---
25. **A symmetric problem should be solved once.** The left and right sides of the two-handed board want the same wiring. Routing the left and laying its mirror image at the same moment, with every step checked on both sides, made the second side free and guaranteed. It only worked after the two sides were made electrically independent (the fifth mux): symmetry had to be designed in before it could be used. (4.15)
26. **When a search keeps failing in one place, draw that place.** The grid router failed for hours in the palm corners and succeeded in seconds everywhere else. The corner was regular (16 lines, two rows of pins, a column of vias), so it was drawn as fixed geometry in an afternoon. The first board's drive joins went the same way. Search suits irregular problems; regular ones want construction. (4.15)
27. **Run the independent checker early, not at the end.** The planner's own checks reported success while KiCad's rule check found six structural faults in one pass: vias under copper on another layer, lanes clipping the outline, a chip on a row of vias. Each had cost routing time on a layout that was already wrong. (4.15, HANDOFF)
28. **A pass against your own previous worst is not a pass against the world.** The two-hand fit limits are the right-hand board's worst figures. They say the new board is no worse by those measures, and say nothing about whether either board fits a hand; and the new board is worse in ways the limits do not measure (the pocket, parts under a tail). (4.15)

29. **A physical constraint can decide the layout before any routing.** A flat tail cannot bend edgewise, so the tails' lines across the wrist fixed where sockets could go: the finger lines converge to within a socket width, so the sockets stand in rows down the arm with the tails stacked, rather than side by side. (4.16)
30. **When a route will not fit, look for the free resource before adding area.** The thumb sockets could not be fed by a ribbon on the top face. The two inner layers under the ends of the finger sockets were free, because there are no holes there, and it worked first time. (4.16)
31. **Check ordering before adding capacity.** Sense lines that would not route were assigned to their pulldowns in mirrored order and had to cross. Reversing the order fixed it, with no extra space. (4.16)
32. **Copy what works instead of tuning what does not.** The right side routed badly while the left routed cleanly. Laying the left's arrangement in mirror image beat tuning the right. (4.16)
33. **Design the thing that holds it.** Modelling the bracelet found a mounting hole sitting under the palm tail and a guide bar that would have sat on the thumb sockets' corners. The board's own checks could not see either. (4.16)
34. **State the cost of a move honestly.** The forearm board gives up reading two stock pads, doubles the tail length, stacks seven tails and leaves wrist slack undesigned. Each is written down next to the gain. (4.16)
35. **Price the design at the fab before calling it finished.** The 0.2 mm via holes were free at one fab and more than doubled the bare-board price at the one the user chose. Ten minutes in the quote calculator found it; the fix moved no copper.
36. **When a constraint goes away, take out what it caused.** The rows of sockets, their angles and the thumb's mirror pair all came from one fact: a flat tail cannot bend edgewise. Wires can. Redrawing from the circuit gave seven identical headers; swapping sockets for holes in place would have kept a layout whose reason was gone. (4.17)
37. **A hole through the board is already a connection between its faces.** The drive bus touches seven headers and four chips with no vias, because every header pin is a through-hole and the chips reach the bus at the last header's pins. (4.17)
38. **When a choice is still open, pick the part that does not depend on it.** How the pads will be wired is not known. 2.54 mm holes take a wire, a pin header or a ribbon plug, so the board could be drawn before the pad was tested. (4.17)

## 11. Changelog

- **v0.26, 2026-11-25:** the pads will be hand-made, not flex (user's decision; quotes in [notebook.md](notebook.md)), and the forearm board is redrawn for hand-wired pads (new section 4.17, `hardware/forearm-board-wired/`; user agreed to 2.54 mm holes). Seven identical 2 x 20 headers, all small parts on the underside, 60 x 126.4 mm. The flat-cable board of 4.16 and its bracelet are superseded and kept. Firmware tables re-pointed. Four decision-log rows, principles 36 to 38. Sections 4.6, 4.12 and 8.3 are not rewritten: they describe the flex pads and their tails.
- **v0.25, 2026-11-24:** via holes 0.3 mm (was 0.2) after a JLCPCB price check; JLCPCB is the user's fab for the board. Principle 35.
- **v0.24, 2026-11-24:** mounting screws changed from M2.5 self-tapping to M3 machine screws with nuts, from the kit the user picked (board holes 3.2 mm, clearance holes through the posts, nut pockets under the tray). Decision log row added.
- **v0.23, 2026-11-24:** the board moves to the forearm (new section 4.16, `hardware/forearm-board/`, `hardware/bracelet/`; user's decision). 7 socket pairs, 4 muxes, one PCB for both arms, rows of sockets down the arm. 4.15 marked superseded and kept. Pads: tails lengthened (fingers 290 / 300, palm 280 / 290), thumb back as its own design (200 / 210), generator tail cap lifted; four designs, 1,648 taxels unchanged; palm gets one new fold and now mounts like the finger pads. 4.6, 4.12, section 7 and 8.3 updated; Velostat test procedure linked ([velostat-test.md](velostat-test.md)); firmware re-pointed. Seven decision-log rows, principles 29 to 34.
- **v0.22, 2026-11-24:** firmware rewritten for the two-handed glove board (`firmware/flexitac_compat/`): one table-driven scan loop for a glove on either hand and for one or two stock pads, with its tables generated from `pinmap.json`. Checked in simulation; compiles for the STM32 (core 3.1.0); not run on hardware. No hardware change.
- **v0.21, 2026-11-24:** one glove board for both hands (new section 4.15, `hardware/glove-board/`; user's decision). Mirror socket pairs for thumb and palm, shared finger slots, knuckle pockets, a fifth mux, palm muxes on the top face, thumb lines along the board edges. Fit checked in simulation for both hands (user's decision: no paper try-on). Rule check clean, audits pass; not ready to order. 4.14's right-hand board superseded and kept in `hardware/glove-board-right/`. Seven decision-log rows, principles 25 to 28.
- **v0.20, 2026-11-24:** the glove board is drawn (new section 4.14, `hardware/glove-board/`): Proposed, rule check clean, audits pass on the files, not ready to order. User's decision: ignore all other designs, so the bench board is dropped (reverses v0.18). Seven decision-log rows, three principles. Contact order is now a lookup table; sockets are all THD0515; underside parts are TSSOP and 0402.
- **v0.19, 2026-11-23:** final review, no design change. Status line corrected: it still said the bench board will not be ordered, which v0.18 reversed for the SO-101 job. Findings and proposals are in [HANDOFF.md](HANDOFF.md) ("Final review").
- **v0.18, 2026-11-23:** the bench reader board will be built after all, for two stock pads on an SO-101 gripper (user's decision; decision log). Firmware for it in `firmware/flexitac_compat/`, untested on hardware.
- **v0.17, 2026-11-23:** the thumb wears a long finger pad, so its tail sits between the thumb's two joints (user's decision). `thumb.json` deleted: three designs, four long pads per hand, 1,624 → 1,648 taxels. Decision 7 closed.
- **v0.16, 2026-11-23:** thumb pad briefly redrawn as a 29-line pad with a side tail (superseded by v0.17 the same evening: its tail lay across the thumb's joint). No design uses `role_mapping` any more.
- **v0.15, 2026-11-23:** palm route changed to the user's: the existing palm pad turned a quarter turn, tail through the gap between thumb and index finger, no fold. Pad design unchanged; its stack order put back to the original (the v0.14 swap now applies to the thumb only). 4.6, 4.12 and the decision log updated. Hand measured by camera and the tails and board worked through a model (`hardware/glove-model/`); results are in [HANDOFF.md](HANDOFF.md) as estimates.
- **v0.14, 2026-11-23:** design review of the board and pads. Thumb and palm pads rebuilt with drive on the bottom sheet, so all six pads have the same stack order (4.12, decision log); pin order and outlines unchanged. Other review findings are in [HANDOFF.md](HANDOFF.md) as proposals: socket row width, thin fan-out traces on the finger side strip, FPC thickness, tail length margin.
- **v0.13, 2026-11-23:** **decision 6 agreed: one glove board, bench board not ordered.** Digit sense tails changed from 16 pin to 8 pin in the three design files and rebuilt. 4.6, 4.12, 4.13, 7, 8.1 and 8.3 updated. New open item: the 8 pin connector part is not chosen. 4.3 and decision 2 reworded: the Velostat measurement does not gate the board order, with two exceptions.
- **v0.12, 2026-11-23:** review pass, no design change. Board and pads regenerated from their scripts and found identical to the committed files; doc numbers checked against `summary.json`, `pinout.csv`, `netlist.json` and `bom.csv`. Fixed: decision 6 and 8.1 still recommended ordering the bench board after the later proposal replaced that; 8.3 pad-port row; FPC length range (172 to 235 mm). Added: the board's 1-based `DRV` net names (4.5), the stock pad's 12 pin sense tail (4.6, 8.3), the fab's coverlay-opening flags (4.6). Closed the VDDA / VREF+ open point in 4.7 from WeAct's schematic.
- **v0.11, 2026-11-23:** handoff version. Merged the reader-board session's own doc write-up (pin assignments in 4.4 and 4.5, VDDA note in 4.7, board rows in 8.3) with this doc's 4.12 and 4.13. Added [HANDOFF.md](HANDOFF.md). Logged the latest proposal: one glove board with a 16 pin palm socket, five 8 pin digit sockets and six drive sockets, and 8 pin sense tails on the digits. Section 4.7 also lists what the generated board carries for decoupling and marks VDDA filtering and the ADC reference rail as open.
- **v0.10, 2026-11-23:** the generated reader board (`hardware/rev1-reader/`) is merged in and reviewed (new section 4.13). Merged with v0.7's order-tracking changes; decision 9's pin map comes from this board. It has six connectors where the hand needs twelve, so decision 6 is open again with three options, including a one-piece hand sheet. USB-C, socket assembly and fab updated to match the board.
- **v0.9, 2026-11-23:** wiring worked out (new section 4.12). The short tails with extenders did not work on a finger. All tails are now 100 to 160 mm and plug straight into a board on the back of the hand. Palm narrowed back to 4.5 mm pitch across after it curled over the palm edges on paper.
- **v0.8, 2026-11-23:** pads resized after the user's paper try-on and photos. Sizing basis moves from the male/female midpoint to male means. Palm 22 x 16 → 25 x 16, reaching the knuckles (5 mm across was tried and was too wide, so it stays at 4.5 mm). Finger pads 10 mm longer to curl over the fingertip (32 and 28 lines). Thumb 18 → 29 lines with the tail at its base. 1,360 → 1,648 taxels, all 32 drive lines now used. Print sheets are A4 PDFs.
- **v0.8 (reader-board session, merged in at v0.11), 2026-11-23:** the generated rev 1 board (`hardware/rev1-reader/`) written in. 64 wired sense inputs and 64 pulldowns on the board (the hand still uses 56). Pin assignments, drive-line names and bit order added to 4.4 and 4.5. No USB-C on the reader board. Bare board from PCBWay, hand assembly, which supersedes the fab-placed sockets. No KiCad schematic, the board is script-generated. **Decision 6 reopened:** the board's 2 drive + 4 sense connectors do not match the six ports the pads were drawn for. VDDA filtering marked open. Steps B1 to B3 marked done or generated. Principle 17 added.
- **v0.7, 2026-11-23:** brought into line with what has been ordered ([orders.md](orders.md)). Decision 5 closed: WeAct STM32G431CBU6 core board. Decision 9 now points at the pin map drawn for that board (proposed). USB wiring of the dev board recorded as checked on paper (4.8). Interface contract lists the cables and extenders on order. Socket pin count 40 → 48 in the assembly-cost row. Principle 20 added (numbered 16 when written).
- **v0.6, 2026-11-22:** hand FPCs designed for a standard hand on the user's glove: four pad designs (long finger, short finger, thumb, palm), 1,360 taxels, 32 drive x 56 sense. Section 4.6 rewritten, sense-line count 62 → 56 throughout, decisions 6 to 8 and the interface contract filled in as proposals, steps A1 to A3 done. Design files and build script in `hardware/fpc/`.
- **v0.5, 2026-11-22:** the fab places the dev-board pin sockets (decision log).
- **v0.4, 2026-11-19:** added [kicad-pcb-guide.md](kicad-pcb-guide.md). Four proposals from it logged in section 9: 4-layer board, OE pull-up, DNP filter footprints, draft sense-line mapping. No agreed decision changed.
- **v0.3, 2026-11-19:** stock board build dropped. Rev 1 reads stock pads as its first test article. Added design steps and an interface contract (section 8).
- **v0.2, 2026-11-19:** frame-rate target agreed at 100 Hz. Open decision 1 closed.
- **v0.1, 2026-11-19:** first draft from the design chats, checked against the paper, both reading-board schematics, BOMs and firmware.
