// Builds the firmware with TEST_PATTERN 1 on a computer and checks the frame it sends: right header, right length,
// and no call that touches the board (any such call would not compile here: none of them is defined).
#ifndef TEST_PATTERN
#define TEST_PATTERN 1
#endif
#include <cstdint>
#include <cstdio>
#include <vector>
static std::vector<uint8_t> sent;
static void delay(int) {}
enum { PA0, PA1, PA2, PA4, PA5, PA6, PB3, PB5, PB7, PB9, PB14, PB15 };
struct SerialSim { void begin(long) {} void write(const uint8_t *b, size_t n) { sent.insert(sent.end(), b, b + n); } } Serial;
#include "../flexitac_compat.ino"
int main() {
  int bad = 0;
  for (int mode = 0; mode < 2; mode++) {
    cfg.mode = mode; sent.clear(); setup(); loop();
    size_t want = 2 + (mode == MODE_GLOVE ? 56 : 12) * 32;
    bool ok = sent.size() == want && sent[0] == 0xAA && sent[1] == 0x55;
    printf("%s test pattern, %s: %zu bytes\n", ok ? "ok  " : "FAIL", mode == MODE_GLOVE ? "glove 56 x 32" : "stock pad 12 x 32", sent.size());
    bad += !ok;
  }
  return bad;
}
