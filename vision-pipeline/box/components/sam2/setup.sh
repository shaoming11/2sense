#!/usr/bin/env bash
# SAM 2 in its own uv environment on the box (~/xray/envs/sam2). No container: it is pip-installable.
# Weights come from Hugging Face (facebook/sam2.1-hiera-large, Apache-2.0, not gated) on first use.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
export PATH="$HOME/.local/bin:$PATH"
uv venv --python 3.11 "$XRAY_HOME/envs/sam2"
uv pip install --python "$XRAY_HOME/envs/sam2/bin/python" torch torchvision sam2 huggingface_hub opencv-python-headless numpy
"$XRAY_HOME/envs/sam2/bin/python" -c "import torch, sam2; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"
