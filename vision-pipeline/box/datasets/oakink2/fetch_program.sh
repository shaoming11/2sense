#!/usr/bin/env bash
# OakInk2's action annotation (program.tar, 3.6 MB, all 627 sequences) for the label rows' truth.
#   box/datasets/oakink2/fetch_program.sh [dest]     default dest: $XRAY_FS/datasets/oakink2 (or ~/xray/datasets/oakink2)
# Unpacks to <dest>/program/{program_info,desc_info,initial_condition_info,pdg}. Then, per sequence:
#   python box/datasets/oakink2/make_label_gt.py --gt <folder with gt.npz, obj_gt.npz> --program <dest>/program
# Source: huggingface.co/datasets/kelvin34501/OakInk-v2 (CC-BY-SA-4.0). Safe to run again.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; [ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
DEST="${1:-${XRAY_FS:-$XRAY_HOME}/datasets/oakink2}"
mkdir -p "$DEST"; cd "$DEST"
[ -d program/program_info ] && { echo "have $DEST/program"; exit 0; }
curl -fsSL -o program.tar.part "https://huggingface.co/datasets/kelvin34501/OakInk-v2/resolve/main/program.tar"
mv program.tar.part program.tar && tar xf program.tar && rm program.tar
echo "$(ls program/program_info | wc -l) sequences in $DEST/program"
