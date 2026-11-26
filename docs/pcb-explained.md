# The forearm board, explained from zero

> **2026-11-25: this document describes the flat-cable forearm board (`hardware/forearm-board/`), which is now superseded.** The user decided to make the pads by hand instead of buying flex circuits, and the board was redrawn for hand-soldered wires: `hardware/forearm-board-wired/` (read its README; design doc section 4.17).
>
> **What still holds here:** Part 1 (the ideas), sections 2.2 to 2.6 (module, drivers, muxes, pulldowns, capacitors) and Part 3 (how a scan goes). The circuit did not change.
>
> **What does not:** section 2.1 and most of Part 4. The new board has no tails and no sockets. It has seven identical rows of 2 x 20 holes at 2.54 mm, every small part on the underside, and is 60 x 126.4 mm. The fit simulation of 5.1 has no counterpart, because wires bend where a flat tail could not. The parts count in 2.7 and the state in Part 6 are the old board's. This document has not been rewritten for the new board.

Written 2026-11-24 for someone who has never designed a circuit board. It explains the board in `hardware/forearm-board/`: one board, worn on the forearm just below the wrist, that serves either hand.

Everything about the design here is **Proposed**. Nothing is built, measured, ordered or tried on an arm.

Number tags, as in the rest of the repo: **[src]** read from a file or a datasheet drawing, **[calc]** worked out from other numbers, **[est]** a guess, **[bench]** measured. There are no [bench] numbers in this document, because nothing has been measured.

## 0. Read this first: which folder is which board

- `hardware/forearm-board-wired/` is **the current board** (2026-11-25), for hand-made pads wired by hand. This document does not describe its layout; see the note at the top.
- `hardware/forearm-board/` is **the flat-cable forearm board, superseded 2026-11-25**. This document describes it. Its own README (`hardware/forearm-board/README.md`) is the source for most numbers here. Drawn 2026-11-24; every connection is routed and the checks in Part 5 pass on the design files.
- `hardware/bracelet/` is **the printed holder** for that board: a tray and a bar, with straps. Modelled, never printed.
- `hardware/glove-board/` is **the earlier hand board**, worn on the back of the hand. It was drawn and routed too and is kept, because it is complete on paper and is still the only board that can read two stock pads at once (section 4.12).
- `hardware/glove-board-right/` is **older still**: a right-hand-only hand board. Superseded.
- `hardware/rev1-reader/` is a **dropped bench board**. It is not part of the glove or forearm design.

Part 6 has the state in one place. Part 7 says what the move to the forearm gave up and what comes next.

---

## Part 1. The ideas you need

### 1.1 What the glove measures

Picture a sheet of material that conducts electricity badly when left alone and better when squeezed. Put a metal strip on each side of it. Push a little electricity in through one strip. How much comes out of the other strip tells you how hard the sheet is being squeezed at that spot.

The measure of "how badly something conducts" is called **resistance**. The squeezable sheet in this project is a plastic film called **Velostat**. The "push" of electricity is called **voltage**, measured in volts (V). The amount that actually flows is called **current**. This board works at 3.3 V **[src: `docs/hardware-design.md` section 3]**.

One measuring spot is called a **taxel** (a "tactile pixel"). The glove carries six flexible pressure-sensing sheets on its palm side: one on the palm, one on the thumb, one on each of the four fingers. Each sheet is a **sensor pad**. The six have 1,648 taxels between them on each hand **[src: `hardware/forearm-board/fab/pad-check-log.txt`, 1,648 on each hand]**.

### 1.2 The grid trick: rows and columns

1,648 spots would need 1,648 pairs of wires if each were wired alone. Instead, the strips are laid as a grid.

- On one side of the Velostat, the strips all run one way. Call them columns.
- On the other side, the strips run across them. Call them rows.
- Wherever a column crosses a row, there is a taxel.

Now switch on **one** column, and look at **each** row in turn. What you see on row 5 can only have come through the taxel where the live column crosses row 5. Then switch on the next column and repeat.

- A column strip, the one the board switches on, is a **drive line**.
- A row strip, the one the board listens to, is a **sense line**.
- Going through all the columns and rows once is a **scan**. The grid itself is a **matrix**.

This board has 32 drive lines. Each sensor pad has 8 sense lines (fingers and thumb) or 16 (palm) **[src: `hardware/forearm-board/README.md`: 64 sense inputs on 6 x 8 + 16 lines]**. So 32 drive lines plus a few dozen sense lines read all 1,648 taxels.

All six sensor pads share the same 32 drive lines. When drive line 7 goes live, column 7 goes live on every sensor pad at once. (Not every pad uses all 32 columns: a long finger pad fills all 32, the little finger's 28, the palm's 25 **[src: `firmware/flexitac_compat/README.md`]**.) The pads are told apart by their sense lines, which are not shared.

### 1.3 What a circuit board is

You need to connect dozens of small parts with hundreds of wires, and the result must be flat and repeatable. Loose wires cannot do that.

A **printed circuit board (PCB)** is a stiff sheet of glass-fibre plastic with thin copper patterns on it. The copper patterns are the wires. A factory makes them by etching away the copper you do not want.

The building blocks:

