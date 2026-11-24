// Prints the firmware's raw tables and its composed scan table, so check_map.sh can compare them with the board's
// pinmap.json and with taxel_map.json (which check_pads.py works out by a different route).
#include <stdio.h>
#include "../scan_map.h"
int main(void) {
  static const char *SK[NSOCK] = { "R1", "R2", "R3", "R4", "PA", "TL", "TR" };
  for (int s = 0; s < NSOCK; s++) {
    for (int k = 0; k < 32; k++) printf("drive %s %d %d\n", SK[s], k + 1, DRIVE_BIT[s][k]);
    for (int k = 0; k < SENSE_N[s]; k++) printf("sense %s %d %d %d\n", SK[s], k + 1, SENSE_MUX[s][k], SENSE_CH[s][k]);
  }
  for (int hand = 0; hand < 2; hand++) {
    ScanConfig c = { MODE_GLOVE, (uint8_t)hand, 0, {0}, {0}, { 0, 0, 0 } };
    printf("problems %d %d\n", hand, build_table(&c));
    for (int m = 0; m < NMUX; m++) for (int ch = 0; ch < 16; ch++) for (int b = 0; b < 32; b++)
      if (OFFS[m][ch][b] != NONE) printf("taxel %d %d %d %d %d\n", hand, m, ch, b, OFFS[m][ch][b]);
  }
  return 0;
}
