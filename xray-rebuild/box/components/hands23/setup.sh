#!/usr/bin/env bash
# Hands23 detector (EvaCheng-cty/hands23_detector) in a conda environment: PyTorch 2.0 with CUDA 11.8,
# detectron2 built from source against a CUDA 11.8 compiler from conda (the box's own is CUDA 13).
# Weights: model_hands23.pth copied by hand to $XRAY_FS/weights/hands23 (the lab server's certificate is expired).
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
bash "$(dirname "$0")/../miniforge.sh"
M="$XRAY_HOME/miniforge/bin/mamba"; ENV="$XRAY_HOME/envs/hands23"
SRC="$XRAY_HOME/src/hands23_detector"
[ -d "$SRC" ] || git clone https://github.com/EvaCheng-cty/hands23_detector.git "$SRC"
[ -x "$ENV/bin/python" ] || "$M" create -y -p "$ENV" -c pytorch -c nvidia -c conda-forge python=3.10 pytorch==2.0.0 torchvision==0.15.0 pytorch-cuda=11.8 "cuda-nvcc=11.8" "cuda-cudart-dev=11.8" "cuda-libraries-dev=11.8" "mkl<2024.1" "numpy<2" gxx_linux-64=11
# thrust headers for the detectron2 build (not in the packages above)
"$M" install -y -p "$ENV" -c nvidia/label/cuda-11.8.0 -c conda-forge cuda-toolkit=11.8 "numpy<2" 2>&1 | tail -2
export CPATH="$ENV/targets/x86_64-linux/include/cccl:$ENV/targets/x86_64-linux/include:${CPATH:-}"   # where conda puts thrust
export NVCC_APPEND_FLAGS="-DCCCL_IGNORE_DEPRECATED_CUDA_BELOW_12"   # conda's thrust is newer than its CUDA 11.8 compiler
export CUDA_HOME="$ENV" PATH="$ENV/bin:$PATH" TORCH_CUDA_ARCH_LIST="8.0" FORCE_CUDA=1
"$ENV/bin/python" -m pip install "setuptools<81" wheel
"$ENV/bin/python" -m pip install --no-build-isolation "git+https://github.com/facebookresearch/detectron2.git"   # its setup.py imports torch
"$ENV/bin/python" -m pip install opencv-python-headless parso tqdm pillow==9.5.0 "numpy<2"
mkdir -p "$SRC/model_weights"; ln -sf "$XRAY_FS/weights/hands23/model_hands23.pth" "$SRC/model_weights/model_hands23.pth"
"$ENV/bin/python" -c "import torch, detectron2; from detectron2.layers import nms; print('torch', torch.__version__, torch.cuda.is_available())"
