#!/bin/sh
# 1. board_map.h must be what gen_map.py makes from today's pinmap.json (the router may change the contacts on any board build).
# 2. The firmware's raw tables must agree with pinmap.json, and its composed glove table with taxel_map.json.
set -e
cd "$(dirname "$0")"
python3 ../gen_map.py /tmp/touchy_board_map.h > /dev/null
cmp -s /tmp/touchy_board_map.h ../board_map.h || { echo "board_map.h is out of date: run python3 gen_map.py"; exit 1; }
echo "board_map.h matches today's pinmap.json and pinout.csv files"
cc -o /tmp/touchy_check_map check_map.c
/tmp/touchy_check_map | python3 -c '
import json, sys, pathlib
gb = pathlib.Path("../../../hardware/forearm-board-wired")
pm = json.load(open(gb / "pinmap.json")); tm = json.load(open(gb / "taxel_map.json"))["taxels"]
mux = sorted(pm["adc"]); row0 = dict(thumb=0, index=8, middle=16, ring=24, little=32, palm=40)
bad = 0; nraw = 0; got = {0: {}, 1: {}}
for line in sys.stdin:
    f = line.split()
    if f[0] == "drive":
        nraw += 1; ok = pm["drive"][f[1]][f[2]]["shift_bit"] == int(f[3])
    elif f[0] == "sense":
        nraw += 1; s = pm["sense"][f[1]][f[2]]; ok = mux.index(s["mux"]) == int(f[3]) and s["channel"] == int(f[4])
    elif f[0] == "problems":
        ok = f[2] == "0"
    else:
        got[int(f[1])][(int(f[2]), int(f[3]), int(f[4]))] = int(f[5]); ok = True
    if not ok: bad += 1; print("MISMATCH", line.strip())
for h, hand in enumerate(("right", "left")):
    want = {(mux.index(t["mux"]), t["channel"], t["shift_bit"]): (row0[t["pad"]] + t["sense_line_on_pad"] - 1) * 32 + t["drive_line_on_pad"] - 1 for t in tm[hand]}
    if want != got[h]:
        bad += 1; print(hand, "hand: scan table differs from taxel_map.json in", len(set(want.items()) ^ set(got[h].items())), "entries")
    else: print(hand, "hand: all", len(want), "taxels of the scan table agree with taxel_map.json")
print(f"{nraw} socket contacts agree with pinmap.json" if not bad else f"{bad} mismatches"); sys.exit(1 if bad else 0)
'
