#!/bin/sh
# Check the firmware's scan logic on this computer: the tables against the board's files, then full simulated scans
# for both hands, every seating of the palm and little finger tails, and the stock pad on the palm socket.
set -e
cd "$(dirname "$0")"
./check_map.sh
c++ -std=c++17 -x c++ -DTEST_PATTERN=0 -Wno-unused-function -Wno-missing-braces -o /tmp/touchy_sim sim.cpp
/tmp/touchy_sim
# the test pattern must build too, and send a frame of the right size without touching the board
c++ -std=c++17 -x c++ -Wno-unused-function -Wno-missing-braces -o /tmp/touchy_tp testpattern.cpp
/tmp/touchy_tp
