# Velostat test: choosing the pulldown value

A step-by-step procedure for the owner. No hardware background needed.
Every number is tagged **[src]** (read from a file or datasheet), **[calc]** (arithmetic from tagged inputs), **[est]** (an estimate, not checked) or **[bench]** (measured by you, with this procedure). Nothing in this file is a measured result. Steps and choices marked **Proposed** are suggestions until you agree.

Sources: [hardware-design.md](hardware-design.md) 4.3, 4.6, 5 and open decision 2; [reference-notes.md](reference-notes.md); [parts-list.md](parts-list.md); [orders.md](orders.md); `hardware/fpc/designs/*.json`.

## 1. What you are measuring, and why

**The thing.** Velostat is a sheet that conducts a little. Squeeze it and it conducts more. Each taxel (one sensing spot) is a patch of Velostat between a top copper electrode and a bottom copper electrode. The resistance through that patch is what the glove reads. The original FlexiTac builds its pad as FPC, Velostat, FPC, sealed in laminating sheets **[src: reference-notes.md section 1, paper §2.1]**.

**Why it sets the pulldown.** The board reads voltage, not resistance. The taxel and a pulldown resistor form a voltage divider. Picture two resistors in a row between 3.3 V and ground. The voltage at the middle is the share of 3.3 V that falls across the bottom one:

`V = Vdd x R_pd / (R_pd + R_taxel)` **[src: hardware-design.md 4.3]**

- Taxel resistance very high (nothing pressed): V is near 0.
- Taxel resistance very low (pressed hard): V is near Vdd.
- R_pd decides where in between the reading lands.

Vdd is 3.3 V, the same rail as the ADC reference **[src: hardware-design.md 4.7, section 3 diagram]**. The ADC reads 0 to 3.3 V. If R_pd is far too small, light presses give almost 0 V and are lost. If it is far too large, firm presses all give almost 3.3 V and saturate. The design doc says R_pd should sit near the middle of the taxel's working resistance range **[src: 4.3]**. This test finds that range.

**What the files say is unknown.** The original FlexiTac uses a 10k pulldown **[src: reference-notes.md section 2; the two schematics draw 20k but both BOMs list 10k]**. Nobody has published Velostat taxel resistance at rest or under load **[src: reference-notes.md section 9]**. So 10k is a borrowed placeholder, not a measured choice.

## 2. What you need

Only items the repo shows as owned or ordered:

| Item | Status | Source |
|---|---|---|
| Velostat sheet, 2 | ordered from Abra, waiting to ship. Order details not recorded | orders.md, parts-list.md row 2 |
| Copper foil tape, 20 mm wide, double-sided conductive | ordered on AliExpress, due Dec 3 | orders.md line for 8215915628138917 |
| Self-adhesive laminating sheets, A6 | ordered, due Dec 4 | orders.md |
| AstroAI 2000-count multimeter | owned, delivered 2026-11-01 | orders.md |
| Banana to alligator test leads | in the Abra order (cart seen 2026-11-22, order contents not recorded) | parts-list.md, orders.md |
| Gram scale | the parts list says you own one (v0.6 changelog, row 11). orders.md does not list it | parts-list.md |

**Not in any file, so you need something else (all Proposed, all [est]):**

- **Known weights.** Use the kitchen scale: weigh anything on it and write the grams down. A coin, a full water bottle, a jar. You do not need to know the weight in advance. You weigh it.
- **Scissors or a craft knife and a ruler**, for cutting tape and Velostat. Measure sizes with the ruler, to the nearest 0.5 mm.
- **Something flat and rigid**, such as a hardcover book or a cutting board, so loads spread evenly.

Check on arrival: the copper tape's adhesive must conduct through two overlapped strips (the order notes this check) and the Velostat thickness (Abra's page says 8 mil, Adafruit's says 4 mil; measure it) **[src: orders.md]**.

## 3. Build the test cell

The cell is two copper electrodes with a square of Velostat between them. The overlap of the two electrodes is the active area.

