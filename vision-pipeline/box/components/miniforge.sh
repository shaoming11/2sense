#!/usr/bin/env bash
# Miniforge (conda-forge's installer) under ~/xray/miniforge, for the tools whose install is a conda environment.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -x "$XRAY_HOME/miniforge/bin/mamba" ] && exit 0
curl -fsSL -o /tmp/miniforge.sh https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh
bash /tmp/miniforge.sh -b -p "$XRAY_HOME/miniforge"
