#!/usr/bin/env bash
# Hands23 detector (EvaCheng-cty/hands23_detector) in a conda environment, detectron2 built from source
# against a CUDA compiler from conda (the box's own is CUDA 13).
# Weights: model_hands23.pth copied by hand to $XRAY_FS/weights/hands23 (the lab server's certificate is expired).
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
bash "$(dirname "$0")/../miniforge.sh"
M="$XRAY_HOME/miniforge/bin/mamba"; ENV="$XRAY_HOME/envs/hands23"
SRC="$XRAY_HOME/src/hands23_detector"
[ -d "$SRC" ] || git clone https://github.com/EvaCheng-cty/hands23_detector.git "$SRC"
# The README pins PyTorch 2.0 with CUDA 11.8 but allows versions that match the machine. conda's CUDA 11.8
# compiler comes with thrust headers that refuse it, so this uses CUDA 12.1 (compiler and headers from
# conda-forge, as SAM 3D's environment does) with PyTorch 2.1.2+cu121.
[ -x "$ENV/bin/nvcc" ] && "$ENV/bin/nvcc" --version | grep -q "12.1" || { rm -rf "$ENV"; "$M" create -y -p "$ENV" -c conda-forge python=3.10 cuda-toolkit=12.1.1 cuda-nvcc=12.1 gxx_linux-64=11 2>&1 | tail -2; }
"$ENV/bin/python" -m pip install torch==2.1.2 torchvision==0.16.2 "numpy<2" --index-url https://download.pytorch.org/whl/cu121 2>&1 | tail -1
export CPATH="$ENV/targets/x86_64-linux/include:${CPATH:-}"
export CUDA_HOME="$ENV" PATH="$ENV/bin:$PATH" TORCH_CUDA_ARCH_LIST="8.0" FORCE_CUDA=1
"$ENV/bin/python" -m pip install "setuptools<81" wheel
"$ENV/bin/python" -m pip install --no-build-isolation "git+https://github.com/facebookresearch/detectron2.git"   # its setup.py imports torch
"$ENV/bin/python" -m pip install opencv-python-headless parso tqdm pillow==9.5.0 "numpy<2"
mkdir -p "$SRC/model_weights"; ln -sf "$XRAY_FS/weights/hands23/model_hands23.pth" "$SRC/model_weights/model_hands23.pth"
"$ENV/bin/python" -c "import torch, detectron2; from detectron2.layers import nms; print('torch', torch.__version__, torch.cuda.is_available())"
