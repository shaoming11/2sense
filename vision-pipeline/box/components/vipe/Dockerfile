# ViPE (nv-tlabs/vipe) from PyPI. Its extensions must be compiled with the CUDA its PyTorch wheel
# was built for (12.8); the box's own toolkit is 13.0, hence a container.
FROM nvidia/cuda:12.8.1-devel-ubuntu22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends software-properties-common git ffmpeg libgl1 libglib2.0-0 build-essential ninja-build \
 && add-apt-repository -y ppa:deadsnakes/ppa && apt-get update && apt-get install -y --no-install-recommends python3.11 python3.11-dev python3.11-venv \
 && rm -rf /var/lib/apt/lists/*
RUN python3.11 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
# No GPU is visible while the image builds, so the architecture is named here (8.0 = A100; add others for other cards).
ENV TORCH_CUDA_ARCH_LIST="8.0"
# PyTorch for CUDA 12.8 first, then ViPE built against that PyTorch (no build isolation: pip would
# otherwise fetch the newest PyTorch, built for a later CUDA than this image's compiler).
RUN pip install --no-cache-dir -U pip setuptools wheel ninja numpy pybind11 \
 && pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu128 \
 && pip install --no-cache-dir --no-build-isolation --extra-index-url https://download.pytorch.org/whl/cu128 nvidia-vipe
WORKDIR /work
