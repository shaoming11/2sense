# The forearm board, explained from zero

Rewritten 2026-11-26 for the hand-wired forearm board in `hardware/forearm-board-wired/`, for someone who has never designed a circuit board. It is one board, worn on the forearm just below the wrist, that serves either hand. The sensor pads are joined to it by ordinary wires soldered into rows of holes.

The version of this document for the earlier flat-cable board is in git at commit `8b8d7df`.

Everything about the design here is **Proposed**. Nothing is built, measured, ordered or tried on an arm.

Number tags, as in the rest of the repo: **[src]** read from a file or a datasheet drawing, **[calc]** worked out from other numbers, **[est]** a guess, **[bench]** measured. There are no [bench] numbers in this document, because nothing has been measured. Where a source is given as "README" or a bare file name, it is in `hardware/forearm-board-wired/`.

## 0. Read this first: which folder is which

- `hardware/forearm-board-wired/` is **the current board** (drawn 2026-11-25). This document describes it.
- `hardware/diy-pad/` is **the test jig for hand-made pads**: two laser-cut plates for laying wires at the right spacing. Sent for cutting; nothing built yet.
- `hardware/forearm-board/` is **the flat-cable forearm board, superseded 2026-11-25** and kept. It took the flat tails of bought flex-circuit pads in fourteen small sockets. It is still the only forearm board a stock FlexiTac pad can plug into.
- `hardware/bracelet/` is **the printed holder for the flat-cable board**. It does not fit the current board (other size, other hole positions). Never printed.
- `hardware/glove-board/` is **the earlier hand board**, worn on the back of the hand. Complete on paper and kept.
- `hardware/glove-board-right/` is **older still**: a right-hand-only hand board. Superseded.
- `hardware/rev1-reader/` is a **dropped bench board**.

Part 6 has the state in one place. Part 7 says what the change to hand wiring gave up and what comes next.

---

## Part 1. The ideas you need

### 1.1 What the glove measures

Picture a sheet of material that conducts electricity badly when left alone and better when squeezed. Put a metal strip on each side of it. Push a little electricity in through one strip. How much comes out of the other strip tells you how hard the sheet is being squeezed at that spot.

The measure of "how badly something conducts" is called **resistance**. The squeezable sheet in this project is a plastic film called **Velostat**. The "push" of electricity is called **voltage**, measured in volts (V). The amount that actually flows is called **current**. This board works at 3.3 V **[src: `docs/hardware-design.md` section 3]**.

One measuring spot is called a **taxel** (a "tactile pixel"). The glove carries six thin pressure-sensing sheets on its palm side: one on the palm, one on the thumb, one on each of the four fingers. Each sheet is a **sensor pad**. The six have 1,648 taxels between them on each hand **[src: `hardware/forearm-board-wired/fab/board-check-log.txt`, 1,648 on each hand]**.

### 1.2 The grid trick: rows and columns

1,648 spots would need 1,648 pairs of wires if each were wired alone. Instead, the strips are laid as a grid.

- On one side of the Velostat, the strips all run one way. Call them columns.
- On the other side, the strips run across them. Call them rows.
- Wherever a column crosses a row, there is a taxel.

Now switch on **one** column, and look at **each** row in turn. What you see on row 5 can only have come through the taxel where the live column crosses row 5. Then switch on the next column and repeat.

- A column strip, the one the board switches on, is a **drive line**.
- A row strip, the one the board listens to, is a **sense line**.
- Going through all the columns and rows once is a **scan**. The grid itself is a **matrix**.

This board has 32 drive lines. Each sensor pad has 8 sense lines (fingers and thumb) or 16 (palm), 56 in all **[src: `hardware/forearm-board-wired/fab/board-check-log.txt`]**. So 32 drive lines plus 56 sense lines read all 1,648 taxels.

All six sensor pads share the same 32 drive lines. When drive line 7 goes live, column 7 goes live on every sensor pad at once. (Not every pad uses all 32 columns: a long finger pad fills all 32, the little finger's 28, the palm's 25 **[src: `hardware/forearm-board-wired/fab/board-check-log.txt`]**.) The pads are told apart by their sense lines, which are not shared.

**How the pads are made here.** The plan (2026-11-25, untested) is to make each pad by hand: thin bare wires are the strips, held at the right spacing on sticky film, with Velostat between two such films. Each wire carries on past the pad as its own insulated lead to the board. `hardware/diy-pad/` has the jig for a first small test patch. No pad exists yet.

### 1.3 What a circuit board is

You need to connect dozens of small parts with hundreds of wires, and the result must be flat and repeatable. Loose wires cannot do that.