- **Trace** (also "track"): one thin copper line. A wire, drawn flat.
- **Pad**: a small copper patch where a part's leg is soldered on. (Unlucky clash with the glove's sensor pads. In this document "pad" alone always means a copper pad on the board.)
- **Net**: all the copper that is meant to be joined together, treated as one named wire. Two different nets must never touch.
- **Clearance**: the smallest gap allowed between copper of two different nets. The forearm board uses 0.15 mm, and traces are 0.15 mm wide **[src: `hardware/forearm-board/geom.py`, `TRACE`, `CLEAR`]**. A via here is a 0.5 mm copper dot with a 0.3 mm hole **[src: same file, `VIA_D`, `VIA_DRILL`]**.
- **Layer**: one sheet of copper pattern. A board can have copper on its top face, its bottom face, and on sheets buried inside. This board has four layers and is 1.6 mm thick **[src: README]**. More layers means wires can cross each other by going over or under.
- **Via**: a tiny plated hole that joins a trace on one layer to a trace on another. It is how a wire changes floors.
- **Plane**: a layer (or most of one) left as solid copper for one net. Every part needs two supply connections, so planes are the easy way to reach every part: one for **ground** (the 0 V reference everything is measured against) and one for the 3.3 V supply. On this board ground is on inner layer 1 and 3.3 V on inner layer 2 **[src: zone names in `fab/drc-report.txt`]**. The drive lines that run on the inner layers share those two layers and cut strips out of both planes (section 4.8). The README checks that each plane stays in one piece (section 5.2).
- **Footprint** (also "land pattern"): the exact set of pads one part needs, in the right places for its legs.
- **Outline**: the shape the board is cut to. This one is a plain rectangle.
- **Routing**: deciding the path of every trace so that everything is connected and nothing touches. **Placement** is deciding where the parts sit, and comes first.

### 1.4 Why some of this is hard

Two traces on the same layer cannot cross. If wire A must get past wire B, one of them has to drop through a via to another layer. Vias take room, and room is what a small board lacks.

So most of the layout decisions below are really one question asked again and again: **how do I arrange things so the wires do not need to cross?**

---

## Part 2. The parts on this board and what each does

Counts are for the forearm board **[src: `hardware/forearm-board/README.md` and `fab/bom.csv`]**.

### 2.1 The tails and their sockets (14 sockets)

Each sensor pad is made of two thin flexible circuit sheets with Velostat between them. One sheet carries the drive strips, the other the sense strips. Each sheet ends in a narrow flat strip of parallel contacts, like a ribbon. That strip is a **tail**. So every sensor pad has two tails: a drive tail and a sense tail.

A tail plugs into a low, flat socket with a row of spring contacts and a latch. Flat cables of this kind are called **FFC** (flat flexible cable) or **FPC** (flexible printed circuit), and the socket is an **FFC socket**.