1. Cut two strips of copper tape, each about 8 to 10 mm wide and 60 mm long. Leave a free end of 15 mm or more on each for the clip.
2. Cut a Velostat square about 20 x 20 mm. Handle it by the edges. Keep it flat, do not crease it.
3. Lay strip 1 on the flat board, sticky side up if you are using the double-sided side, or tape it down. Lay the Velostat over its end.
4. Lay strip 2 across strip 1 at a right angle, with the Velostat between them. The square where the two strips cross is the active area.
5. Measure the overlap: width x length, in mm. **Write it down. This is the cell area.**
6. Keep the stack from sliding with a small piece of ordinary tape at the edges, away from the overlap. Laminating it is optional. A laminated cell is closer to the real pad but harder to adjust.
7. Clip the leads to the free ends. The two clips must not touch each other.

**Be honest about the cell size. [est: basic geometry, not measured for Velostat]**
Resistance through a sheet goes roughly inversely with contact area: halve the area and the resistance roughly doubles. The real taxels are tiny **[src: design files]**:

| Pad | Taxel | Pitch (x by y) | Taxel area [calc] |
|---|---|---|---|
| Finger pads (`finger_long.json`, `finger_short.json`, `thumb.json`) | 1.0 x 1.0 mm | 2.5 x 2.0 mm | 1 mm² |
| Palm (`palm.json`) | 2.0 x 2.0 mm | 4.5 x 4.0 mm | 4 mm² |

(Section 4.6 of the design doc describes the same pads. `thumb.json` is present in the folder although open decision 7 says the thumb file was deleted. The values match the finger pads.)

A 5 x 5 mm overlap would be 25 mm², **25 times** a finger taxel and 6.25 times a palm taxel **[calc: 25/1 and 25/4]**. So a cell's resistance will read much lower than a taxel's would. Also, real contact is not ideal: the copper edge, the surface roughness and the pressure all change the result, and none of that scales neatly. Treat the cell as a **range-finder**, not a final answer.

**Proposed:** make the overlap as small as you can cut cleanly, a few mm square, and record its real size. A narrower strip (cut a 20 mm tape lengthways to 3 to 5 mm with a ruler and a sharp blade) gives a smaller overlap. The smaller the cell, the less scaling you need to trust.

**The real answer** comes from a stock FlexiTac pad or the first custom pad on the reader, where a taxel's actual resistance can be read, or measured with the multimeter across one row-column pair **[Proposed]**. The first custom pad is not ordered yet **[src: parts-list.md]**. Treat everything below as the first estimate to choose a starting value, to be confirmed on a real pad.

## 4. Measure

Use the multimeter on a resistance range (the Ω setting). If the meter has several ranges, start with auto range if it has one. If the reading shows "OL" or "1", the resistance is above the range: go to a higher range.

Read the unpressed cell first. Then do the press ladder. The meter reads resistance only when nothing else is connected to the cell.

### 4.1 Unpressed

1. Lay the Velostat and tape cell flat, with nothing on top. Do not lean on it.
2. Clip the leads. Wait. Write down the reading and the time.
3. Read again after 30 seconds, and after 2 minutes. Write all three.

### 4.2 Make known loads

What the Velostat feels is **pressure**, force divided by area, not force alone. To compare with taxels, keep the **pressure** the same, so a bigger cell needs a bigger force.

`pressure = force / area`, and `force (N) = mass (kg) x 9.81` **[calc: standard physics]**

Method **[Proposed, est]**:

1. Set the cell on the scale, with a small rigid flat plate (a coin, a bottle cap, a flat piece of plastic) on top that covers the overlap but nothing else.
2. Zero the scale ("tare") with the cell and plate on it.
3. Press on the plate with a finger, or stack objects on it. Read the scale in grams. That is your load.
4. For repeatable loads, stack objects of known weight (weigh each on the scale first).

Ladder of loads to try **[est: these are just a spread of light to firm, from household items. Choose your own, and weigh each]**:

- **Light**: the weight of the plate alone, or one coin.
- **A few steps** in between: several coins, a small jar.
- **Firm**: a hard finger press that makes the scale read as high as you would press in a grasp, or a full water bottle.

