#!/bin/sh
# Compile the index maps on this computer and check them against the board's pin map.
set -e
cd "$(dirname "$0")"
cc -o /tmp/touchy_check_map check_map.c
/tmp/touchy_check_map | python3 -c '
import json, sys, pathlib
pm = json.load(open(pathlib.Path("../../../hardware/rev1-reader/pinmap.json")))
drive = {int(d["line"][2:]): d for d in pm["drive"]}
bad = 0
for line in sys.stdin:
    f = line.split()
    if f[0] == "row":
        r, ch, chrev = int(f[1]), int(f[2]), int(f[3])
        # stock: row i reads mux channel i + 4; on this board J2 pin n is mux A channel n-1
        ok = ch == r + 4 and chrev == (11 - r) + 4 and 0 <= ch <= 15
    else:
        sc, bit, col, colm = map(int, f)
        d = drive[sc]
        # word bit = the board shift_bit; pad on J1: column j <-> J1 pin j+1; pad on J6: column j <-> J6 pin j+1
        ok = bit == d["shift_bit"] and col + 1 == d["J1_pin"] and colm + 1 == d["J6_pin"]
    if not ok: bad += 1; print("MISMATCH", line.strip())
print("index maps agree with pinmap.json" if not bad else f"{bad} mismatches"); sys.exit(1 if bad else 0)
'