- **7 drive sockets**, 32 contacts each, on the top face.
- **7 sense sockets** on the underside: one with 16 contacts (palm) and six with 8 contacts (fingers and thumb).
- A pair is one drive socket and the sense socket just behind it. So the board has **seven socket pairs**, 14 sockets in all.
- Contacts are 0.5 mm apart. A 32-contact socket is 21.3 mm wide across its end pads, and the sockets are 1.5 mm tall **[src: THD drawing, as coded in the hand board's `parts.py`; 21.3 mm also in `hardware/glove-model/out/forearm_report.txt`]**.
- Part series: THD0515, in 32, 16 and 8 contact sizes **[src: `fab/bom.csv`]**.

A hand has six sensor pads, so a hand uses six of the seven pairs. The seventh stays empty. Section 4.6 explains which one and why.

The seven pairs have short names: **R1, R2, R3, R4** (the four finger rows), **PA** (the palm) and **TL, TR** (thumb, left and right).

### 2.2 The brain: the STM32 module

Something must decide which drive line is live, read the answers and send them to a computer. That is a **microcontroller (MCU)**: a small computer on one chip, with legs you can switch on and off from a program, and legs that can measure a voltage. Each leg has a short name in the chip's documents, such as PA2 or PB14.

A leg that measures a voltage uses an **ADC** (analog-to-digital converter): it turns "how many volts" into a number.

Here the microcontroller is an **STM32** chip, bought ready-soldered on a small board of its own with a USB-C connector (WeAct STM32G431CBU6). That small board is the **module**. On the forearm board it sits on the top face at the elbow end, with its USB-C connector pointing toward the elbow **[src: README]**.

The program that runs on the microcontroller is the **firmware**.

### 2.3 Switching 32 drive lines with 4 legs: the shift-register drivers

The module does not have 32 spare legs for 32 drive lines. Imagine a row of 8 light switches where you can only reach the first one, but each time you clap, every switch copies its left-hand neighbour. With a few claps you can set any pattern of 8.

A chip that does this is a **shift register**. The one here is the **74HC595**: 8 outputs, set by feeding in on/off values one at a time. One on/off value is a **bit**. Four of them are chained, so 4 x 8 = 32 outputs, one per drive line. Because their job is to push the drive lines high, they are also called the **drivers**.

The microcontroller needs four legs for all 32 lines **[src: `firmware/flexitac_compat/README.md`: driver pins PB3, PB5, PB7, PB9, unchanged from the hand board]**. The bits-plus-clock way of talking to a chip is a standard one called **SPI**.

| Leg | Job |
|---|---|
| PB5 | the bits |
| PB3 | the "clap" (clock) |
| PB7 | "show the new pattern now" (latch) |
| PB9 | "outputs on/off" (output enable) |

The four driver chips sit on the underside, under the module **[src: README, drive-lines paragraph]**.

### 2.4 Listening to many sense lines with few legs: the analog muxes

The board has 64 sense inputs in all (16 palm + 6 x 8) **[calc from README]**, and the module has only a handful of ADC legs.

Picture a rotary switch with 16 positions and one output: turn the knob and one of 16 wires is connected through. A chip that does this electronically is an **analog multiplexer**, or **mux**. "Analog" means it passes the actual voltage through, not just on/off. The one here is the **74HC4067**: 16 inputs, 1 output, and 4 "select" legs that set the knob position (4 on/off legs give 2 x 2 x 2 x 2 = 16 positions). One knob position is a **channel**.

There are **four muxes**, and every one of their 64 inputs is used **[src: README]**:

| Mux | Reads | ADC leg |
|---|---|---|
| U5 | finger row R3 and palm contacts 1 to 8 | PA2 |
| U6 | finger row R1 and thumb socket TR | PA6 |
| U7 | finger row R4 and palm contacts 9 to 16 | PB14 |
| U8 | finger row R2 and thumb socket TL | PB15 |

Two things to notice. The palm's 16 lines are split over two muxes (U5 and U7), eight each. And each mux takes two groups of eight, so 4 x 16 = 64 inputs, exactly the 64 sense lines.

All four share the same four select legs (PA0, PA1, PA4, PA5), so one knob turn moves all four at once **[src: firmware README]**. The earlier hand board had five muxes; the forearm board has one fewer.

The STM32 has two separate converters, ADC1 and ADC2. PA2 and PB14 are ADC1 inputs; PA6 and PB15 are ADC2 inputs. So two muxes can be read at the same instant, one on each converter **[src: stm32duino `PeripheralPins.c`, one source]**.

A hand uses six pairs, so one thumb socket is empty. Its mux inputs still have their pulldowns (next section), so they read zero and not noise.

### 2.5 Giving every sense line a floor: the pulldown resistors

A sense line that nothing is pushing is like a door left ajar: it drifts with every draught. Its voltage is undefined, and the next reading on it is polluted by whatever it last held.

The cure is to tie each sense line to ground through a part that conducts only a little. Left alone, the line sinks to 0 V. When a pressed taxel pushes electricity in, the line rises, and how far it rises tells you how hard the press is.

A part with a fixed, known resistance is a **resistor**. A resistor used this way, pulling a line down to ground, is a **pulldown resistor**. Resistance is measured in ohms; "10k" means 10,000.

- There is one pulldown on **every** one of the 64 sense inputs **[src: README]**.
- The parts list has 65 resistors of size 0402 (about 1.0 x 0.5 mm) **[src: README; footprint `R_0402_1005Metric` in `plan.py`]**. 64 are the pulldowns. The 65th is a 10k that holds the drivers' "outputs on/off" leg at 3.3 V, which is the "off" state, so no drive line is live until the firmware says so **[src: `fab/bom.csv`, row R65]**.
- The pulldown value is still open. The right value depends on the Velostat's resistance when pressed, which has not been measured. A test is planned (`docs/velostat-test.md`).

On this board each group of eight sense lines runs on the underside from its socket through a row of eight pulldowns, then to a mux at the board's edge (section 4.9).

### 2.6 Small local reservoirs: the decoupling capacitors

When a chip switches, it takes a quick gulp of current. The supply has to reach it through long thin copper, so for an instant the voltage at the chip dips. That dip disturbs the chip and its neighbours.

A **capacitor** is a part that stores a little electric charge, like a small water tank. Put one right beside each chip's supply leg and the gulp comes from the tank. A capacitor used this way is a **decoupling capacitor**.

- Eight 100 nF capacitors: one for each of the eight chips (four drivers, four muxes).
- One larger 10 µF **bulk capacitor** for the board as a whole.

**[src: `fab/bom.csv`, as summarised in README]**

### 2.7 Parts count

| Part | Count |
|---|---|
| 32-contact drive socket | 7 |
| 16-contact sense socket | 1 |
| 8-contact sense socket | 6 |
| STM32 module | 1 |
| 74HC595 driver (TSSOP) | 4 |
| 74HC4067 mux (TSSOP) | 4 |
| Resistor 0402 | 65 (64 pulldowns, 1 other) |
| Capacitor 100 nF | 8 |
| Capacitor 10 µF | 1 |

**[src: README and `fab/bom.csv`]**

No prices, stock levels or lead times are given here, because none has been checked.

Against the hand board: one mux, one 32-contact socket, one 16-contact socket and 16 pulldowns fewer, and no chips on the top face **[src: README]**.

---

## Part 3. How one scan goes

With the parts named, a scan is short to describe **[src: `docs/hardware-design.md` section 3, scan loop]**:

1. The microcontroller shifts a pattern into the drivers so that exactly one drive line is at 3.3 V. Column d is now live on every sensor pad.
2. It waits a moment. Every sense line settles at the same time, each one held down by its own pulldown and pushed up by any pressed taxel on the live column.
3. It turns the mux knob to channel 0 and measures the four mux outputs with four ADC legs. Then channel 1, and so on to 15.
4. It moves to the next drive line. After 32 drive lines, one picture of the whole hand, a **frame**, is complete.

The design target is 100 frames per second **[src: `docs/HANDOFF.md`]**. Nothing has been timed on hardware. A glove frame is up to 2,048 plain `analogRead` calls (32 x 16 x 4), "the slow way" in the firmware README's words **[calc, src: firmware README]**.

Why the pulldown has to be on every line and not after the mux: with one pulldown per line, all lines settle together in step 2, once per drive line. With a single pulldown behind the mux, each line would only start settling when the knob reached it.

### 3.1 How the board talks to the computer

The readings have to leave the board. A **USB-C cable** goes into the STM32 module (section 2.2). To the computer, the module then looks like a **serial port**: a plain channel that carries a stream of bytes, one after another, like a pipe. A **byte** is a group of eight bits, which can hold a number from 0 to 255; one byte is enough for one pressure reading.

The module sends one frame per scan, as a stream like this **[src: `firmware/flexitac_compat/README.md`]**:

1. A **start marker**: the two bytes `0xAA 0x55` (the `0x` just means the numbers are written in base 16; they are 170 and 85). The computer watches the stream for this pair, so it knows where a frame begins even if it joined in the middle.
2. Then **one byte per sensing point**, row by row, 32 to a row.

A glove frame is 56 rows by 32 columns, 1,792 bytes, in this order: thumb rows 0 to 7, index 8 to 15, middle 16 to 23, ring 24 to 31, little finger 32 to 39, palm 40 to 55. Cells that no taxel uses stay 0, so 1,648 of the 1,792 carry a reading **[src: firmware README]**. Here a "row" is one sense line and a column is one drive line.

The firmware for this board exists, in `firmware/flexitac_compat/` **[src: its README]**:

- It is **table-driven**: a script (`gen_map.py`) reads the board's lookup table (section 4.10) and writes a header file, so the wiring is not typed in. After every board rebuild it must be rerun.
- `HAND` says which hand: right reads TL, PA, R1 to R4 as index to little; left reads TR, PA, R4 to R1 as index to little.
- There are per-tail "reversed" flags, because which way round a tail went into its socket is not known until a pad is mounted.
- It has a **stock-pad mode** too (section 4.12).
- The scan logic passes a simulation on a computer, and it compiles for the STM32 (Arduino core 3.1.0).
- **It has never run on hardware.** USB showing up as a serial port, the ADC readings, settle times and the frame rate are all unchecked. It has no frame counter, timestamp or checksum yet.

---

## Part 4. Why the board is laid out the way it is

The picture `hardware/forearm-board/fab/plan-layers.png` shows all four copper layers. In it the wrist is at the top and the elbow at the bottom. Top left is the top face (away from the arm). Bottom right is the underside, drawn as seen through the board from the top. The two on the right are the inner layers. Numbers on the axes are millimetres, with y counted down from the wrist.

### 4.1 Why the forearm, and what the board is

The hand board was a rigid plate about 81 x 68 mm on the back of the hand, which is a part of the body that flexes. A stiff plate there was the weakest part of that design. On the forearm the board can be held by a **bracelet**: a 3D-printed holder with straps (the owner's idea, **Proposed**). Section 4.12 says what it is.

The board is a plain rectangle, 58 x 112.5 mm, 4 layers, 1.6 mm thick **[calc: `sym.py`, via README]**. The reasoning for everything that follows starts from one fact about the tails.

### 4.2 A flat tail cannot bend sideways

A tail is a flat strip (section 2.1). It does not stretch. You can bend it up or down, like a ribbon lifting off a table, but you cannot bend it *sideways* within its own flat surface without folding or crumpling it. Try bending a strip of paper into a curve while keeping it flat on the table: it will not stay flat.

On the hand board this was easy to ignore: the sockets were close to the knuckles, and a tail only had to run a short way. On the forearm, all the tails have to **cross the wrist** to reach the board. Each tail then has only one natural path: it keeps going along the line its finger already points in. In the model, that is the finger's own straight line, continued past the wrist **[src: `hardware/glove-model/forearm_model.py`, as reported in `out/forearm_report.txt`]**.

### 4.3 Those lines converge, so the sockets stand in rows

Your four fingers spread apart at the knuckles, but at the wrist they are narrower. So the four finger lines come together as they cross the wrist. The model gives, for a right hand, the sideways position of each line (mm, from the report) **[calc: `out/forearm_report.txt`, section 1]**:

| Line at 0 mm below the wrist point | index | middle | ring | little |
|---|---|---|---|---|
| x | -19.7 | -8.9 | 0.8 | 9.5 |

By 43 mm below it they are at -13.0, -7.1, -1.8 and 1.4. The four lines were 29.2 mm apart at the first and 14.4 mm apart at the second **[calc]**.

A tail is 16.5 mm wide and a socket 21.3 mm. Four tails that need 66 mm side by side only have about 37 mm between them **[calc: report]**. So four sockets cannot stand side by side. They cannot fan out, either, because the tails cannot bend sideways to reach them.

The fix: stand the sockets **one behind another down the arm**, each one a little further from the wrist. Call these the **rows**, R1 nearest the wrist, then R2, R3, R4. Each tail then lies **over the sockets in front of its own** (the ones nearer the wrist) on its way to its socket **[src: README]**.

This has a price. Seven tails stacked on each other, lying on socket latches, may be hard to plug in by hand. The fit file says R1 is nearest the wrist and its tail is lowest in the stack, the tail for R4 passes over R1, R2 and R3 (each 1.5 mm tall), and R1 should be plugged in first **[src: `fab/fit-forearm.txt`]**. Whether it can be done, and whether a tail lying on a latch matters, is not modelled **[src: README]**.

### 4.4 One row serves both hands

A left hand is the mirror image of a right hand. The board is worn the same way up on both, so seen from the board, a left hand is a right hand flipped about a line down the middle of the board. Call that line the **mirror line**. (In the glove model's coordinates it is at x = -5.78 mm for the fit check **[src: `fab/fit-forearm.txt`]**.)

Now look at the table in section 4.3. The mirror line runs through the middle of the index and little lines. So flip a right little finger's line about the mirror line and it lands almost where the right index finger's line is. That means one socket row can take the right index finger *and* the left little finger, if the socket sits halfway between the two lines. The same goes for the other rows:

| Row | Right hand | Left hand |
|---|---|---|
| R1 | index | little |
| R2 | middle | ring |
| R3 | ring | middle |
| R4 | little | index |

**[src: README; `fab/fit-forearm.txt`]**

Putting the row halfway costs each finger a little accuracy. The worst sideways miss is 1.2 mm and the worst angle 0.9 degrees **[calc: `fab/fit-forearm.txt`]**. Both are inside the limits the check uses (2.0 mm and 3.0 degrees, **[est]**).

This is the same "mirrored pair" idea as on the hand board, with one difference. There, S1 and S4 were mirror images of each other. Here no row is a mirror partner of another. Each row is simply placed between two lines.

### 4.5 One palm socket, and the new fold

The palm sensor pad's tail has been routed, on the owner's own hand, through the gap between the thumb and the index finger, and that route is kept. It arrives on the back of the hand heading across it, not toward the wrist. To turn it toward the wrist it needs **one new 45 degree fold**. Folded onto the mirror line, it then runs down the middle of the back of the hand to a single socket, **PA**, that serves both hands **[src: `out/forearm_report.txt`, section 5]**.

Why one socket is enough: the tail runs down the mirror line itself. A mirror leaves that line where it is. So the right hand's palm tail and the left hand's palm tail arrive at the same place, heading the same way.

What the fold costs:

- It changes the one arrangement that was actually tried on the owner's hand.
- A fold flips a tail over. So the palm pad then has to be mounted the same way round as the finger pads (the wide-tail sheet against the glove) **[src: README]**.
- It has not been tried **[src: README]**.

### 4.6 The thumb still needs a mirror pair, turned 42 degrees

The thumb is different. Its tail runs on along the thumb's base bone, so it crosses the wrist about 42 degrees off the arm's own axis, coming from the thumb side. A right thumb arrives from one side of the board; a left thumb arrives from the other. A flat tail cannot swing round to the far side, so one socket cannot serve both.

So there are two thumb sockets, **TL** and **TR**, exact mirror images, each turned 42 degrees to face the way its tail arrives. A right hand uses TL; a left hand uses TR. The other one stays empty. That is why the board has seven pairs for a hand that needs six **[src: README; `out/forearm_report.txt` section 4; `fab/fit-forearm.txt` (turned 41.9 degrees)]**.

The thumb tail also lies across the finger tails' stack **[src: `fab/fit-forearm.txt`]**.

### 4.7 Top face and underside

The top face is the face away from the arm. The underside lies against the arm.

- **Top:** the seven drive sockets and the module. These are the things fingers must get at: latches to work, tails to push in, a USB cable. No chips are on the top face **[src: README]**.
- **Underside:** the seven sense sockets, the four drivers (under the module), the four muxes, all 65 resistors and all 9 capacitors. The top face has only the seven drive sockets and the module **[src: `plan.json`]**.

Why the sense sockets are underneath: each sensor pad's two tails come up the same path, one lying on the other. The drive tail goes into a socket on top. The sense tail slides *under* the board into a socket just behind it. The fit file says these sense tails run under the board from the wrist-side edge, up to about 55 mm, so the bracelet must leave that gap open **[src: `fab/fit-forearm.txt`; section 4.12]**. Fourteen sockets on one face would not fit.

### 4.8 Getting 32 drive lines to seven sockets

Every one of the 32 drive lines must reach every drive socket. On this board that job turned out simpler than on the hand board, and the reason is worth understanding.

First, the facts **[src: README]**:

- **On the top face**, the 32 lines run **pad to pad** down the column: R1, R2, R3, R4, then PA. A socket's 32 contacts are on one side of it; the same 32 lines pass straight on to the next socket's contacts. In the top-left picture of `plan-layers.png`, that is the green band down the middle.
- **From PA**, the lines go down on the **inner layers** to the four driver chips under the module.
- **From there**, they go **up the left side** on the inner layers, under the ends of the finger sockets, to **TR**, and then across to **TL**.

Why can the inner layers run under the sockets? A socket's pads are soldered onto the *surface* of the board. A part that attaches that way is **surface-mount**. Nothing about a surface-mount socket reaches through the board, so below it the inner layers are empty and can carry wires. (A part with legs through holes, or a via, blocks every layer at its spot. The earlier hand board needed a row of 32 vias under almost every socket, and those vias were the main obstacle to the wiring.) On this board the THD0515 sockets are surface-mount, and so is every other part except the module, whose header holes are the only through holes **[src: `plan.json`: only A1 has through holes]**. Vias are placed under only three sockets, PA, TL and TR, where the lines change layer **[src: `parts.py`, `VIA_SOCKETS`]**.

The cost: the inner drive lines cut strips out of both planes. The strip up the left side to the thumb sockets is the long one. The sense lines of R1 and R3 cross it on the underside, with no plane under them there **[src: `hardware/forearm-board/fab/plan-layers.png`]**.

The two inner layers in `plan-layers.png` show this: a block of lines at the thumb end, and a column down the left to the driver chips.

### 4.9 The sense side

Each socket's sense lines make the same short trip on the underside **[src: README]**:

socket → through a row of eight pulldowns → into one side of a mux at the board's edge → the mux output goes to its ADC leg on the module.

The left and right halves are near mirror images. Four of the 64 lines make one short hop to the top face (8 vias in all); the rest never leave the underside. The longest sense line is 57 mm and the shortest 11 mm **[calc]**. In the bottom-right picture of `plan-layers.png` they are the blue lines.

### 4.10 Why contact order is a lookup table

You might expect contact 1 of every socket to be drive line 1, contact 2 to be drive line 2, and so on. On this board that is **not** true, on purpose.

Picture two sockets facing each other, joined by 32 parallel wires. Contact 1 of one can land on contact 32 of the other. To "fix" that, all 32 wires would have to cross over each other, which needs vias and room.

But the electronics do not care. Any contact may be driven by any driver output, and any sense line may land on any channel of its mux, as long as each taxel ends up with its own unique (drive line, mux, channel) combination. The firmware can untangle the order with a table at no cost, and the layout program is free to choose whatever order lets the wires run without crossing.

The result is written out as a **lookup table**: for each socket contact, which driver output or mux channel it really is. For this board that is `hardware/forearm-board/pinmap.json`, and `taxel_map.json` holds one table per hand **[src: README]**. Firmware reads them through `gen_map.py` (section 3.1).

### 4.11 Mounting holes: in the corners, not the centre

The board has four 3.2 mm mounting holes (for M3 screws), one in each corner **[src: README]**. A **mounting hole** is a hole to fix the board down with a screw.

Why corners: the palm tail runs down the centre line on both faces. A hole or a post there would be under it. The fit check also confirms every hole is at least 1.5 mm from every socket and the module **[src: `fab/fit-forearm.txt`]**.

### 4.12 The bracelet, and the one stock pad

**Bracelet.** Two printed parts hold the board on the back of the forearm just below the wrist **[src: `hardware/bracelet/README.md`]**:

- A **tray**, 76.8 x 115.4 x 7.6 mm. The board sits on four posts, 4 mm above the tray's floor, so there is room for the sense sockets and the sense tails underneath (whether 4 mm is enough with four sense tails stacked there is not known). The wrist end is open: every tail enters there. Four lugs take two 20 mm straps.
- A **tail guide bar**, 58 x 5.1 x 4 mm, at the wrist end, screwed down through the board (two M3 x 12 screws into nuts under the tray). Its middle is raised 1.8 mm, so the drive tails pass under it and are kept from lifting, and it clears the corners of the thumb sockets. It guides; it does not clamp **[est]**. The first version would have sat on those corners; that was found by checking against the board plan, not by a print.

Assembly order, untried: plug in the sense tails first with the board out of the tray, because their sockets are underneath; then screw the board into the tray, plug in the drive tails on top, and fit the guide bar last.

It was drawn from the board's files. It has never been printed or worn, and no arm was measured. The underside is flat and a forearm is not; a strip of foam or fabric under the tray is the plan.

**The stock pad.** The original FlexiTac design has its own ready-made sensor pad: 32 drive lines by 12 sense lines **[src: `docs/reference-notes.md`]**. Call it a **stock pad**. The forearm board's palm pair PA is the same pair of socket sizes the stock reader uses (32 on top, 16 underneath), so one stock pad plugs in there, through the extender boards and cables already bought **[src: firmware README]**. But the board has only one 16-contact sense socket, so it reads **one** stock pad at a time. Reading both SO-101 gripper fingers at once needs the hand board or a second forearm board **[src: README, firmware README]**.

### 4.13 What the earlier hand board did, and why this one does not need it

Only for comparison, so the old files make sense:

- *Knuckle pockets* (notches in the top edge to clear the knuckles in a fist). The forearm board is not on the hand, so it has no knuckles to clear. Its outline is a plain rectangle.
- *Palm muxes on the top face, with the palm corners drawn by hand.* They were there because the palm sockets sat in two board corners with no room underneath. There is now one palm socket, on the centre line, and no chips on the top face.
- *Twinned routing* (routing a left-side wire and its mirror image together). The forearm board's halves are only near mirror images (section 4.9), and its drive wiring is much simpler (section 4.8).
- *Two stock pads.* That needed two palm sockets. This board has one.

---

## Part 5. What the checks do and do not prove

All the checks below run on design files. None touches a real part or a real arm. `./build.sh` in `hardware/forearm-board/` redoes all of them (a few minutes) **[src: README]**.

### 5.1 The fit simulation (passes)

`fit_forearm.py` takes the socket positions and outline from `sym.py` and lays them against the computer model of a hand and wrist. It writes `fab/fit-forearm.txt`, which reports 46 checks passing, for both hands **[src: README and that file]**.

What it checks, with its limits **[src: `fab/fit-forearm.txt`]**:

| Check | Limit | Worst result |
|---|---|---|
| Each finger tail's sideways offset from its socket's centre line | 2.0 mm [est] | 1.22 mm |
| Each finger tail's angle off its socket's direction | 3.0 degrees [est] | 0.92 degrees |
| Spare tail with the hand in a fist and the wrist bent forward, worst case over a sweep of wrist radius, wrist angle and row position | 5.0 mm | 6.4 mm (left index), 7.6 mm (left middle) |
| Thumb and palm spare tail, same test | 5.0 mm | 13.4 mm (thumb), 11.0 mm (palm) |
| Top-face socket and module bodies apart from each other | 0.3 mm | 1.17 mm (R1 to TR) |
| Everything on the board; clear of the wrist-side clamp strip | on the board | all pass |
| Mounting holes from sockets and module | 1.5 mm | passes |

All results **[calc]**.

Tails as drawn (drive / sense): fingers 290 / 300 mm, palm 280 / 290 mm, thumb 200 / 210 mm. The pad generator's own 200 mm limit was lifted in `hardware/fpc/generate.py`, and all six pads pass the generator's own checks at these lengths **[src: README]**. Compare about 150 mm for a finger tail on the hand board **[src: `out/forearm_report.txt`, "150 mm today"]**. (That report is the earlier feasibility model, from before the board was drawn and with different rows; where it disagrees with the fit file, the fit file is current.)

What a pass means, and what it does not:

- **The hand is a model, not an arm.** The tail lines come from one photo of a right hand, continued in straight lines across a wrist that was not measured **[src: README]**.
- **The wrist allowance is an estimate:** 18 mm from the bending axis to the skin and 70 degrees of bend **[est: `out/forearm_report.txt`]**.
- **The left hand is the right hand mirrored.** There is no photo or measurement of a left hand **[src: README]**.
- **Wrist bent forward is checked. Wrist bent back is not.** With the hand flat and the wrist bent back, tens of millimetres of every tail have to bow up or slide. The fit file says about 85 mm more than the path (the earlier model said about 79 mm) **[calc: `fab/fit-forearm.txt`]**.
- **The tight ones.** The smallest spares are the left index finger at 6.4 mm and the left middle finger at 7.6 mm, against a 5.0 mm limit that is itself an estimate.
- **Stacked tails are not modelled** (section 4.3).
- **The palm fold has not been tried** (section 4.5).
- **Nothing here says whether a rigid 58 x 112.5 mm board is comfortable there**, or whether the straps hold it still when the wrist bends **[src: `hardware/bracelet/README.md`]**.

### 5.2 The checks on the board file

| Check | What it covers | Result |
|---|---|---|
| KiCad rule check (**design rule check, DRC**), 0.15 mm clearance | Shorts, clearances, distance to the board edge, every net connected | 0 errors, 0 unconnected pads. Warnings: 175 "isolated copper", 1 "dangling track" |
| Planes at 0.5 mm minimum width | That ground and 3.3 V each stay in one piece | Each stays in one piece |
| `verify.py` | Every functional connection by chip leg name, read back from the saved board; chip footprints against KiCad's library | 86 checks pass |
| `check_pads.py` | That every pad contact reaches its own (driver output, mux, channel) in all four seatings of a tail, on both hands; socket sizes; faces; a stock pad in PA | 95 checks pass; 1,648 taxels on each hand |
| Firmware simulation (`firmware/flexitac_compat/test/run_sim.sh`) | The scan table against this board's `pinmap.json` and `taxel_map.json` | All cases pass |

**[src: README; `fab/drc-report.txt`, `fab/verify-log.txt`, `fab/pad-check-log.txt`]**

What each does **not** cover **[src: README]**:

- The rule check does not cover part bodies (courtyard checks are off) or anything electrical.
- The planes check does not cover current capacity or return paths.
- `verify.py` does not check that the datasheet pin tables typed into it are right for the parts bought.
- `check_pads.py` does not check which way round a tail really seats, or anything mechanical.
- The firmware simulation is not hardware.

**What the warnings are.** A plane is poured as one sheet, but traces and vias cutting through it can leave a small piece with no connection to the rest. KiCad calls that **isolated copper** (175 here). A **dangling track** is a trace with one end that touches nothing (1 here). None leaves anything unconnected: the report says 0 unconnected pads. This document has not traced each warning to its cause.

**Why a plane check was added.** A plane that looks connected can hang together by a sliver of copper thinner than a factory can etch. So the board is refilled with a 0.5 mm minimum width and the build fails if a plane falls apart.

These checks prove the *drawing* is self-consistent. They do not prove a real socket fits its footprint, that the board fits an arm, or that the circuit reads pressure.

### 5.3 What has not been checked by anything

- **An arm.** No arm has been near it (section 5.1).
- **The tails as a stack, the long tails across a bending wrist, and the palm fold.** The bracelet has a guide bar, nothing more; slack when the wrist bends back is not designed.
- **How much of the planes is left.** The plane check only proves each plane is in one piece. The long strip up the left side takes a lot out of both planes, and the R1 and R3 sense lines cross it with no plane under them. What that does to noise, return paths or current is not checked.
- **Real parts.** `fab/` holds 1:1 prints of the board, but nothing tells me one has been laid against a real socket or module.
- **Any electrical behaviour:** settling time, noise, the pulldown value (`docs/velostat-test.md`).
- **Firmware on real hardware.** It exists and passes a computer simulation, but it has never run on the module, a board or a pad.
- **Prices, stock and lead times.** None checked. The README also lists "no assembly quote".
- **The factory.** The board has fine-pitch parts on both faces, and no fab has been asked whether it will make the 290 to 300 mm tails. No Gerbers (the files a factory needs) are exported, on purpose.
- **The bracelet.** Never printed or worn; 4 mm under the board may be too little once four sense tails are stacked there; the printer tolerances are guesses.
- **Static.** A spark from a fingertip can destroy a chip if it lands on a contact wired to it. Small parts at connectors that soak up such a spark are **static protection** (also "ESD protection"). This board has none: the parts list has no such parts **[src: `fab/bom.csv`]**.

---

## Part 6. State in one place

| Board | Where | State |
|---|---|---|
| **Forearm board** | `hardware/forearm-board/` | Drawn 2026-11-24. Fully routed, rule check clean, audits pass. Design files only. **Not ready to order** |
| **Bracelet** | `hardware/bracelet/` | Modelled. Never printed or worn |
| **Earlier hand board** | `hardware/glove-board/` | Complete on paper, kept. Still the only board that reads two stock pads |
| **Older right-hand board** | `hardware/glove-board-right/` | Superseded |
| **Bench board** | `hardware/rev1-reader/` | Dropped |

The forearm board, item by item:

| Thing | State |
|---|---|
| Socket positions, outline, module, holes (`sym.py`) | Generated from the glove model. Proposed |
| Placement and routing (`parts.py`, `plan.py`) | Done; every connection routed |
| Fit simulation, both hands | 46 checks pass. Left hand is a mirrored right hand; wrist numbers are guesses |
| KiCad rule check | 0 errors, 0 unconnected; 175 isolated copper, 1 dangling track |
| Connection audit (`verify.py`) | 86 checks pass |
| Pad audit (`check_pads.py`) | 95 checks pass, 1,648 taxels each hand |
| Lookup tables for firmware | Written: `pinmap.json`, `taxel_map.json` |
| Firmware | Written, checked in simulation, compiles for the STM32. Never run on hardware |
| Parts list | `fab/bom.csv`. No prices, stock or lead times |
| Built, measured, ordered | **No** |

**Why it is still not ready to order:**

1. Nothing has been built or measured. Every number in this document is [src], [calc] or [est].
2. No arm has been near it. The tail lines come from one photo of a right hand, continued across a wrist that was not measured.
3. Seven stacked tails, 290 to 300 mm long tails and wrist-bent-back slack are not designed or modelled.
4. The palm fold has not been tried.
5. The pulldown value is open.
6. No quote, price or lead time; no factory review.
7. Firmware has never run on the STM32.

`build.sh` deliberately does not export the files a factory would need **[src: README]**.

---

## Part 7. What was given up by moving, and what happens next

### 7.1 What was given up

- **One stock pad instead of two.** One 16-contact sense socket means one SO-101 finger pad at a time (section 4.12).
- **Tails about twice as long.** 290 to 300 mm for fingers against about 150 mm **[calc]**. They are harder to make and to manage, and no factory has been asked.
- **Stacked tails.** Seven tails lie on top of each other and on the sockets in front (section 4.3).
- **Slack to manage** when the wrist bends back, which has no design yet.
- **A changed palm route**, with one new fold.

What was gained: no rigid plate on the back of the hand, one fewer mux, one fewer 32-contact socket, one fewer 16-contact socket, 16 fewer pulldowns, no pockets, no top-face chips, and mounting holes.

### 7.2 What happens next

1. **Print the bracelet** (`hardware/bracelet/`) and see how the board and the sockets sit in it. Nothing has been printed.
2. **The Velostat test**, in `docs/velostat-test.md`, to settle the pulldown value.
3. **The test pattern** (`TEST_PATTERN 1` in the firmware) when the STM32 arrives: a moving bar sent with no board attached, to check USB, the frame format and the host software **[src: firmware README]**.
4. **A real arm check before ordering**: measure a wrist and lay the tails and board on it, because the fit so far is a simulation.

---

## Glossary, in the order taught

| Term | Plain meaning |
|---|---|
| Resistance | How badly something conducts electricity |
| Velostat | The plastic film whose resistance drops when squeezed |
| Voltage | The "push" of electricity; this board runs at 3.3 V |
| Current | How much electricity actually flows |
| Taxel | One pressure-measuring spot |
| Sensor pad | One of the six pressure-sensing sheets on the glove (not a copper pad) |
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
| Placement, routing | Deciding where parts go; deciding where traces go |
| Tail | The contact strip at the end of a sensor pad's sheet |
| FFC / FPC socket | The flat latching socket a tail plugs into |
| Socket pair | A drive socket and the sense socket behind it; the board has seven |
| R1 to R4, PA, TL, TR | The seven pairs: four finger rows, palm, thumb left, thumb right |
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
| Rows | The four finger sockets standing one behind another down the arm |
| Mirror line | The line down the middle of the board that a left hand is flipped about |
| Mirror pair | Two copies of one socket, one each side, only one used per hand (the thumb sockets TL and TR) |
| Fold | The one new 45 degree bend the palm tail needs |
| Surface-mount | A part soldered onto the board's surface, with nothing through it |
| Lookup table | The list saying which contact is really which line (`pinmap.json`, `taxel_map.json`) |
| Mounting hole | A hole for fixing the board down |
| Bracelet | The 3D-printed tray and bar, with straps, that hold the board on the forearm |
| Stock pad | The original FlexiTac design's own ready-made sensor pad |
| Fit simulation | The check of the layout against the hand and wrist model |
| KiCad | The PCB design program the board file is made for |
| Router | A program that finds trace paths |
| Design rule check (DRC) | KiCad's check of gaps, widths and connections |
| Isolated copper | A piece of a plane cut off from the rest of its net |
| Dangling track | A trace end that leads nowhere |
| Static protection (ESD protection) | Parts at connectors that soak up a spark from a hand |
