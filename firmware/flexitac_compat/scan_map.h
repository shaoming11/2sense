// The scan table for the touchy forearm board. Plain C, no Arduino calls, so it is compiled and tested on a
// computer (test/run_sim.sh) as well as on the STM32.
//
// One table serves every mode: OFFS[mux][channel][shift bit] = which byte of the frame that reading belongs to, or NONE.
// The scan loop is the same for a glove and for stock pads; only how the table is filled differs.
//
// Four separate things go into the table, kept apart on purpose:
//   1. the board: which driver output / mux channel each socket contact is       -> board_map.h, from pinmap.json
//                 (a socket's sense contacts may sit on different muxes: the palm socket's 16 are split over two)
//   2. the pad:   which line of the pad each tail pin carries                    -> board_map.h, from pinout.csv
//   3. seating:   whether a tail went into its socket pin 1 to contact 1 or the other way round   -> the "rev" flags
//   4. the hand:  a left-hand pad is the same pad turned half a turn. Compared with the right hand, the lines stacked along
//                 the edge the tails leave (drive lines on a finger pad, sense lines on the palm) then run the other way on
//                 the hand; the other set does not. LEFT_FLIP reverses just that set in the frame (see README). [calc, untested]
#ifndef TOUCHY_SCAN_MAP_H
#define TOUCHY_SCAN_MAP_H
#include <stdint.h>
#include "board_map.h"

#define TOUCHY_COLS   32
#define GLOVE_ROWS    56                 // thumb 8, index 8, middle 8, ring 8, little 8, palm 16
#define STOCK_ROWS    12                 // one stock FlexiTac pad: 12 sense lines (it plugs into the palm socket PA; the board has room for one)
#define NONE          0xFFFF

enum { MODE_GLOVE = 0, MODE_STOCK = 1 };

typedef struct {
  uint8_t mode;                          // MODE_GLOVE or MODE_STOCK
  // glove
  uint8_t hand;                          // HAND_RIGHT or HAND_LEFT
  uint8_t leftFlip;                      // 1: in a left-hand frame, row r / column c of a pad is the same place on the hand as on the right hand
  uint8_t driveRev[NPAD], senseRev[NPAD];        // per pad (frame order): 1 if that tail is seated the other way round
  // the one stock pad, on the palm socket PA
  struct { uint8_t rowOffset, rowsReversed, colsMirrored; } stock;
} ScanConfig;

static uint16_t OFFS[NMUX][16][32];
static uint8_t  MUX_USED[NMUX];          // 1 if any reading of this mux goes into the frame
static const uint8_t GLOVE_ROW0[NPAD] = { 0, 8, 16, 24, 32, 40 };       // first frame row of each pad

static inline int frame_rows(const ScanConfig *c) { return c->mode == MODE_GLOVE ? GLOVE_ROWS : STOCK_ROWS; }

// Fills OFFS. Returns the number of problems: two readings claiming one (mux, channel, bit), or a contact that does not exist.
static int build_table(const ScanConfig *c) {
  int bad = 0;
  for (int m = 0; m < NMUX; m++) { MUX_USED[m] = 0; for (int ch = 0; ch < 16; ch++) for (int b = 0; b < 32; b++) OFFS[m][ch][b] = NONE; }
  if (c->mode == MODE_GLOVE) {
    int flip = c->hand == HAND_LEFT && c->leftFlip;
    for (int p = 0; p < NPAD; p++) {
      int sk = HAND_SOCKET[c->hand][p], t = PAD_TYPE[p], ns = PAD_SENSE_PINS[t];
      if (SENSE_N[sk] != ns) { bad++; continue; }
      for (int sp = 0; sp < ns; sp++) {
        int sl = PAD_SENSE_LINE[t][sp]; if (sl < 0) continue;
        int sc = c->senseRev[p] ? ns - 1 - sp : sp, m = SENSE_MUX[sk][sc], ch = SENSE_CH[sk][sc];
        for (int dp = 0; dp < 32; dp++) {
          int dl = PAD_DRIVE_LINE[t][dp]; if (dl < 0) continue;
          int bit = DRIVE_BIT[sk][c->driveRev[p] ? 31 - dp : dp];
          int fd = flip && PAD_LEFT_FLIPS_DRIVE[t], fs = flip && !PAD_LEFT_FLIPS_DRIVE[t];
          int row = GLOVE_ROW0[p] + (fs ? PAD_NSENSE[t] - 1 - sl : sl), col = fd ? PAD_NDRIVE[t] - 1 - dl : dl;
          if (OFFS[m][ch][bit] != NONE) bad++;
          OFFS[m][ch][bit] = (uint16_t)(row * TOUCHY_COLS + col); MUX_USED[m] = 1;
        }
      }
    }
  } else {
    const int sk = SK_PA;
    for (int r = 0; r < STOCK_ROWS; r++) {
      // as on the stock reader: row r of the pad is the sense socket's contact r + offset (0 or 4); reversed = tail the other way round
      // (the socket's 16 contacts are on two muxes: the table is per contact, so that needs no special case)
      int sc = (c->stock.rowsReversed ? STOCK_ROWS - 1 - r : r) + c->stock.rowOffset;
      if (sc >= SENSE_N[sk]) { bad++; continue; }
      int m = SENSE_MUX[sk][sc], ch = SENSE_CH[sk][sc];
      for (int k = 0; k < 32; k++) {                 // column k of the pad is the drive socket's contact k, or 31 - k if mirrored
        int bit = DRIVE_BIT[sk][c->stock.colsMirrored ? 31 - k : k];
        if (OFFS[m][ch][bit] != NONE) bad++;
        OFFS[m][ch][bit] = (uint16_t)(r * TOUCHY_COLS + k); MUX_USED[m] = 1;
      }
    }
  }
  return bad;
}
#endif