Check that the scale reaches your firmest load. The parts list notes the same check ("check the scale's range covers a firm fingertip press") **[src: parts-list.md row 11]**.

Aim for **at least 6 loads** spaced from lightest to firmest. Write the mass and the cell area for each.

### 4.3 Take the readings

For each load:

1. Put the load on. Start a timer.
2. Read the resistance at **5 seconds**, **30 seconds** and **2 minutes**. Write each, with the time.
3. Remove the load. Wait about 1 minute. Read the unpressed value again, which shows whether the cell has recovered.
4. Repeat each load **3 times**. Do not reuse the exact same spot of the plate each time, to see the spread.

**Expect the reading to drift.** Velostat is commonly reported to creep: the resistance keeps changing for seconds or minutes under a steady load, and it does not return instantly after release **[est: commonly reported, not checked against a source or measured here]**. That is why you note the time. When you pick a value in section 6, use the **5 s reading** for the first touch and the **2 min reading** for a held grasp, and keep both.

Light and firm presses both matter. A glove must read a light brush and a hard grip, so record both ends.

### 4.4 Results table

Fill this in by hand. All cells are blank on purpose. Make one copy per cell you build.

Cell overlap: width ____ mm x length ____ mm = area ____ mm²   Velostat thickness ____ mm   Date ____

| Load | Mass (g) | Force (N) | Pressure (kPa) | R at 5 s (Ω) | R at 30 s (Ω) | R at 2 min (Ω) | Repeat # | Notes |
|---|---|---|---|---|---|---|---|---|
| Unpressed | | | | | | | 1 | |
| Unpressed | | | | | | | 2 | |
| Unpressed | | | | | | | 3 | |
| Load 1 (lightest) | | | | | | | 1 | |
| Load 1 | | | | | | | 2 | |
| Load 1 | | | | | | | 3 | |
| Load 2 | | | | | | | 1 | |
| Load 2 | | | | | | | 2 | |
| Load 2 | | | | | | | 3 | |
| Load 3 | | | | | | | 1 | |
| Load 3 | | | | | | | 2 | |
| Load 3 | | | | | | | 3 | |
| Load 4 | | | | | | | 1 | |
| Load 4 | | | | | | | 2 | |
| Load 4 | | | | | | | 3 | |
| Load 5 | | | | | | | 1 | |
| Load 5 | | | | | | | 2 | |
| Load 5 | | | | | | | 3 | |
| Load 6 (firmest) | | | | | | | 1 | |
| Load 6 | | | | | | | 2 | |
| Load 6 | | | | | | | 3 | |

Force (N) = mass (g) / 1000 x 9.81. Pressure (kPa) = force (N) / area (mm²) x 1000 **[calc]**.

## 5. Check the measurement is sound

- Short the two clips together: the meter should read close to 0. That value, the lead resistance, is subtracted from low readings.
- Press the copper tape against itself with no Velostat: it should read close to 0. If not, the tape contact itself is a problem (the order notes the adhesive conductivity as unchecked).
- Swap the leads: the reading should not change much.
- Hold the cell by the edges and keep your fingers off the Velostat between electrodes, so skin does not add a parallel path **[est]**.

## 6. Turn the numbers into a pulldown value

**Step 1: pick two resistances per cell.** From your table, take R_light (lightest load that gave a clear, repeatable change from unpressed) and R_firm (the firmest load). Use the median of the 3 repeats.

**Step 2: scale to a taxel (starting estimate only).**

`R_taxel = R_cell x (cell area / taxel area)` **[est: assumes R goes as 1/area. Not verified for Velostat, which also depends on pressure and contact]**

- Finger taxel: area 1 mm², so multiply by the cell area in mm².
- Palm taxel: area 4 mm², so multiply by the cell area divided by 4.

**Step 3: compute the divider voltage for each candidate.**

`V = 3.3 x R_pd / (R_pd + R_taxel)` **[src: 4.3, Vdd 3.3 V from 4.7]**

Fill in R_taxel (light) and R_taxel (firm) from step 2, then compute:

