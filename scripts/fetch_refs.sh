#!/usr/bin/env bash
# Re-download the reference material that docs/reference-notes.md cites.
# Everything lands in references/ and is gitignored (FlexiTac hardware files are CC BY-NC 4.0).
set -euo pipefail
cd "$(dirname "$0")/../references"

# 1. Paper
mkdir -p paper
curl -sL -o paper/flexitac-2604.28156.pdf https://arxiv.org/pdf/2604.28156

# 2. Official repo (firmware, host script, flexitac-gen FPC generator + hand library)
#    Notes were written against commit 945d623.
[ -d FlexiTac ] || git clone --depth 1 https://github.com/FlexiTac/FlexiTac.git

# 3. Files linked from the hardware guide (Google Drive, public links)
mkdir -p guide-doc/files
dl() { curl -sL -o "guide-doc/files/$2" "https://drive.google.com/uc?export=download&id=$1"; }
dl 1ceV3AUBn5Ac0Ou-NnGm8Rf5bsI_LS1wP Gerber_Top_FPC_2026-03-02.zip
dl 1olB49kSWmVYvxqP8xAtAMe4ZiVq8olaz Gerber_Bottom_FPC_2026-03-02.zip
dl 1KEzet6f4s1i1d-GOSpwD5-4Peu2S67hL tactile_reading_board_32x16.pdf
dl 1Hp01VlBgaSk3VeC-Av0ZxgaAk5lHnFOr Gerber_16_32.zip
dl 1IKBnFSRImLoPSkgWBF5pT9t9Iu5P7hlg BOM_32x16.csv
dl 1SdH1Mdg-qymVpeevE42cQYfsKghZyveP PickAndPlace_32x16.csv
dl 1bmmO034ZeR81Ba8OML_0MlkXvKADsflr tactile_reading_board_32x32.pdf
dl 1mGCiJIJSBKgGfSbKToL319fNkyEBZsRj Gerber_32_32.zip
curl -sL -o guide-doc/files/BOM_32_32.xlsx \
  "https://docs.google.com/spreadsheets/d/1R1ZIORPbFYaGnYsD7e2CC4AcnHuZTgLu/export?format=xlsx"

ls -la paper guide-doc/files
