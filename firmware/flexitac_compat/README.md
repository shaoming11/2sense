# FlexiTac-compatible firmware for the STM32

**Status: untested on hardware.** Written 2026-11-23, before the STM32 board arrived and with no reader board built. What has been checked is listed at the bottom.

This makes the WeAct STM32G431CBU6, plugged into the touchy rev 1 reader board (`hardware/rev1-reader/`), read one or two **stock FlexiTac pads** (12 x 32) and send the same data format as the original Arduino Nano firmware. The host software written for FlexiTac (PyFlexiTac, lerobot_tactile) can then read it.

## What it sends

`0xAA 0x55`, then one byte per sensing point, row by row **[src: PyFlexiTac `sensor.py`]**.

| `NUM_PADS` | Frame | Tell the host |
|---|---|---|
| 1 | 12 x 32 = 384 bytes | shape 12 x 32 (the default) |
| 2 | 24 x 32 = 768 bytes. Rows 0 to 11 are pad A, rows 12 to 23 are pad B | shape 24 x 32 |

Both pads come down one USB cable as one tall picture. In lerobot_tactile that is one sensor with `shape: [24, 32]`; in PyFlexiTac, `rows=24`. Both accept a shape setting **[src: `configuration_tactile_sensor.py`, `sensor.py`, read 2026-11-23]**; neither was run against this firmware.

## Where the pads plug in

| Pad | Wide tail (32 pin) | Narrow tail (12 pin, in a 16 pin socket) |
|---|---|---|
| A | J1, front | J2 |
| B | J6, back | J4 |

- The stock pad's narrow tail has 12 contacts and the socket has 16. The firmware assumes it lands on the last 12 (offset 4), as the stock firmware does **[src: PyFlexiTac `template.ino`, `MUX_CHANNEL_OFFSET 4`]**. If a picture is missing rows at one edge, set that pad's `rowOffset` to 0.
- J6 is wired in mirror image, so pad B's columns are reversed in the firmware. If a picture comes out flipped, change `colsMirrored` or `rowsReversed` for that pad at the top of the sketch.
- **Fit pulldown resistors only on the inputs in use:** 10k (the stock value) on R5 to R16 for J2 and R37 to R48 for J4 **[src: `hardware/rev1-reader/pinmap.json`]**.

## First test, with only the STM32 board

1. In `flexitac_compat.ino`, set `TEST_PATTERN` to 1. The board then sends a moving bar and ignores the reader board.
2. Build and load it (below).
3. Run PyFlexiTac's viewer with `rows` 24 and `cols` 32. A bar should sweep across both halves. That proves USB, the format and the host software, with no pads involved.

## Build and load

Needs the STM32 Arduino core, which is not the AVR core PyFlexiTac installs.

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

- The index tables agree with `hardware/rev1-reader/pinmap.json`.
- The scan loop is run against a simulated reader board with two pads, modelled from `pinmap.json` and not from the firmware's own tables. Every byte of the frame is checked, for one pad and for two.

## What is and is not verified

| | |
|---|---|
| Compiles for Generic G431CBUx with USB serial | yes (STM32 core 3.1.0) |
| Scan order, column mirroring, row offset, frame layout | yes, in simulation |
| USB shows up as a serial port on the real board | no |
| The ADC readings, settle times, noise | no |
| Frame rate | not measured. It uses plain `analogRead`, the slow way; lerobot records at 10 to 30 frames a second |
| Works with PyFlexiTac / lerobot_tactile | no, only read from their source |
| The reader board itself | not built |
