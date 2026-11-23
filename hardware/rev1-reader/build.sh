#!/bin/sh
# Regenerate the board, audit it, and rebuild everything in fab/.
set -e
cd "$(dirname "$0")"
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
B=touchy-rev1-reader.kicad_pcb
$KPY gen_board.py
$KPY verify.py
rm -rf fab && mkdir -p fab/gerbers
$CLI pcb drc --severity-all --exit-code-violations -o fab/drc-report.txt $B
$CLI pcb export gerbers -o fab/gerbers/ --no-x2 --no-netlist --subtract-soldermask --check-zones \
  --layers "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts" $B
$CLI pcb export drill -o fab/gerbers/ --format excellon --excellon-units mm \
  --excellon-zeros-format decimal --excellon-separate-th --drill-origin absolute $B
rm -f fab/gerbers/*.gbrjob
(cd fab/gerbers && zip -q -X ../touchy-rev1-reader-gerbers.zip *)
$CLI pcb export pdf -o fab/print-1to1-front.pdf --mode-single --scale 1 --black-and-white \
  --layers "F.Mask,F.SilkS,F.Fab,Edge.Cuts" $B
$CLI pcb export pdf -o fab/print-1to1-back.pdf --mode-single --scale 1 --black-and-white --mirror \
  --layers "B.Mask,B.SilkS,Edge.Cuts" $B
python3 make_bom.py
echo "fab/ rebuilt"