A **printed circuit board (PCB)** is a stiff sheet of glass-fibre plastic with thin copper patterns on it. The copper patterns are the wires. A factory makes them by etching away the copper you do not want.

The building blocks:

- **Trace** (also "track"): one thin copper line. A wire, drawn flat.
- **Pad**: a small copper patch where a part's leg is soldered on. (Unlucky clash with the glove's sensor pads. In this document "pad" alone always means a copper pad on the board.)
- **Net**: all the copper that is meant to be joined together, treated as one named wire. Two different nets must never touch.
- **Clearance**: the smallest gap allowed between copper of two different nets. The forearm board uses 0.15 mm, and traces are 0.15 mm wide **[src: `hardware/forearm-board-wired/geom.py`, `TRACE`, `CLEAR`]**. A via here is a 0.5 mm copper dot with a 0.3 mm hole **[src: same file, `VIA_D`, `VIA_DRILL`]**.
- **Layer**: one sheet of copper pattern. A board can have copper on its top face, its bottom face, and on sheets buried inside. This board has four layers and is 1.6 mm thick **[src: README]**. More layers means wires can cross each other by going over or under.
- **Via**: a tiny plated hole that joins a trace on one layer to a trace on another. It is how a wire changes floors.
- **Plane**: a layer (or most of one) left as solid copper for one net. Every part needs two supply connections, so planes are the easy way to reach every part: one for **ground** (the 0 V reference everything is measured against) and one for the 3.3 V supply. On this board ground is inner layer 1 and 3.3 V is inner layer 2 **[src: `gen_board.py`, the two `zone(...)` calls]**. No trace runs on either; only holes and vias pass through them (section 4.4).
- **Footprint** (also "land pattern"): the exact set of pads one part needs, in the right places for its legs.
- **Outline**: the shape the board is cut to. This one is a plain rectangle.
- **Surface-mount** and **through-hole**: the two ways a part is fixed on. A surface-mount part is soldered onto pads on one face and nothing goes through the board. A through-hole part has legs that go into plated holes and are soldered there. A plated hole is copper all the way through, so it joins both faces and can touch any layer.
- **Solder**, **solder joint**: solder is a soft metal that is melted to fix a leg or a wire to a pad and connect it. One such connection is a joint.
- **Header**: a block of holes or pins in a regular grid, for plugging or soldering wires. **Pitch** is the distance from one hole to the next. The usual hobby pitch is 2.54 mm (a tenth of an inch).
- **Ribbon cable**: many wires side by side in one flat strip, with a plug that fits a header.
- **Silkscreen**: ink lettering printed on the board (names and pin numbers). It carries no electricity.
- **Routing**: deciding the path of every trace so that everything is connected and nothing touches. **Placement** is deciding where the parts sit, and comes first.

### 1.4 Why some of this is hard

Two traces on the same layer cannot cross. If wire A must get past wire B, one of them has to drop through a via to another layer. Vias take room, and room is what a small board lacks.

So most of the layout decisions below are really one question asked again and again: **how do I arrange things so the wires do not need to cross?**

---

## Part 2. The parts on this board and what each does

Counts are from `fab/bom.csv` and the README **[src]**.

### 2.1 The headers: seven rows of holes

A hand-made pad ends in loose wires: one for each drive strip and one for each sense strip. The board needs a place for each wire. That place is a plated hole.

- The board has **seven headers**, named **J1** (nearest the wrist) to **J7**. Each is two lines of 20 holes: 40 holes, **2 x 20**.
- Holes are 2.54 mm apart and 1.0 mm across. A 24 AWG wire is 0.51 mm thick, so it goes in with room to spare **[calc: `fab/board-check-log.txt`]**.
- From one header to the next is 10.16 mm **[src: `sym.py`]**.
- All seven are identical, with the same job on the same hole.

Holes are numbered the way a 40-way ribbon-cable header is: odd numbers in the line nearer the wrist, even numbers in the other line, pin 1 at the left seen from the top **[src: README]**.

| Pins | Printed on the board | What it is |
|---|---|---|
| 1 to 4 | S1-4 | Sense lines 1 to 4 of the pad wired to this header |
| 5 to 36 | D1 to D32 | The 32 drive lines. Pin 5 is D1, pin 36 is D32 |
| 37 to 40 | S5-8 | Sense lines 5 to 8 |

So the rule for wiring is short: **strip n of a pad goes to D n or S n of that pad's header.**

Which pad uses which header (Proposed; it is one table in `verify.py`):

