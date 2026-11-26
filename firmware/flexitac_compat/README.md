# Firmware for the forearm board

**Re-pointed 2026-11-25 to the hand-wired board (`hardware/forearm-board-wired/`).** Its tables are generated from that board's `pinmap.json`. Sockets are now logical: TH, IX, MD, RG, LT (thumb to little finger, headers J1 to J5) and PA (palm: J6, with sense 9 to 16 on J7), the same for both hands. Pad line n is taken to be soldered to D n / S n of its header, so the pin tables are the identity; the "tail reversed" flags mirror a pad across its whole header: drive line 1 on D32 instead of D1, sense line 1 on S8 (or S16 for the palm) instead of S1. For the palm (25 drive lines) and the little finger (28) that is not the same as starting from the other end of the pad's own lines; there is no flag for that, so wire those two as numbered. Where the text below speaks of tails, sockets R1 to R4, TL and TR, or `hardware/forearm-board/`, it describes the flat-cable board. Stock mode still builds and passes the simulation, but the hand-wired board has no socket for a stock pad. The left-hand reordering assumes a left pad is a right pad turned half a turn; for hand-made pads that depends on how they are made. Simulation passes and it compiles (31,896 bytes of 131,072 flash, 10,116 of 32,768 RAM **[src: arduino-cli output, 2026-11-25]**).

**Status: untested on hardware.** It compiles for the STM32. Re-pointed 2026-11-24 from the old hand board (`hardware/glove-board/`) to the forearm board (`hardware/forearm-board/`). The scan logic is checked on a computer against a simulated board (below). No STM32, board or pad has been near it. The earlier version of this sketch was for the dropped bench board and is gone; git has it.

This makes the WeAct STM32G431CBU6, plugged into the forearm board, read either **one hand's six glove pads** or **one stock FlexiTac pad**, and send the readings to the computer over the module's USB-C port as a serial port.

## What it sends

`0xAA 0x55`, then one byte per cell, row by row, 32 cells to a row **[src: PyFlexiTac `sensor.py` for the stock format]**.

