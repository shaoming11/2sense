# ViPE (nv-tlabs/vipe) from PyPI. Its extensions must be compiled with the CUDA its PyTorch wheel
# was built for (12.8); the box's own toolkit is 13.0, hence a container.
FROM nvidia/cuda:12.8.1-devel-ubuntu22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends software-properties-common git ffmpeg libgl1 libglib2.0-0 build-essential ninja-build \
 && add-apt-repository -y ppa:deadsnakes/ppa && apt-get update && apt-get install -y --no-install-recommends python3.11 python3.11-dev python3.11-venv \
 && rm -rf /var/lib/apt/lists/*
RUN python3.11 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
RUN pip install --no-cache-dir -U pip && pip install --no-cache-dir nvidia-vipe
WORKDIR /work