| Header | Pad | Wires |
|---|---|---|
| J1 | thumb | 32 drive + 8 sense |
| J2, J3, J4 | index, middle, ring | 32 + 8 each |
| J5 | little finger | 28 + 8 |
| J6 | palm | 25 drive + sense 1 to 8 |
| J7 | palm, sense 9 to 16, on J7's S1 to S8 | 8 |

That is 237 wires for one hand **[calc: `fab/board-check-log.txt`]**. J7's 32 drive holes are spare. Both hands use the same headers in the same way.

The holes do not decide how a wire is joined. They take a wire soldered straight in, a row of pins with plug-on jumper wires, or a boxed header for a ribbon cable. None has been chosen **[src: README]**.

### 2.2 The brain: the STM32 module

Something must decide which drive line is live, read the answers and send them to a computer. That is a **microcontroller (MCU)**: a small computer on one chip, with legs you can switch on and off from a program, and legs that can measure a voltage. Each leg has a short name in the chip's documents, such as PA2 or PB14.

A leg that measures a voltage uses an **ADC** (analog-to-digital converter): it turns "how many volts" into a number.

Here the microcontroller is an **STM32** chip, bought ready-soldered on a small board of its own with a USB-C connector (WeAct STM32G431CBU6). That small board is the **module**. On the forearm board it sits on the top face at the elbow end, with its USB-C connector pointing toward the elbow, plugged into two rows of sockets so it can be lifted out **[src: README, `fab/bom.csv`]**.

The program that runs on the microcontroller is the **firmware**.

### 2.3 Switching 32 drive lines with 4 legs: the shift-register drivers

The module does not have 32 spare legs for 32 drive lines. Imagine a row of 8 light switches where you can only reach the first one, but each time you clap, every switch copies its left-hand neighbour. With a few claps you can set any pattern of 8.

A chip that does this is a **shift register**. The one here is the **74HC595**: 8 outputs, set by feeding in on/off values one at a time. One on/off value is a **bit**. Four of them are chained, so 4 x 8 = 32 outputs, one per drive line. Because their job is to push the drive lines high, they are also called the **drivers**.

The microcontroller needs four legs for all 32 lines **[src: `pinmap.json`, "mcu"]**. The bits-plus-clock way of talking to a chip is a standard one called **SPI**.

| Leg | Job |
|---|---|
| PB5 | the bits |
| PB3 | the "clap" (clock) |
| PB7 | "show the new pattern now" (latch) |
| PB9 | "outputs on/off" (output enable) |

The four driver chips (U1 to U4) sit in a line on the underside, just past the last header, J7, on its elbow side **[src: README; `plan.py`]**. Section 4.3 says why there.

### 2.4 Listening to many sense lines with few legs: the analog muxes

One hand has 56 sense lines (16 palm + 5 x 8) **[calc]**, and the module has only a handful of ADC legs.

Picture a rotary switch with 16 positions and one output: turn the knob and one of 16 wires is connected through. A chip that does this electronically is an **analog multiplexer**, or **mux**. "Analog" means it passes the actual voltage through, not just on/off. The one here is the **74HC4067**: 16 inputs, 1 output, and 4 "select" legs that set the knob position (4 on/off legs give 2 x 2 x 2 x 2 = 16 positions). One knob position is a **channel**.

There are **four muxes**, 64 inputs. 56 are wired. Two inputs on each mux (channels 7 and 8) are spare and have no copper on them **[src: `pinmap.json`, "spare_mux_inputs"]**.

| Mux | Reads, on every header | ADC leg |
|---|---|---|
| U5 | S1 and S2 | PA2 |
| U6 | S3 and S4 | PA6 |
| U7 | S5 and S6 | PB14 |
| U8 | S7 and S8 | PB15 |

**[src: `pinmap.json`, "sense" and "adc"]**

So each pad's eight sense lines are shared out over all four muxes, two each. Nobody chose that for its own sake: it is what lets the tracks run without crossing (section 4.5). Which channel a line lands on is in the lookup table (section 4.7).

All four share the same four select legs (PA0, PA1, PA4, PA5), so one knob turn moves all four at once **[src: `pinmap.json`, "mcu"]**.

The STM32 has two separate converters, ADC1 and ADC2. PA2 and PB14 are ADC1 inputs; PA6 and PB15 are ADC2 inputs. So two muxes can be read at the same instant, one on each converter **[src: stm32duino `PeripheralPins.c`, one source]**.

The muxes sit on the underside beside the module, two near each long edge of the board **[src: README; `plan.py`]**.

### 2.5 Giving every sense line a floor: the pulldown resistors