| R_pd | V at light press (V) | V at firm press (V) | Spread (firm minus light) | Max current per pressed taxel [calc: 3.3 V / R_pd, upper bound] |
|---|---|---|---|---|
| 4.7k | | | | 0.70 mA |
| 10k | | | | 0.33 mA |
| 22k | | | | 0.15 mA |
| 47k | | | | 0.070 mA |
| 100k | | | | 0.033 mA |

**Step 4: pick the value.** Choose the standard value with the **largest spread**, as long as light stays clear of 0 V by more than the noise and firm stays under 3.3 V. Also avoid values where firm is within a few percent of 3.3 V.

**Geometric-mean rule of thumb [calc].** Let k = the square root of (R_light / R_firm). If R_pd = sqrt(R_light x R_firm), the divider gives V_light = 3.3 / (1 + k) and V_firm = 3.3 x k / (1 + k). These are symmetric about 1.65 V, so neither end is favoured. Example of the rule in symbols only: R_light = 100k and R_firm = 1k gives R_pd = sqrt(100k x 1k) = 10k. (Example numbers are for the arithmetic, not a prediction.) The rule balances the ends on a log scale. It ignores creep and the unpressed state (which reads near 0 V by design). Treat it as a first pick and check the table.

**Limits from other parts of the design:**

- **Lower R_pd draws more current** along the live drive line, which causes droop **[src: section 5]**. The design doc estimates about 25 pressed taxels at about 0.2 mA each through about 70 ohms is about 0.35 V, or about 10% low on that column **[est: section 5]**. The current column in the table above is the most a single taxel could draw, an upper bound **[calc]**. A lower value in the table makes the droop worse and may force a change to droop option B or C, which changes the board **[src: 4.3, section 5]**.
- **Higher R_pd settles slower.** With C assumed 100 pF, 10k is 1 µs and 47k is 4.7 µs, against a 3 µs mux switching time **[est: 4.3, C not read from the datasheet]**. So 100k would be about 10 µs **[calc from that estimate]**. A large value may need a buffer on each mux common, and the generated board has no footprint for it **[src: 4.3]**.
- The palm (4 mm² taxels) and the digits (1 mm²) may want **different** values, and the palm mux has its own 16 resistors, so that is possible **[src: 4.3]**.

## 7. What the result changes

- **The pulldowns.** The glove board has R1 to R80, 0402, 1%, value "TBD [2]", 10k as a placeholder, 32 on the top face (palm) and 48 on the underside **[src: parts-list.md row R1 to R80]**.
- **Before ordering.** If a fab assembles the board, the value must be decided **before the order**, or the resistors left off and fitted by hand later **[src: parts-list.md, same row]**. If the fab fits them and you later want a different value, you would have to replace 80 small parts by hand.
- **Proposed:** unless the test points clearly to something other than 10k, order with the resistors unfitted, or with 10k fitted on the digits only, until a real pad is read on the reader.
- **If the test says very low or very high:** a very low value may change the droop fix (option B or C), and a very high value may need mux buffers. Both change the board itself **[src: 4.3]**. Tell the design side before ordering.
- After the test, record the result in `docs/hardware-design.md` (open decision 2 and a decision-log row) and update `docs/parts-list.md`.

## 8. What this test cannot tell you

- **Real taxel resistance.** A cell several mm across is not a 1 mm taxel. Scaling by area is an estimate **[est]**.
- **Edge effects.** The real electrodes are exposed copper openings with slots and a pad around them **[src: reference-notes.md section 1]**, so the pressure on a taxel is not what a flat plate puts on a cell.
- **Pressure on a finger.** Your plate loads evenly. A fingertip, a glove fabric layer, a laminate and a curved surface do not.
- **Creep and hysteresis** over a session, temperature, humidity and aging. You only see a few minutes **[est]**.
- **Crosstalk and droop** on the real board. Those need the board.
- **Pad-to-pad variation** and variation between the two Velostat sheets, or between your thickness (4 vs 8 mil) and the one in the original pad.
- **Noise.** The multimeter averages. The ADC sees fast noise and settling. A real scan test (the smear test in 4.3) is still needed.
