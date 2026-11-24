#!/bin/sh
# Check the firmware's scan logic on this computer: index maps, then a full simulated scan for one and two pads.
set -e
cd "$(dirname "$0")"
./check_map.sh
for pads in 2 1; do
  c++ -std=c++17 -x c++ -DTEST_PATTERN=0 -DNUM_PADS=$pads -Wno-unused-function -o /tmp/touchy_sim sim.cpp
  /tmp/touchy_sim
done