A sense line that nothing is pushing is like a door left ajar: it drifts with every draught. Its voltage is undefined, and the next reading on it is polluted by whatever it last held.

The cure is to tie each sense line to ground through a part that conducts only a little. Left alone, the line sinks to 0 V. When a pressed taxel pushes electricity in, the line rises, and how far it rises tells you how hard the press is.

A part with a fixed, known resistance is a **resistor**. A resistor used this way, pulling a line down to ground, is a **pulldown resistor**. Resistance is measured in ohms; "10k" means 10,000.

- There is one pulldown on each of the 56 wired sense lines: R1 to R56 **[src: `fab/bom.csv`]**.
- They are size 0402 (about 1.0 x 0.5 mm). A 57th resistor, R57, is a 10k that holds the drivers' "outputs on/off" leg at 3.3 V, which is the "off" state, so no drive line is live until the firmware says so **[src: `fab/bom.csv`]**.
- The pulldown value is still open. The right value depends on the Velostat's resistance when pressed, which has not been measured. A test is planned (`docs/velostat-test.md`).

Each pulldown stands on the underside right beside its own sense hole, 1.03 mm from it at the closest **[calc: `fab/board-check-log.txt`]**.

### 2.6 Small local reservoirs: the decoupling capacitors

When a chip switches, it takes a quick gulp of current. The supply has to reach it through long thin copper, so for an instant the voltage at the chip dips. That dip disturbs the chip and its neighbours.

A **capacitor** is a part that stores a little electric charge, like a small water tank. Put one right beside each chip's supply leg and the gulp comes from the tank. A capacitor used this way is a **decoupling capacitor**.

- Eight 100 nF capacitors: one for each of the eight chips (four drivers, four muxes).
- One larger 10 µF **bulk capacitor** for the board as a whole.

**[src: `fab/bom.csv`]**

### 2.7 Parts count

| Part | Count |
|---|---|
| 2 x 20 header position (holes only; no part chosen) | 7 |
| STM32 module, on two 2 x 12 sockets | 1 |
| 74HC595 driver (TSSOP) | 4 |
| 74HC4067 mux (TSSOP) | 4 |
| Resistor 0402 | 57 (56 pulldowns, 1 other) |
| Capacitor 100 nF | 8 |
| Capacitor 10 µF | 1 |

**[src: `fab/bom.csv`]**

No prices, stock levels or lead times are given here, because none has been checked.

Against the flat-cable board: fourteen sockets fewer, eight pulldowns fewer, and no small part on the top face **[src: the two `bom.csv` files]**.

---

## Part 3. How one scan goes

With the parts named, a scan is short to describe **[src: `docs/hardware-design.md` section 3, scan loop]**:

1. The microcontroller shifts a pattern into the drivers so that exactly one drive line is at 3.3 V. Column d is now live on every sensor pad.
2. It waits a moment. Every sense line settles at the same time, each one held down by its own pulldown and pushed up by any pressed taxel on the live column.
3. It turns the mux knob to channel 0 and measures the four mux outputs with four ADC legs. Then channel 1, and so on to 15. It skips any input that no pad line is wired to.
4. It moves to the next drive line. After 32 drive lines, one picture of the whole hand, a **frame**, is complete.

The design target is 100 frames per second **[src: `docs/HANDOFF.md`]**. Nothing has been timed on hardware. A glove frame is 1,648 plain `analogRead` calls, one per taxel, which is the slow way to read an ADC **[calc: the scan loop in `flexitac_compat.ino` reads only inputs that have a table entry]**.

Why the pulldown has to be on every line and not after the mux: with one pulldown per line, all lines settle together in step 2, once per drive line. With a single pulldown behind the mux, each line would only start settling when the knob reached it.

### 3.1 How the board talks to the computer

The readings have to leave the board. A **USB-C cable** goes into the STM32 module (section 2.2). To the computer, the module then looks like a **serial port**: a plain channel that carries a stream of bytes, one after another, like a pipe. A **byte** is a group of eight bits, which can hold a number from 0 to 255; one byte is enough for one pressure reading.

The module sends one frame per scan, as a stream like this **[src: `firmware/flexitac_compat/README.md`]**:

1. A **start marker**: the two bytes `0xAA 0x55` (the `0x` just means the numbers are written in base 16; they are 170 and 85). The computer watches the stream for this pair, so it knows where a frame begins even if it joined in the middle.
2. Then **one byte per sensing point**, row by row, 32 to a row.

