#!/bin/sh
# Rebuild the glove board from scratch: plan it, write the KiCad board, audit it, run the rule check, run the pad checks, make the prints.
# Proposed design, not checked against real parts. Gerbers are deliberately not exported here: do not order from this folder yet.
set -e
cd "$(dirname "$0")"
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
B=touchy-glove-board.kicad_pcb
python3 plan.py > fab/plan-log.txt 2>&1 || { tail -5 fab/plan-log.txt; exit 1; }
tail -1 fab/plan-log.txt
$KPY gen_board.py 2>/dev/null | tail -1
$KPY verify.py 2>/dev/null > fab/verify-log.txt || { cat fab/verify-log.txt; exit 1; }
tail -1 fab/verify-log.txt
$CLI pcb drc --severity-all -o fab/drc-report.txt $B | tail -2
python3 check_pads.py > fab/pad-check-log.txt || { cat fab/pad-check-log.txt; exit 1; }
tail -1 fab/pad-check-log.txt
$CLI pcb export pdf -o fab/print-1to1-top.pdf --mode-single --scale 1 --black-and-white --layers "F.Cu,F.Mask,Edge.Cuts" $B >/dev/null
$CLI pcb export pdf -o fab/print-1to1-underside.pdf --mode-single --scale 1 --black-and-white --mirror --layers "B.Cu,B.Mask,Edge.Cuts" $B >/dev/null
python3 make_bom.py
echo "fab/ rebuilt"
