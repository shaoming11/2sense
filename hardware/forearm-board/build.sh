#!/bin/sh
# Rebuild the forearm board from scratch: check the fit with both hands, plan it, write the KiCad board, audit it, run the rule check, run the pad checks, make the prints.
# Proposed design, not checked against real parts. Gerbers are deliberately not exported here: do not order from this folder yet.
set -e
cd "$(dirname "$0")"
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
B=touchy-forearm-board.kicad_pcb
python3 fit_forearm.py > /dev/null || { grep FAIL fab/fit-forearm.txt; exit 1; }
tail -1 fab/fit-forearm.txt
python3 plan.py fab/plan-layers.png > fab/plan-log.txt 2>&1 || { tail -5 fab/plan-log.txt; exit 1; }
grep -q 'failed 0:' fab/plan-log.txt || { tail -2 fab/plan-log.txt; exit 1; }
tail -1 fab/plan-log.txt
$KPY gen_board.py 2>/dev/null | tail -1
$KPY verify.py 2>/dev/null > fab/verify-log.txt || { cat fab/verify-log.txt; exit 1; }
tail -1 fab/verify-log.txt
$CLI pcb drc --severity-all -o fab/drc-report.txt $B | tail -2
# plane-neck test: refill both planes with a 0.5 mm minimum width; ground and 3.3 V must still be in one piece each
cp touchy-forearm-board.kicad_pro fab/neck-test.kicad_pro
BOARD_OUT=fab/neck-test.kicad_pcb ZONE_MIN=0.5 $KPY gen_board.py >/dev/null 2>&1
$CLI pcb drc --severity-all -o fab/neck-test-drc.txt fab/neck-test.kicad_pcb | grep unconnected | sed 's/^/planes at 0.5 mm minimum width: /'
grep -q "Found 0 unconnected" fab/neck-test-drc.txt || { echo "a plane falls apart at 0.5 mm"; exit 1; }
rm -f fab/neck-test.kicad_pcb fab/neck-test.kicad_pro fab/neck-test.kicad_prl
python3 check_pads.py > fab/pad-check-log.txt || { cat fab/pad-check-log.txt; exit 1; }
tail -1 fab/pad-check-log.txt
$CLI pcb export pdf -o fab/print-1to1-top.pdf --mode-single --scale 1 --black-and-white --layers "F.Cu,F.Mask,Edge.Cuts" $B >/dev/null
$CLI pcb export pdf -o fab/print-1to1-underside.pdf --mode-single --scale 1 --black-and-white --mirror --layers "B.Cu,B.Mask,Edge.Cuts" $B >/dev/null
python3 make_bom.py
# the firmware's tables follow the board: regenerate them and re-run the firmware's simulation
python3 ../../firmware/flexitac_compat/gen_map.py > /dev/null
../../firmware/flexitac_compat/test/run_sim.sh | tail -3
echo "fab/ rebuilt"