A glove frame is 56 rows by 32 columns, 1,792 bytes, in this order: thumb rows 0 to 7, index 8 to 15, middle 16 to 23, ring 24 to 31, little finger 32 to 39, palm 40 to 55. Cells that no taxel uses stay 0, so 1,648 of the 1,792 carry a reading **[src: firmware README; `flexitac_compat.ino` header comment]**. Here a "row" is one sense line and a column is one drive line.

The firmware for this board exists, in `firmware/flexitac_compat/`:

- It is **table-driven**: a script (`gen_map.py`) reads the board's lookup table (section 4.7) and writes a header file, so the wiring is not typed in. After every board rebuild it must be rerun; `build.sh` does that **[src: `build.sh`]**.
- Both hands use the same headers, so the board has no left or right setting of its own **[src: `pinmap.json`, "hands"]**.
- There is a "reversed" flag per pad and per side (drive, sense). Which way round a pad's strips run on the hand is fixed when the pad is made, and is not known until one exists. A reversed pad is read as if wired mirror-fashion across its whole header **[src: `fab/board-check-log.txt`]**.
- It still has a mode for a stock FlexiTac pad, but this board has nowhere to plug one in **[src: README]**.
- The scan logic passes a simulation on a computer, and it compiles for the STM32 (31,896 bytes) **[src: README]**.
- **It has never run on hardware.** USB showing up as a serial port, the ADC readings, settle times and the frame rate are all unchecked. It has no frame counter, timestamp or checksum yet.

---

## Part 4. Why the board is laid out the way it is

The pictures are in `hardware/forearm-board-wired/fab/`: `render-top.png`, `render-underside.png`, and `plan-layers.png`, which shows the copper of both faces as seen from the top. In all of them the wrist is at the top and the elbow and the USB plug at the bottom.

### 4.1 Why the forearm, and what the board is

The earliest boards were rigid plates on the back of the hand, a part of the body that flexes. A stiff plate there was the weakest part of those designs. The forearm does not flex, so the board went there, and the pads' leads cross the wrist to reach it.

The board is a plain rectangle, 60 x 126.4 mm, 4 layers, 1.6 mm thick **[src: `sym.py`, via README]**. From the wrist end: seven headers one after another, then the four driver chips, then the module with the four muxes beside it.

### 4.2 Wires bend, so the headers can be identical

The flat-cable board was shaped by one fact: a flat cable can bend up and down but not sideways. Each socket had to stand exactly where its cable arrived, at the angle it arrived, and the thumb needed two mirrored sockets because its cable came from a different side on each hand.

A wire bends any way. None of that applies. So the headers are all the same, stand in a plain stack, and serve either hand. This one change is why the board could be drawn again from nothing and came out simpler **[src: design doc section 4.17]**.

### 4.3 The drive lines: straight tracks, no vias

Every one of the 32 drive lines must reach every header. Because every header has the same pin order, D7 of J1 is directly in line with D7 of J2, and so on down to J7. So each drive line is **one straight trace on the top face**, passing through the same hole of all seven headers.

There are two lines of holes in a header, and a trace for a hole in the far line has to get past the near line. It goes through the gap between two holes. Two traces fit in each gap **[src: README]**.

The four driver chips need to get their 32 outputs onto those 32 traces. A plated hole joins both faces (section 1.3). So the drivers sit on the underside just past J7, and each output runs a few millimetres into one of J7's own holes. The hole carries it up to the top-face trace. No via is needed anywhere on the drive lines. The flat-cable board had 128 vias on its drive lines for the same job **[calc: counted in the two `plan.json` files]**.

### 4.4 The inner layers stay whole

With the drive lines on the top face, nothing has to run on the two inner layers. They are plain sheets: ground and 3.3 V. Only the holes and vias pass through them **[src: `plan.py` draws tracks on the two faces only]**.

The cost: each header is 40 holes through both sheets, in two lines right across the board. Copper remains between the holes, and the check in section 5.2 confirms each sheet is still one piece.

### 4.5 The sense lines: down the side margins

The eight sense holes of a header are its four end holes on the left and its four end holes on the right. That puts them next to the board's long edges, where there is a strip of free board beside the headers. Call that strip the **margin**.

- From each end, two sense lines leave on the underside and two on the top face.
- They turn and run down the margin toward the elbow, side by side: 14 traces on each face in each margin, 0.15 mm apart **[src: README]**.
- At the elbow end they reach the muxes. On each side, the mux nearer the wrist takes the underside traces. The one nearer the elbow takes the top-face traces, which drop to the underside through one via each. 28 of the 56 sense lines pass through a via **[src: README]**.
- Each mux output then goes to its ADC leg on the module.

