// Prints the index maps so check_map.sh can compare them with hardware/rev1-reader/pinmap.json.
#include <stdio.h>
#include "../scan_map.h"
int main(void) {
  for (int sc = 1; sc <= 32; sc++) {
    uint32_t w = drive_word(sc); int bit = 0; while (!((w >> bit) & 1)) bit++;
    printf("%d %d %d %d\n", sc, bit, column_for(sc, 0), column_for(sc, 1));
  }
  for (int r = 0; r < 12; r++) printf("row %d %d %d\n", r, mux_channel_for(r, 12, 4, 0), mux_channel_for(r, 12, 4, 1));
  return 0;
}
