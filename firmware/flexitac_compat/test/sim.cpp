// Runs the firmware's scan loop on a computer against a simulated reader board with two pads,
// and checks every byte of the frame it sends. Build and run with test/run_sim.sh.
//
// The simulated board follows hardware/rev1-reader/pinmap.json, not the firmware's own tables:
//  - four 74HC595 in a chain; after 32 clocks the LAST bit clocked is on SC1; outputs change on the latch
//  - OE high = all drive lines off
//  - mux channel = S3 S2 S1 S0; mux A is read on PA2, mux C on PA6
//  - pad A: drive tail in J1 (pin n = SC n), 12 pin sense tail on mux A channels 4..15
//  - pad B: drive tail in J6 (pin n = SC(33-n)), 12 pin sense tail on mux C channels 4..15
// A taxel reads its own (pad, row, column) code when its drive line is high, and 0 otherwise.
#include <cstdint>
#include <cstdio>
#include <vector>
enum { PA0, PA1, PA2, PA4, PA5, PA6, PB3, PB5, PB7, PB9, NPIN };
enum { LOW = 0, HIGH = 1, OUTPUT = 1, INPUT_ANALOG = 2 };
static int pin[NPIN]; static uint32_t shreg = 0, outputs = 0; static bool resolution12 = false;
static std::vector<uint8_t> sent;
static void pinMode(uint32_t, int) {}
static void delayMicroseconds(int) {} static void delay(int) {}
static void analogReadResolution(int b) { resolution12 = (b == 12); }
static void digitalWrite(uint32_t p, int v) {
  int was = pin[p]; pin[p] = v ? 1 : 0;
  if (p == PB3 && !was && v) shreg = (shreg << 1) | (uint32_t)pin[PB5];   // rising shift clock: data enters at SC1's end
  if (p == PB7 && !was && v) outputs = shreg;                             // rising latch
}
static int code(int pad, int row, int col) { return ((pad * 12 + row) * 32 + col) * 7 % 251 + 1; }   // 1..251, never 0
static int analogRead(uint32_t p) {
  if (pin[PB9]) return 0;                                                 // outputs disabled
  int ch = pin[PA0] | pin[PA1] << 1 | pin[PA4] << 2 | pin[PA5] << 3, pad = (p == PA2) ? 0 : (p == PA6) ? 1 : -1;
  if (pad < 0 || ch < 4) return 0;
  int row = ch - 4, v = 0;
  for (int sc = 1; sc <= 32; sc++) if (outputs >> (sc - 1) & 1) {         // bit k of the word is on SC(k+1)
    int tailPin = pad == 0 ? sc : 33 - sc;                                // which pin of the pad's drive tail this line reaches
    v += code(pad, row, tailPin - 1);                                     // tail pin n is the pad's column n-1
  }
  return (resolution12 ? v << 4 : v);
}
struct SerialSim { void begin(long) {} void write(const uint8_t *b, size_t n) { sent.insert(sent.end(), b, b + n); } } Serial;
#include "../flexitac_compat.ino"
int main() {
  pin[PB9] = 1;                                                           // the board's pull-up holds OE high at power-up
  setup(); loop(); loop();
  size_t rows = NUM_PADS * 12, n = 2 + rows * 32; int bad = 0;
  if (sent.size() != 2 * n) { printf("wrong length %zu, expected %zu\n", sent.size(), 2 * n); return 1; }
  for (int f = 0; f < 2; f++) {
    const uint8_t *fr = sent.data() + f * n;
    if (fr[0] != 0xAA || fr[1] != 0x55) { printf("frame %d: bad header\n", f); bad++; }
    for (size_t r = 0; r < rows; r++) for (int c = 0; c < 32; c++) {
      int want = code(r / 12, r % 12, c), got = fr[2 + r * 32 + c];
      if (got != want) { if (bad < 5) printf("frame %d row %zu col %d: got %d want %d\n", f, r, c, got, want); bad++; }
    }
  }
  printf(bad ? "%d wrong bytes\n" : "simulated board: 2 frames of %d x 32, every byte correct\n", bad ? bad : (int)rows);
  return bad ? 1 : 0;
}