Sorting the lines this way (first two holes to one mux, next two to another) is what lets 14 traces lie side by side with no crossing. It is also why each pad ends up on all four muxes.

The sense traces are 18.5 to 118.8 mm long **[calc: `plan.json`]**. The header nearest the wrist has the longest. On the flat-cable board the longest was 57 mm.

### 4.6 Everything small on one face

All eight chips, all 57 resistors and all 9 capacitors are on the underside. The top face has only the header holes and the module **[src: `fab/board-check-log.txt`: every surface-mount pad is on the underside]**.

Two reasons. A factory that places parts on one face only has a simpler job; whether it is cheaper here has not been quoted. And the top face is where the wires arrive and where a soldering iron works, so it is kept clear.

The pulldowns are the exception to "kept clear". They sit on the underside between the header rows, about 1 mm from holes that will be soldered by hand after the factory has fitted them. The check confirms no underside part is nearer than 0.9 mm to a hole of a *different* net, so a slip of solder cannot easily join two lines **[calc: `fab/board-check-log.txt`]**.

### 4.7 Which line is where: the lookup table

The firmware has to know, for every taxel, which driver output switches it on and which mux and channel read it.

- **Drive side:** simple. D n of every header is drive line n. The four driver chips' outputs are not in tidy order along that row (the layout program picked the order that let them reach J7 without crossing), so the table records which driver output feeds each D n.
- **Sense side:** S1 of J3 might be channel 11 of U5 and S1 of J4 channel 9. Any sense line may land on any channel, as long as each taxel ends up with its own (driver output, mux, channel).

The electronics do not care about order; the firmware untangles it with a table at no cost. That freedom is what lets the traces run without crossing. The table is `pinmap.json`, and `taxel_map.json` lists every taxel for each hand **[src: README]**. Both are read back from the finished board file, not typed.

### 4.8 Labels on the board

With 237 wires to place, the board says where each goes. The silkscreen prints each header's name, pins 1 and 2, the two sense groups (S1-4, S5-8) and every eighth drive line and the last odd one (D1, D9, D17, D25, D31) **[src: README]**.

### 4.9 Mounting holes

Four 3.2 mm holes for M3 screws, one in each corner: 3.5 mm in from each end and 26.5 mm either side of the centre line **[src: `sym.py`]**. The check confirms a washer on each screw clears the nearest boxed header by 0.32 mm and the module by 8.9 mm **[calc: `fab/board-check-log.txt`]**. Nothing is designed to screw them to yet.

---

## Part 5. What the checks do and do not prove

All the checks run on design files. None touches a real part or a real arm. `./build.sh` in `hardware/forearm-board-wired/` redoes all of them (about a minute) **[src: README]**.

### 5.1 There is no fit simulation

The flat-cable board had a simulation of its cables against a computer model of a hand. This board has none. Wires can be routed any way, so there was no socket position to check. That also means **nothing models the wires**: how 237 of them cross a bending wrist, how thick the bundle is, or how long each should be.

### 5.2 The checks on the board file

| Check | What it covers | Result |
|---|---|---|
| KiCad rule check (**design rule check, DRC**), 0.15 mm clearance | Shorts, clearances, distance to the board edge, every net connected | 0 violations of any kind, 0 unconnected |
| Planes at 0.5 mm minimum width | That ground and 3.3 V each stay in one piece | Each stays in one piece; 37 slivers between header holes drop out |
| `verify.py` | Every functional connection by chip leg name, read back from the saved board; all seven headers carry the same drive lines hole for hole; each header is a true 2 x 20 grid; chip footprints against KiCad's library | 91 checks pass |
| `check_board.py` | Every pad line reaches its own (driver output, mux, channel), wired straight or mirrored; boxed headers fit on every row and clear each other, the washers and the module; soldering room on the underside | 39 checks pass; 1,648 taxels on each hand |
| Firmware simulation (`firmware/flexitac_compat/test/run_sim.sh`) | The scan table against this board's `pinmap.json` and `taxel_map.json` | All cases pass |

**[src: README; `fab/drc-report.txt`, `fab/neck-test-drc.txt`, `fab/verify-log.txt`, `fab/board-check-log.txt`]**

What each does **not** cover **[src: README]**:

- The rule check does not cover part bodies (courtyard checks are off) or anything electrical.
- The planes check does not cover current capacity or return paths.
- `verify.py` does not check that the datasheet pin tables typed into it are right for the parts bought.
- `check_board.py` uses a typical boxed-header size (58.3 x 8.9 mm **[est]**), not a chosen part.
- The firmware simulation is not hardware.

