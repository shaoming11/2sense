#!/usr/bin/env bash
# RTMW whole-body 2D keypoints through rtmlib (onnxruntime), in its own uv environment (~/xray/envs/rtmw).
# The models download on first use from the OpenMMLab mirror rtmlib points at.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; export PATH="$HOME/.local/bin:$PATH"
uv venv --clear --python 3.11 "$XRAY_HOME/envs/rtmw"
uv pip install --python "$XRAY_HOME/envs/rtmw/bin/python" rtmlib onnxruntime-gpu opencv-python-headless numpy
"$XRAY_HOME/envs/rtmw/bin/python" -c "import rtmlib, onnxruntime as o; print('rtmlib ok', o.get_available_providers())"
