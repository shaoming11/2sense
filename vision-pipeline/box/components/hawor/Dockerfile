# HaWoR (stage 2 candidate, with its masked DROID-SLAM and Metric3D for stage 1).
# One candidate among several: building it does not choose it. The eval picks.
#
# Versions follow HaWoR's README: "tested with PyTorch 1.13 and CUDA 11.7",
# Python 3.10. Install steps below are the README's, in the README's order.
#
# CUDA 11.7 cannot target the H100 (sm_90 needs CUDA 11.8 or newer). This image
# is for A100 (sm_80) and A6000 (sm_86) boxes.
FROM nvidia/cuda:11.7.1-cudnn8-devel-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    FORCE_CUDA=1 \
    TORCH_CUDA_ARCH_LIST="8.0;8.6" \
    PYOPENGL_PLATFORM=egl

# Ubuntu 22.04's own Python is 3.10, the version the README asks for.
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-dev python3-pip python-is-python3 \
      git wget ca-certificates build-essential ninja-build \
      ffmpeg libgl1 libglib2.0-0 libegl1 libgles2 libosmesa6 libsm6 libxext6 libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# Pinned to the commit that was read when this file was written (16 Apr 2026).
ARG HAWOR_COMMIT=66c7d4108d58a716deccd192cb7645170cdc7bd7
RUN git clone https://github.com/ThunderVVV/HaWoR.git /opt/HaWoR \
    && cd /opt/HaWoR \
    && git checkout "$HAWOR_COMMIT" \
    && git submodule update --init --recursive
WORKDIR /opt/HaWoR

RUN pip install torch==1.13.0+cu117 torchvision==0.14.0+cu117 \
      --extra-index-url https://download.pytorch.org/whl/cu117

# torch-scatter, the version requirements.txt pins, installed before the rest so
# its build sits in its own cached layer. The -f index was meant to supply a
# prebuilt wheel, but pip compiled it from source anyway (714 s) [bench: 1 Dec
# 2026]. Left as is: changing this line would throw away the cached layers.
RUN pip install torch-scatter==2.1.2 -f https://data.pyg.org/whl/torch-1.13.0+cu117.html

# Hold PyTorch at the README's version for every later pip step. Without this,
# `pip install -r requirements.txt` replaced torch 1.13.0+cu117 with torch 2.14
# built for CUDA 13, because the file's unpinned packages now resolve to
# releases that need a newer torch. DROID-SLAM then refused to compile: "detected
# CUDA version (11.7) mismatches the version that was used to compile PyTorch
# (13.0)" [bench: first build, 1 Dec 2026]. With the constraint, torch stays put
# and pip has to satisfy the other packages around it.
RUN printf '%s\n' 'torch==1.13.0+cu117' 'torchvision==0.14.0+cu117' 'numpy==1.26.4' > /opt/constraints.txt
ENV PIP_CONSTRAINT=/opt/constraints.txt \
    PIP_EXTRA_INDEX_URL=https://download.pytorch.org/whl/cu117

# requirements.txt builds PyTorch3D and mmcv 1.3.9 from source: the slow step.
RUN pip install -r requirements.txt
RUN pip install pytorch-lightning==2.2.4 --no-deps \
    && pip install lightning-utilities torchmetrics==1.4.0

# Fail the build here, with a clear message, if any step above moved torch.
RUN python -c "import torch, torchvision; print(torch.__version__, torchvision.__version__); assert torch.__version__ == '1.13.0+cu117', torch.__version__; assert torch.version.cuda == '11.7'"

# Masked DROID-SLAM: compiles droid_backends and lietorch CUDA kernels.
RUN cd thirdparty/DROID-SLAM && python setup.py install

# A virtual display with software OpenGL, for the overlay videos. HaWoR's viewer
# (aitviewer) opens an X11 OpenGL context even in its headless mode, and the
# host's NVIDIA driver is the headless package with no OpenGL or EGL libraries,
# so the GPU cannot render here [bench: 1 Dec 2026]. Run with `xvfb-run -a`.
# Last on purpose, so the compiled layers above stay cached.
RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb xauth libgl1-mesa-dri libglx-mesa0 \
    && rm -rf /var/lib/apt/lists/*

# Weights, the Metric3D checkpoint and the MANO files are mounted at run time
# from the persistent filesystem (see run.sh). None are baked into the image.
CMD ["bash"]
