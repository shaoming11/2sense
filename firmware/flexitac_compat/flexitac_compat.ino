// touchy: firmware for the WeAct STM32G431CBU6 on the hand-wired forearm board (hardware/forearm-board-wired/).
//
// Two jobs, one scan loop:
//   MODE_GLOVE  one hand's six pads. Frame: 0xAA 0x55, then 56 x 32 bytes, row by row.
//               Rows: thumb 0-7, index 8-15, middle 16-23, ring 24-31, little 32-39, palm 40-55 (a row is a sense line).
//               Columns: the pad's drive lines (32 on a long finger pad, 28 on the little finger's, 25 on the palm; the rest stay 0).
//   MODE_STOCK  one stock FlexiTac pad (12 x 32) on the palm socket PA, in the stock format, so PyFlexiTac
//               (`pip install flexitac`) and lerobot_tactile can read it: 0xAA 0x55, then 12 * 32 bytes.  [src: PyFlexiTac sensor.py]
//               The board has one palm socket pair, so one stock pad.
//
// Which driver output and which mux channel a socket contact is comes from board_map.h, which gen_map.py writes from
// the board's pinmap.json. Re-run gen_map.py after every board build.
//
// STATUS: UNTESTED ON HARDWARE. It compiles for the STM32 (core 3.1.0, see README.md). The scan logic is
// checked on a computer by test/run_sim.sh. Start with TEST_PATTERN 1, which needs only the STM32 board and a USB cable.

#include "scan_map.h"

// ------------------------------------------------------------------ settings you may change
#ifndef TEST_PATTERN
#define TEST_PATTERN      0     // 1: send a moving test picture and do not touch the board at all
#endif
#ifndef MODE
#define MODE              MODE_GLOVE        // MODE_GLOVE or MODE_STOCK
#endif
#ifndef HAND
#define HAND              HAND_RIGHT        // HAND_RIGHT or HAND_LEFT (glove mode)
#endif
#ifndef LEFT_FLIP
#define LEFT_FLIP         1     // 1: reorder a left-hand frame so row r / column c of a pad is the same place on the hand as on the right hand
#endif
#define SETTLE_DRIVE_US   30    // wait after switching the drive line  [est, to be tuned on the bench]
#define SETTLE_MUX_US     10    // wait after switching the mux channel [est, to be tuned on the bench]

// Everything about how the pads are plugged in. The simulator changes this before calling setup().
ScanConfig cfg = {
  MODE, HAND, LEFT_FLIP,
  // Glove: one flag per tail, in the order thumb, index, middle, ring, little, palm. 1 = that tail is seated the other way
  // round (its pin 1 on the socket's last contact). Not known until a pad is mounted: press one corner of the pad and see
  // where the picture lights up. A wrong sense flag mirrors that pad's picture top to bottom. A wrong drive flag mirrors
  // a long finger pad left to right; on the little finger's pad and the palm it leaves dark columns and scrambles the rest.
  { 0, 0, 0, 0, 0, 0 },         // driveRev
  { 0, 0, 0, 0, 0, 0 },         // senseRev
  // The stock pad (on the palm socket PA): row offset, rows reversed, columns mirrored.
  // rowOffset: the stock sense tail has 12 contacts and the socket 16. 4 = it sits against the far wall, as on the stock
  // reader [src: PyFlexiTac template.ino, MUX_CHANNEL_OFFSET 4]; 0 = against the near wall. If rows are missing at one edge, change it.
  { 4, 0, 0 },
};

// ------------------------------------------------------------------ pins  [src: hardware/forearm-board-wired/pinmap.json, fab/verify-log.txt]
static const uint32_t PIN_SEL[4]   = { PA0, PA1, PA4, PA5 };  // mux select S0..S3, shared by all four muxes
static const uint32_t PIN_SR_CLK   = PB3;                     // 74HC595 shift clock
static const uint32_t PIN_SR_DATA  = PB5;                     // 74HC595 serial data
static const uint32_t PIN_SR_LATCH = PB7;                     // 74HC595 output latch (RCLK)
static const uint32_t PIN_SR_OE    = PB9;                     // 74HC595 output enable, active low, pulled up on the board
static const uint32_t PIN_MUX[NMUX] = MUX_ADC_PINS;           // each mux's output

static uint8_t frame[2 + GLOVE_ROWS * TOUCHY_COLS];           // header + the largest frame (the glove's)
static int tableProblems = 0;

#if !TEST_PATTERN
static void driveBit(int bit) {                // make only that driver output high. -1: all low
  uint32_t w = bit < 0 ? 0 : (uint32_t)1u << bit;
  for (int b = 31; b >= 0; b--) {              // MSB first: the last bit clocked is bit 0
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
  tableProblems = build_table(&cfg);           // 0 unless the settings above contradict the board
#if !TEST_PATTERN
  analogReadResolution(12);
  for (int i = 0; i < 4; i++) pinMode(PIN_SEL[i], OUTPUT);
  pinMode(PIN_SR_CLK, OUTPUT); pinMode(PIN_SR_DATA, OUTPUT); pinMode(PIN_SR_LATCH, OUTPUT);
  digitalWrite(PIN_SR_CLK, LOW); digitalWrite(PIN_SR_LATCH, LOW);
  driveBit(-1);                                // all drive lines low before the outputs are switched on
  pinMode(PIN_SR_OE, OUTPUT); digitalWrite(PIN_SR_OE, LOW);   // the board holds OE high until now
  for (int m = 0; m < NMUX; m++) if (MUX_USED[m]) pinMode(PIN_MUX[m], INPUT_ANALOG);
#endif
}

void loop() {
  const int rows = frame_rows(&cfg), n = rows * TOUCHY_COLS;
  uint8_t *px = frame + 2;
#if TEST_PATTERN
  static uint8_t t = 0; t++;
  for (int r = 0; r < rows; r++)
    for (int c = 0; c < TOUCHY_COLS; c++)      // a bright bar sweeping across, plus a faint row gradient
      px[r * TOUCHY_COLS + c] = (uint8_t)(((c == (t / 4) % TOUCHY_COLS) ? 200 : 0) + (r % 12) * 2);
  delay(10);
#else
  for (int i = 0; i < n; i++) px[i] = 0;       // cells no pad line reaches stay 0
  // One pass over the 32 driver outputs reads every pad: they share the drive lines.
  for (int bit = 0; bit < 32; bit++) {
    driveBit(bit);
    delayMicroseconds(SETTLE_DRIVE_US);
    for (int ch = 0; ch < 16; ch++) {
      int any = 0;
      for (int m = 0; m < NMUX; m++) if (OFFS[m][ch][bit] != NONE) any = 1;
      if (!any) continue;                      // nothing plugged in reads this channel on this line
      selectChannel(ch);
      delayMicroseconds(SETTLE_MUX_US);
      for (int m = 0; m < NMUX; m++) {
        uint16_t o = OFFS[m][ch][bit];
        if (o != NONE) px[o] = (uint8_t)(analogRead(PIN_MUX[m]) >> 4);     // 12 bit -> 8 bit
      }
    }
  }
#endif
  Serial.write(frame, 2 + n);                  // the whole frame in one go
}
