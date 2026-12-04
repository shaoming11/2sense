#!/usr/bin/env bash
# MegaPose through HappyPose (the maintained fork, BSD-2-Clause; the original megapose6d pins
# PyTorch 1.11) in its own uv environment on the box (~/xray/envs/megapose). No container.
# Weights (megapose-models, about 300 MB) go to $XRAY_FS/weights/megapose.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
export PATH="$HOME/.local/bin:$PATH"
SRC="$XRAY_HOME/src/happypose"
mkdir -p "$XRAY_HOME/src"
[ -d "$SRC" ] || git clone --branch dev --recurse-submodules https://github.com/agimus-project/happypose.git "$SRC"
git -C "$SRC" rev-parse HEAD
uv venv --clear --python 3.11 "$XRAY_HOME/envs/megapose"
PY="$XRAY_HOME/envs/megapose/bin/python"
cd "$SRC"      # the requirement files install the repo itself with "-e ." paths
# visdom 0.2.4 builds with pkg_resources, which newer setuptools dropped: build it first against an older one
uv pip install --python "$PY" "setuptools<81" wheel
uv pip install --python "$PY" --no-build-isolation visdom==0.2.4
uv pip install --python "$PY" --index-strategy unsafe-best-match -r requirements/pypi.txt -r requirements/cu124.txt
export HAPPYPOSE_DATA_DIR="${XRAY_FS:-$XRAY_HOME}/weights/megapose"
mkdir -p "$HAPPYPOSE_DATA_DIR"
"$PY" -m happypose.toolbox.utils.download --megapose_models
"$PY" -c "import torch, happypose; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"
