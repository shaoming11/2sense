#!/usr/bin/env bash
# VGGT (facebookresearch/vggt) in its own uv environment on the box (~/xray/envs/vggt). Pip only.
# The checkpoint (facebook/VGGT-1B, non-commercial) downloads from Hugging Face on first use.
# NOT YET RUN (4 Dec 2026): the session's permission check blocked cloning and installing it.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
export PATH="$HOME/.local/bin:$PATH"
SRC="$XRAY_HOME/src/vggt"; mkdir -p "$XRAY_HOME/src"
[ -d "$SRC" ] || git clone https://github.com/facebookresearch/vggt.git "$SRC"
git -C "$SRC" rev-parse HEAD
uv venv --python 3.11 "$XRAY_HOME/envs/vggt"
PY="$XRAY_HOME/envs/vggt/bin/python"
uv pip install --python "$PY" -r "$SRC/requirements.txt" opencv-python-headless scipy
uv pip install --python "$PY" --no-deps -e "$SRC"
"$PY" -c "import torch, vggt; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"