**Why a plane check was added, and what the slivers are.** A plane that looks connected can hang together by a strip of copper thinner than a factory can etch. So the planes are refilled allowing nothing narrower than 0.5 mm, and the build fails if a plane falls apart. At that width, 37 small pieces of copper between header holes are too thin to keep and are dropped. They were not carrying anything: the report still shows 0 unconnected.

These checks prove the *drawing* is self-consistent. They do not prove that a real header fits, that the board suits an arm, or that the circuit reads pressure.

### 5.3 What has not been checked by anything

- **The pads.** No hand-made pad exists. If they do not work, this board has nothing to read.
- **An arm.** Whether a rigid 60 x 126.4 mm board is comfortable there is not modelled, and it has no holder.
- **The wires** (section 5.1), and whether solid wire survives repeated bending at a wrist.
- **Soldering 237 joints by hand** next to 0402 parts.
- **The long sense traces.** 14 run side by side for up to 118.8 mm, with unshielded wires beyond them. A changing voltage on one line can leak a little into its neighbour; that is **crosstalk**. Each line has a pulldown holding it near ground, and I expect it not to matter at this scan rate **[est]**, but it has not been worked out or measured.
- **Ribbon cables, if used.** Seven plugs in a stack, each cable lying over the plugs in front. Height not modelled.
- **Any electrical behaviour:** settling time, noise, the pulldown value (`docs/velostat-test.md`).
- **PB14 and PB15 as ADC inputs** rest on one source.
- **Firmware on real hardware.**
- **Prices, stock, lead times, the factory.** No quote. No Gerbers (the files a factory needs) are exported, on purpose.
- **Static.** A spark from a fingertip can destroy a chip if it lands on a contact wired to it. Small parts at connectors that soak up such a spark are **static protection** (also "ESD protection"). This board has none **[src: `fab/bom.csv`]**.

---

## Part 6. State in one place

| Thing | Where | State |
|---|---|---|
| **Hand-wired forearm board** | `hardware/forearm-board-wired/` | Drawn 2026-11-25. Fully routed, rule check clean, audits pass. Design files only. **Not ready to order** |
| **Test jig for hand-made pads** | `hardware/diy-pad/` | Drawn, sent for laser cutting. Not cut, not used |
| **Flat-cable forearm board** | `hardware/forearm-board/` | Superseded 2026-11-25, kept |
| **Bracelet** | `hardware/bracelet/` | Fits the flat-cable board only. Never printed |
| **Earlier hand board** | `hardware/glove-board/` | Complete on paper, kept |
| **Older right-hand board** | `hardware/glove-board-right/` | Superseded |
| **Bench board** | `hardware/rev1-reader/` | Dropped |

The hand-wired board, item by item:

| Thing | State |
|---|---|
| Outline, header grid, holes, module position (`sym.py`) | Proposed |
| Placement and routing (`plan.py`) | Done; every connection routed (1,292 trace pieces, 131 vias **[src: `fab/plan-log.txt`]**) |
| KiCad rule check | 0 violations, 0 unconnected |
| Connection audit (`verify.py`) | 91 checks pass |
| Board and pad audit (`check_board.py`) | 39 checks pass, 1,648 taxels each hand |
| Lookup tables for firmware | Written: `pinmap.json`, `taxel_map.json` |
| Firmware | Written, checked in simulation, compiles for the STM32. Never run on hardware |
| Parts list | `fab/bom.csv`. No prices, stock or lead times. No header or wire chosen |
| Holder for the arm | Not drawn |
| Built, measured, ordered | **No** |

**Why it is not ready to order:**

1. The pads it reads do not exist; the first test patch is not built.
2. Nothing has been built or measured. Every number in this document is [src], [calc] or [est].
3. The pulldown value is open.
4. No header, plug or wire is chosen, and how the wires are held in line for soldering is not settled.
5. No holder, and no arm has been near it.
6. No quote, price or lead time; no factory review.
7. Firmware has never run on the STM32.

---

## Part 7. What was given up, and what happens next

### 7.1 What the change to hand wiring gave up

- **Plugs.** Twelve cables that plug in became 237 joints soldered by hand. A pad can no longer be swapped without a soldering iron, unless pin headers or ribbon plugs are fitted.
- **A stock FlexiTac pad cannot plug in.** The flat-cable board is kept for that.
- **A bigger board:** 60 x 126.4 mm against 58 x 112.5 mm, 2 mm wider and 13.9 mm longer **[calc]**.
- **Longer sense traces,** up to 118.8 mm against 57 mm.
- **The palm takes two headers** (J6 and the sense holes of J7).
- **The holder.** The bracelet does not fit and is not redrawn.

