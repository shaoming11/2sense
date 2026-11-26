// Runs the firmware's scan loop on a computer against a simulated forearm board with pads plugged in, and checks every
// byte of the frames it sends. Build and run with test/run_sim.sh.
//
// The simulated board is worked out here, from the contacts outward, and never looks at the firmware's scan table (OFFS):
//  - four 74HC595 in a chain; after 32 clocks the LAST bit clocked is bit 0; outputs change on the latch; OE high = all off
//  - mux channel = S3 S2 S1 S0; mux 0..3 (U5..U8) are read on PA2, PA6, PB14, PB15  [typed from hardware/forearm-board-wired/pinmap.json "adc"]
//  - which contact of which socket a driver output or mux channel reaches: DRIVE_BIT / SENSE_MUX / SENSE_CH (board_map.h,
//    compared with pinmap.json by check_map.sh)
//  - which pad is in which socket on each hand: typed below from pinmap.json "hands" (TH IX MD RG LT PA, the same on both hands), not taken from HAND_SOCKET
// A taxel reads its own (pad, sense line, drive line) code when its drive line is high, and 0 otherwise.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
enum { PA0, PA1, PA2, PA4, PA5, PA6, PB3, PB5, PB7, PB9, PB14, PB15, NPIN };
enum { LOW = 0, HIGH = 1, OUTPUT = 1, INPUT_ANALOG = 2 };
static int pin[NPIN]; static uint32_t shreg = 0, outputs = 0; static bool resolution12 = false;
static std::vector<uint8_t> sent;
static void pinMode(uint32_t, int) {}
static void delayMicroseconds(int) {} static void delay(int) {}
static void analogReadResolution(int b) { resolution12 = (b == 12); }
static void digitalWrite(uint32_t p, int v) {
  int was = pin[p]; pin[p] = v ? 1 : 0;
  if (p == PB3 && !was && v) shreg = (shreg << 1) | (uint32_t)pin[PB5];   // rising shift clock
  if (p == PB7 && !was && v) outputs = shreg;                             // rising latch
}
static int analogRead(uint32_t p);
struct SerialSim { void begin(long) {} void write(const uint8_t *b, size_t n) { sent.insert(sent.end(), b, b + n); } } Serial;
#include "../flexitac_compat.ino"

// ---- what is really plugged in (the truth the firmware's settings have to match)
struct Plug { int socket; int kind; int id; bool driveRev, senseRev; int stockOffset; };   // kind: PT_PALM / PT_THUMB / PT_FINGER_LONG / PT_FINGER_SHORT, or 99 = stock pad
static std::vector<Plug> plugs;
static const int STOCK = 99;
static int code(int id, int sl, int dl) { return ((id * 16 + sl) * 32 + dl) * 7 % 251 + 1; }   // 1..251, never 0
static const uint32_t MUXPIN[4] = { PA2, PA6, PB14, PB15 };

static int analogRead(uint32_t p) {
  if (pin[PB9]) return 0;                                                 // outputs disabled
  int m = -1; for (int i = 0; i < 4; i++) if (MUXPIN[i] == p) m = i;
  if (m < 0) return 0;
  int ch = pin[PA0] | pin[PA1] << 1 | pin[PA4] << 2 | pin[PA5] << 3, v = 0;
  for (const Plug &g : plugs) {
    for (int sc = 0; sc < SENSE_N[g.socket]; sc++) {
      if (SENSE_MUX[g.socket][sc] != m || SENSE_CH[g.socket][sc] != ch) continue;      // the contact this mux input comes from
      int sl;
      if (g.kind == STOCK) { int k = sc - g.stockOffset; if (k < 0 || k > 11) continue; sl = g.senseRev ? 11 - k : k; }   // 12 pin tail against one wall
      else { int n = PAD_SENSE_PINS[g.kind]; sl = PAD_SENSE_LINE[g.kind][g.senseRev ? n - 1 - sc : sc]; if (sl < 0) continue; }
      for (int dc = 0; dc < 32; dc++) {
        if (!(outputs >> DRIVE_BIT[g.socket][dc] & 1)) continue;          // this drive contact is high
        int dp = g.driveRev ? 31 - dc : dc;                               // the tail pin sitting on it
        int dl = g.kind == STOCK ? dp : PAD_DRIVE_LINE[g.kind][dp];
        if (dl >= 0) v += code(g.id, sl, dl);
      }
    }
  }
  return resolution12 ? v << 4 : v;
}

// ---- cases
static int failures = 0;
static const int KIND[6] = { PT_THUMB, PT_FINGER_LONG, PT_FINGER_LONG, PT_FINGER_LONG, PT_FINGER_SHORT, PT_PALM };   // thumb..little, palm
static const int NS[6] = { 8, 8, 8, 8, 8, 16 }, ND[6] = { 32, 32, 32, 32, 28, 25 }, ROW0[6] = { 0, 8, 16, 24, 32, 40 };
static const int RIGHT[6] = { SK_TH, SK_IX, SK_MD, SK_RG, SK_LT, SK_PA }, LEFT[6] = { SK_TH, SK_IX, SK_MD, SK_RG, SK_LT, SK_PA };   // thumb..little, palm: both hands use the same headers (pinmap.json "hands")

