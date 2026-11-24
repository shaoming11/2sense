// Index maps for the touchy rev 1 reader board. Plain C, no Arduino calls, so it can be
// compiled and tested on a computer (see test/check_map.sh) as well as on the STM32.
//
// Facts used, with sources:
//  - Stock firmware column j is live when drive line SC(j+1) is high        [src: FlexiTac 32_16_fast.ino, schematic]
//  - Stock firmware row i reads mux channel i + MUX_CHANNEL_OFFSET (4)      [src: PyFlexiTac firmware/template.ino]
//  - On this board, shifting a 32 bit word MSB first puts bit k on SC(k+1)   [src: hardware/rev1-reader/pinmap.json]
//  - J1 pin n = SC n. J6 is mirrored: pin n = SC(33-n)                      [src: pinmap.json]
#ifndef TOUCHY_SCAN_MAP_H
#define TOUCHY_SCAN_MAP_H
#include <stdint.h>

#define TOUCHY_COLS 32

// The 32 bit word to shift out (MSB first) so that only drive line `sc` (1..32) is high.
static inline uint32_t drive_word(int sc) { return (uint32_t)1u << (sc - 1); }

// Which column of a pad's frame is live when drive line `sc` is high.
// mirrored = 0 for a pad on J1, 1 for a pad on J6 (or any drive tail that went in the other way round).
static inline int column_for(int sc, int mirrored) { return mirrored ? (TOUCHY_COLS - sc) : (sc - 1); }

// Which mux channel carries row `row` of a pad, given the pad's row offset and direction.
// reversed = 1 if the sense tail went in the other way round.
static inline int mux_channel_for(int row, int rows, int offset, int reversed) {
  return (reversed ? (rows - 1 - row) : row) + offset;
}
#endif