| `MODE` | Frame | Tell the host |
|---|---|---|
| `MODE_GLOVE` | 56 x 32 = 1,792 bytes. Rows 0 to 7 thumb, 8 to 15 index, 16 to 23 middle, 24 to 31 ring, 32 to 39 little finger, 40 to 55 palm | shape 56 x 32 |
| `MODE_STOCK` | 12 x 32 = 384 bytes | shape 12 x 32 (PyFlexiTac's default) |

In glove mode a row is one sense line of a pad and a column is one of its drive lines. A long finger pad fills all 32 columns, the little finger's pad 28, the palm 25; the other cells stay 0. So 1,648 of the 1,792 bytes carry a reading **[calc]**.

The glove frame is the stock format with a different shape, so PyFlexiTac's viewer can show it as one tall picture (`rows=56`, `cols=32`). That was read from its source, not run. There is no frame counter, timestamp or checksum yet: the scan engine of design doc 4.9 (timer, DMA, CRC) is **not** in this version.

**Left hand (Proposed, [calc], not tried on a hand):** a left-hand pad is the same pad turned half a turn. Compared with the right hand, one of its two sets of lines then runs the other way on the hand and the other does not:

- finger and thumb pads: the 32 (or 28) drive lines, which are stacked along the finger, run base-to-tip where the right hand's run tip-to-base. The 8 sense lines keep their order across the finger;
- palm: the 16 sense lines run the other way. The 25 drive lines keep their order.

With `LEFT_FLIP 1` (the default) the firmware reverses just that one set per pad, so row r, column c of a pad is the same place on the hand for both hands. Set `LEFT_FLIP 0` for raw pad-line order. This follows from the pads' drawings (both tails leave the middle of one edge); which end of a finger column 0 actually is, on either hand, is not known until a pad is mounted.

## Settings (top of `flexitac_compat.ino`)

| Setting | Meaning |
|---|---|
| `MODE` | `MODE_GLOVE` or `MODE_STOCK` |
| `HAND` | `HAND_RIGHT` or `HAND_LEFT`: which six of the seven socket pairs are read. Right: palm PA, thumb TL, index to little R1 to R4. Left: palm PA, thumb TR, index to little R4 to R1 **[src: `pinmap.json` "hands"]**. The palm pair PA serves both hands |
| `cfg.driveRev`, `cfg.senseRev` | One flag per tail (thumb, index, middle, ring, little, palm): 1 if that tail went into its socket the other way round. **Not known until a pad is mounted.** Press one corner of a pad. A wrong sense flag mirrors that pad's picture top to bottom. A wrong drive flag mirrors a long finger pad left to right; on the little finger's pad it leaves 4 dark columns and on the palm 7, with the rest out of order **[calc: unused tail pins land on live contacts]**. So dark columns on those two pads mean "drive tail the other way round" |
| `cfg.stock` | The stock pad: `rowOffset`, `rowsReversed`, `colsMirrored` |
| `TEST_PATTERN` | 1: send a moving bar and never touch the board |

**Stock pad.** One pad plugs into the palm pair PA (32 pin socket on top, 16 pin underneath), through the extenders and cables already bought. The board has only this one 16 pin sense socket, so only one stock pad can be read; **both SO-101 fingers at once need the old hand board (`hardware/glove-board/`) or a second forearm board**. The 16 sense contacts of PA are split over two muxes (8 each); the firmware table is per contact, so nothing special is needed. The stock sense tail has 12 contacts and the socket 16; `rowOffset` 4 assumes it sits against the far wall as on the stock reader **[src: PyFlexiTac `template.ino`, `MUX_CHANNEL_OFFSET 4`]**. If a picture is missing rows at one edge, set it to 0. All 16 inputs of PA have a pulldown, so either position reads properly.

## Where the wiring comes from

Which driver output and which mux channel each socket contact is, is not fixed by design: the board's router assigns it. So nothing is typed in:

- `gen_map.py` writes `board_map.h` from `hardware/forearm-board/pinmap.json` (read back from the saved board) and from each pad's `pinout.csv`.
- **Run `python3 gen_map.py` after every forearm-board build.** `test/run_sim.sh` fails if `board_map.h` is out of date.
- `scan_map.h` builds one table from that: (mux, channel, driver output) to a byte of the frame. Glove and stock modes differ only in how the table is filled.

Four 74HC4067 muxes (U5 to U8), read on PA2, PA6, PB14 and PB15; PA3 is no longer used **[src: `pinmap.json` "adc"]**. A hand's six pads use all four. Select pins PA0, PA1, PA4, PA5 and driver pins PB3, PB5, PB7, PB9 are unchanged.

The thumb has its own pad design (`thumb`, 8 x 32, shorter tails). `gen_map.py` reads its `pinout.csv` like the others; its tables come out identical to the long finger pad's **[calc: compared in the generated `board_map.h`]**, but it is kept as its own type so a later change to the thumb pad flows through.

## First test, with only the STM32 board

1. Set `TEST_PATTERN` to 1.
2. Build and load it (below).
3. Run PyFlexiTac's viewer with `rows` 56 and `cols` 32 (or 12 x 32 in stock mode). A bar should sweep across. That proves USB, the format and the host software, with no board or pads involved.

## Build and load

Needs the STM32 Arduino core (installed on this computer 2026-11-24, version 3.1.0). On another computer:

```bash
arduino-cli core install STMicroelectronics:stm32 --additional-urls https://github.com/stm32duino/BoardManagerFiles/raw/main/package_stmicroelectronics_index.json
```

```bash
arduino-cli compile --fqbn "STMicroelectronics:stm32:GenG4:pnum=GENERIC_G431CBUX,usb=CDCgen" --output-dir build firmware/flexitac_compat
```

Loading over USB uses the chip's built-in loader: hold the BOOT0 button, tap reset (or plug in), release. Then, with `dfu-util` installed (`brew install dfu-util`):

```bash
dfu-util -a 0 -s 0x08000000:leave -D build/flexitac_compat.ino.bin
```

The loading step has not been tried. `flexitac-flash` from PyFlexiTac will not work here: it is written for AVR boards.

## Checks on a computer (no hardware)

```bash
firmware/flexitac_compat/test/run_sim.sh
```

- `board_map.h` is what `gen_map.py` makes from today's board files.
- All 288 socket contacts in the firmware's tables agree with `pinmap.json`.
- The glove scan table agrees with `hardware/forearm-board/taxel_map.json` for all 1,648 taxels of each hand. That file is worked out by `check_pads.py`, a different piece of code.
- The scan loop is run against a simulated board built from the contacts outward, which never reads the firmware's own table. Every byte of the frame is checked for: both hands; the left hand with and without the reordering (tested against its definition, which cannot show whether the definition is right about hands); all four seatings of the palm's and the little finger's tails on each hand; all twelve tails reversed; the stock pad on PA at row offsets 0 and 4, straight and reversed. Which pad is in which socket on each hand is typed into `sim.cpp` by hand from `pinmap.json`, not taken from the firmware.
- Two cases set a flag wrong on purpose and must be caught, and are.

## What is and is not verified

| | |
|---|---|
| Scan table, tail seating flags, left-hand flip, frame layout, both modes | yes, in simulation |
| Compiles for Generic G431CBUx with USB serial | yes (STM32 core 3.1.0, 2026-11-24): glove and stock modes (the mode is chosen at run time, so both builds are the same size) use 31,960 bytes of 131,072 flash and 10,116 of 32,768 RAM; the test pattern 22,936 bytes flash and 10,028 RAM **[src: arduino-cli output]** |
| `analogRead` on PA2, PA6, PB14 and PB15 with the generic G431CBUx variant | the core lists both as analog pins (`PB14` = `PIN_A13`, `PB15` = `PIN_A14`) with ADC1_IN5 and ADC2_IN15 **[src: installed core's `variant_generic.h` and `PeripheralPins.c`]**. Not run |
| USB shows up as a serial port on the real board | no |
| The ADC readings, settle times, noise | no |
| Frame rate | not measured. A glove frame is up to 2,048 plain `analogRead` calls **[calc: 32 x 16 x 4]**, the slow way |
| Works with PyFlexiTac / lerobot_tactile | no, only read from their source |
| The board itself | not built |
