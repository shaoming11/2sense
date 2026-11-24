// touchy: FlexiTac-compatible firmware for the WeAct STM32G431CBU6 on the rev 1 reader board.
//
// It reads one or two stock FlexiTac pads (12 x 32) and sends frames in the stock format, so PyFlexiTac
// (`pip install flexitac`) and lerobot_tactile can read it:
//     0xAA 0x55, then rows * cols bytes, one byte per taxel, row by row      [src: PyFlexiTac sensor.py]
// With NUM_PADS 2 the two pads are stacked in one frame: rows 0-11 are pad A, rows 12-23 are pad B.
// Tell the host the shape: 12 x 32 for one pad, 24 x 32 for two.
//
// STATUS: UNTESTED. Written 2026-11-23 before any hardware existed. It compiles; nothing else is verified.
// Start with TEST_PATTERN 1, which needs only the STM32 board and a USB cable.
//
// Build: Arduino IDE or arduino-cli with the STM32duino core (STMicroelectronics:stm32), board
// "Generic STM32G4 series" / "Generic G431CBUx", USB support "CDC (generic 'Serial' supersede U(S)ART)".
// See README.md next to this file.

#include "scan_map.h"

// ------------------------------------------------------------------ settings you may change
#ifndef TEST_PATTERN
#define TEST_PATTERN      0     // 1: send a moving test picture and do not touch the reader board at all
#endif
#ifndef NUM_PADS
#define NUM_PADS          2     // 1 or 2
#endif
#define ROWS_PER_PAD      12    // stock pad: 12 sense lines
#define SETTLE_DRIVE_US   30    // wait after switching the drive line  [est, to be tuned on the bench]
#define SETTLE_MUX_US     10    // wait after switching the mux channel [est, to be tuned on the bench]

// Per pad: which ADC pin (which mux), and how its two tails sit in their sockets.
// Pad A: drive tail in J1, sense tail in J2 (mux A).  Pad B: drive tail in J6 (back), sense tail in J4 (mux C).
struct Pad { uint32_t adcPin; int rowOffset; int rowsReversed; int colsMirrored; };
static const Pad PADS[2] = {
  { PA2, 4, 0, 0 },   // offset 4: a 12 pin tail lands on mux channels 4..15, as on the stock board  [src: PyFlexiTac default]
  { PA6, 4, 0, 1 },   // J6 is the mirrored socket, so its columns run the other way
};
// If a picture comes out upside down or left-right swapped, flip rowsReversed or colsMirrored for that pad.
// If rows are missing at one edge, the 12 pin tail is sitting at the other side of its 16 pin socket: set rowOffset 0.

// ------------------------------------------------------------------ pins  [src: hardware/rev1-reader/pinmap.json]
static const uint32_t PIN_SEL[4]  = { PA0, PA1, PA4, PA5 };   // mux select S0..S3, shared by all four muxes
static const uint32_t PIN_SR_CLK  = PB3;                      // 74HC595 shift clock
static const uint32_t PIN_SR_DATA = PB5;                      // 74HC595 serial data
static const uint32_t PIN_SR_LATCH = PB7;                     // 74HC595 output latch (RCLK)
static const uint32_t PIN_SR_OE   = PB9;                      // 74HC595 output enable, active low, pulled up on the board

#define COLS       TOUCHY_COLS
#define FRAME_ROWS (NUM_PADS * ROWS_PER_PAD)
static uint8_t frame[2 + 2 * ROWS_PER_PAD * COLS];            // header + the largest frame

#if !TEST_PATTERN
static void driveLine(int sc) {                // sc 1..32: make only that drive line high. 0: all low
  uint32_t w = sc ? drive_word(sc) : 0;
  for (int b = 31; b >= 0; b--) {              // MSB first: the last bit clocked ends up on SC1
    digitalWrite(PIN_SR_DATA, (w >> b) & 1);
    digitalWrite(PIN_SR_CLK, HIGH);
    digitalWrite(PIN_SR_CLK, LOW);
  }
  digitalWrite(PIN_SR_LATCH, HIGH);            // copy the shift register to the outputs
  digitalWrite(PIN_SR_LATCH, LOW);
}

static void selectChannel(int ch) {
  for (int i = 0; i < 4; i++) digitalWrite(PIN_SEL[i], (ch >> i) & 1);
}

#endif

void setup() {
  Serial.begin(2000000);                       // USB serial: the number is ignored, kept to match the stock firmware
  frame[0] = 0xAA; frame[1] = 0x55;
#if !TEST_PATTERN
  analogReadResolution(12);
  for (int i = 0; i < 4; i++) pinMode(PIN_SEL[i], OUTPUT);
  pinMode(PIN_SR_CLK, OUTPUT); pinMode(PIN_SR_DATA, OUTPUT); pinMode(PIN_SR_LATCH, OUTPUT);
  digitalWrite(PIN_SR_CLK, LOW); digitalWrite(PIN_SR_LATCH, LOW);
  driveLine(0);                                // all drive lines low before the outputs are switched on
  pinMode(PIN_SR_OE, OUTPUT); digitalWrite(PIN_SR_OE, LOW);   // the board holds OE high until now
  for (int p = 0; p < NUM_PADS; p++) pinMode(PADS[p].adcPin, INPUT_ANALOG);
#endif
}

void loop() {
  uint8_t *px = frame + 2;
#if TEST_PATTERN
  static uint8_t t = 0; t++;
  for (int r = 0; r < FRAME_ROWS; r++)
    for (int c = 0; c < COLS; c++)             // a bright bar sweeping across each pad, plus a faint row gradient
      px[r * COLS + c] = (uint8_t)(((c == (t / 4) % COLS) ? 200 : 0) + (r % ROWS_PER_PAD) * 2);
  delay(10);
#else
  // One pass over the 32 drive lines reads both pads: they share the drive bus.
  for (int sc = 1; sc <= COLS; sc++) {
    driveLine(sc);
    delayMicroseconds(SETTLE_DRIVE_US);
    for (int r = 0; r < ROWS_PER_PAD; r++) {
      // Both pads normally use the same offset and direction, so one mux setting serves both.
      // If they differ, the mux is set again for the second pad.
      int chPrev = -1;
      for (int p = 0; p < NUM_PADS; p++) {
        int ch = mux_channel_for(r, ROWS_PER_PAD, PADS[p].rowOffset, PADS[p].rowsReversed);
        if (ch != chPrev) { selectChannel(ch); delayMicroseconds(SETTLE_MUX_US); chPrev = ch; }
        int col = column_for(sc, PADS[p].colsMirrored);
        px[(p * ROWS_PER_PAD + r) * COLS + col] = (uint8_t)(analogRead(PADS[p].adcPin) >> 4);   // 12 bit -> 8 bit
      }
    }
  }
#endif
  Serial.write(frame, 2 + FRAME_ROWS * COLS);  // the whole frame in one go
}