What was gained: no bought flex circuits, identical headers, the same board and wiring for both hands, no vias on the drive lines, whole inner planes, small parts on one face only, and holes that do not commit to one way of joining the wires.

### 7.2 What happens next

From `docs/HANDOFF.md`, in order:

1. **Collect the test jig** when the laser-cutting request is answered, and get the film.
2. **Build the 8 x 12 test patch** and measure it with a multimeter: resistance pressed and unpressed, whether neighbouring crossings respond, whether the wires kept their spacing, how long it took.
3. **From that, choose** the pulldown value, the wire, and how wires join the board.
4. **The test pattern** (`TEST_PATTERN 1` in the firmware) when the STM32 arrives: a moving bar sent with no board attached, to check USB, the frame format and the host software.
5. **Only then:** quote the board, draw a holder for it, export Gerbers.

---

## Glossary, in the order taught

| Term | Plain meaning |
|---|---|
| Resistance | How badly something conducts electricity |
| Velostat | The plastic film whose resistance drops when squeezed |
| Voltage | The "push" of electricity; this board runs at 3.3 V |
| Current | How much electricity actually flows |
| Taxel | One pressure-measuring spot |
| Sensor pad | One of the six pressure-sensing sheets on the glove (not a copper pad). Here made by hand from wires and Velostat |
| Drive line | A strip the board switches on |
| Sense line | A strip the board listens to |
| Matrix, scan | The grid of crossings; one pass through all of them |
| PCB | A stiff board whose copper patterns are the wires |
| Trace (track) | One copper wire on the board |
| Pad | A copper patch a part is soldered to |
| Net | All copper meant to be one wire |
| Clearance | Smallest gap allowed between two nets |
| Layer | One sheet of copper pattern; this board has four |
| Via | A plated hole joining two layers |
| Plane | A layer left as solid copper for one net |
| Ground | The 0 V reference |
| Footprint (land pattern) | The set of pads one part needs |
| Outline | The shape the board is cut to |
| Surface-mount | A part soldered onto the board's surface, with nothing through it |
| Through-hole | A part or wire soldered into a plated hole, which joins both faces |
| Solder, joint | Metal melted to fix and connect a leg or wire; one such connection |
| Header, pitch | A block of holes or pins in a grid; the distance between neighbours (2.54 mm here) |
| Ribbon cable | Many wires side by side in one flat strip, with a plug |
| Silkscreen | Ink lettering on the board |
| Placement, routing | Deciding where parts go; deciding where traces go |
| J1 to J7 | The seven 2 x 20 headers, J1 nearest the wrist |
| D1 to D32, S1 to S8 | The drive holes and sense holes of a header |
| Microcontroller (MCU) | A small computer on a chip |
| ADC | The part of it that turns a voltage into a number |
| STM32 module | The microcontroller on its own small plug-in board |
| Firmware | The program on the microcontroller |
| Bit | One on/off value |
| SPI | A standard bits-plus-clock way for a microcontroller to talk to a chip |
| Shift register (74HC595), driver | A chip that sets 8 outputs from bits fed in one at a time |
| Analog mux (74HC4067), channel | A 16-way electronic rotary switch; one of its positions |
| Resistor | A part with a fixed resistance |
| Pulldown resistor | A resistor tying a line gently to ground |
| Capacitor | A part that stores a little charge |
| Decoupling capacitor | A capacitor beside a chip to cover its sudden gulps of current |
| Bulk capacitor | A bigger one for the whole board |
| Frame | One complete picture of the hand |
| Byte, serial port | Eight bits holding 0 to 255; a plain byte-stream channel the computer sees over USB |
| Start marker | The two bytes `0xAA 0x55` that begin each frame |
| Forearm board | The current board, worn on the forearm |
| Margin | The strip of free board beside the headers, where the sense traces run |
| Lookup table | The list saying which hole is really which driver output or mux channel (`pinmap.json`, `taxel_map.json`) |
| Mounting hole | A hole for fixing the board down |
| Stock pad | The original FlexiTac design's own ready-made sensor pad; it cannot plug into this board |
| KiCad | The PCB design program the board file is made for |
| Router | A program that finds trace paths |
| Design rule check (DRC) | KiCad's check of gaps, widths and connections |
| Sliver | A piece of plane copper too thin to make, dropped from the fill |
| Crosstalk | A signal on one line leaking into its neighbour |
| Static protection (ESD protection) | Parts at connectors that soak up a spark from a hand |