static int run(const char *name, const std::vector<int> &expect, bool mustFail = false) {
  sent.clear(); memset(pin, 0, sizeof pin); shreg = outputs = 0; pin[PB9] = 1;   // the board's pull-up holds OE high at power-up
  setup(); loop(); loop();
  size_t n = 2 + expect.size(); int bad = tableProblems;
  if (sent.size() != 2 * n) { printf("FAIL %s: wrong length %zu, expected %zu\n", name, sent.size(), 2 * n); failures++; return 1; }
  for (int f = 0; f < 2; f++) {
    const uint8_t *fr = sent.data() + f * n;
    if (fr[0] != 0xAA || fr[1] != 0x55) bad++;
    for (size_t i = 0; i < expect.size(); i++) if (fr[2 + i] != expect[i]) bad++;
  }
  bool ok = mustFail ? bad > 0 : bad == 0;
  printf("%s %s: %zu x 32%s\n", ok ? "ok  " : "FAIL", name, expect.size() / 32, mustFail ? (bad ? " (wrong on purpose, and caught)" : " (should have been caught)") : (bad ? " WRONG BYTES" : ", every byte correct"));
  if (!ok) failures++;
  return bad;
}

static void glove(int hand, bool flip, const bool dRev[6], const bool sRev[6], const bool *cfgD = nullptr, const bool *cfgS = nullptr, const char *name = "", bool mustFail = false) {
  plugs.clear(); cfg.mode = MODE_GLOVE; cfg.hand = hand; cfg.leftFlip = flip;
  std::vector<int> ex(56 * 32, 0);
  for (int p = 0; p < 6; p++) {
    plugs.push_back({ (hand == HAND_RIGHT ? RIGHT : LEFT)[p], KIND[p], p, dRev[p], sRev[p], 0 });
    cfg.driveRev[p] = (cfgD ? cfgD : dRev)[p]; cfg.senseRev[p] = (cfgS ? cfgS : sRev)[p];
    bool fl = hand == HAND_LEFT && flip, fd = fl && p != 5, fs = fl && p == 5;      // fingers: drive lines reversed. Palm: sense lines
    for (int sl = 0; sl < NS[p]; sl++) for (int dl = 0; dl < ND[p]; dl++)
      ex[(ROW0[p] + (fs ? NS[p] - 1 - sl : sl)) * 32 + (fd ? ND[p] - 1 - dl : dl)] = code(p, sl, dl);
  }
  run(name, ex, mustFail);
}

static void stock(int off, bool rowsRev, bool colsMir, const char *name) {
  plugs.clear(); cfg.mode = MODE_STOCK;
  std::vector<int> ex(12 * 32, 0);
  plugs.push_back({ SK_PA, STOCK, 0, colsMir, rowsRev, off });
  cfg.stock.rowOffset = off; cfg.stock.rowsReversed = rowsRev; cfg.stock.colsMirrored = colsMir;
  for (int r = 0; r < 12; r++) for (int c = 0; c < 32; c++) ex[r * 32 + c] = code(0, r, c);
  run(name, ex);
}

int main() {
  const bool none[6] = { 0, 0, 0, 0, 0, 0 };
  glove(HAND_RIGHT, true, none, none, nullptr, nullptr, "glove, right hand, every tail pin 1 to contact 1");
  glove(HAND_LEFT, true, none, none, nullptr, nullptr, "glove, left hand, frame reordered to match the right hand");
  glove(HAND_LEFT, false, none, none, nullptr, nullptr, "glove, left hand, frame in pad-line order");
  for (int hand = 0; hand < 2; hand++)
    for (int k = 1; k < 4; k++) {                          // the other three seatings of the palm and of the little finger's pad
      bool d[6] = { 0, 0, 0, 0, bool(k & 1), bool(k & 1) }, s[6] = { 0, 0, 0, 0, bool(k & 2), bool(k & 2) };
      char nm[120]; snprintf(nm, sizeof nm, "glove, %s hand, palm and little: drive tail %s, sense tail %s", hand ? "left" : "right", k & 1 ? "reversed" : "straight", k & 2 ? "reversed" : "straight");
      glove(hand, true, d, s, nullptr, nullptr, nm);
    }
  { bool all[6] = { 1, 1, 1, 1, 1, 1 }; glove(HAND_RIGHT, true, all, all, nullptr, nullptr, "glove, right hand, all twelve tails reversed"); }
  { bool d[6] = { 0, 0, 0, 0, 0, 1 }; glove(HAND_RIGHT, true, d, none, none, none, "glove, palm drive tail reversed but the flag left at 0", true); }
  { bool s[6] = { 0, 1, 0, 0, 0, 0 }; glove(HAND_RIGHT, true, none, s, none, none, "glove, index sense tail reversed but the flag left at 0", true); }
  for (int off = 0; off <= 4; off += 4) {
    char nm[120];
    snprintf(nm, sizeof nm, "stock pad on PA, 12 pin tail at offset %d", off); stock(off, false, false, nm);
    snprintf(nm, sizeof nm, "stock pad on PA, offset %d, rows reversed and columns mirrored", off); stock(off, true, true, nm);
  }
  printf(failures ? "%d CASES FAILED\n" : "all cases passed\n", failures);
  return failures ? 1 : 0;
}
