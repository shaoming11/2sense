# OmniEgoCap: a stage 3 body candidate (head path + intermittent wrists -> SMPL-H body).
# One candidate among several: building it does not choose it. The eval picks.
#
# Versions follow its README ("Tested on ... CUDA 11.8, Python 3.11 and PyTorch 2.7.1"):
# torch 2.7.1+cu118, its requirements.txt, and theseus built from source against the
# CUDA 11.8 toolkit, which is why the base is the CUDA 11.8 devel image. The README uses
# conda for Python 3.11 and suitesparse; here Python comes from uv and suitesparse from apt.
FROM nvidia/cuda:11.8.0-cudnn8-devel-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 \
    CUDA_HOME=/usr/local/cuda

# Python 3.11 comes from uv's standalone build (it ships the headers the compiled packages
# need). The deadsnakes PPA was tried first and returned 503 during the build [bench: 2 Dec 2026].
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates build-essential cmake curl \
      libsuitesparse-dev libopenmpi-dev openmpi-bin libgl1 libglib2.0-0 libegl1 ffmpeg \
    && rm -rf /var/lib/apt/lists/*
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh \
    && uv venv --seed --python 3.11 /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# Pinned to the commit that was read when this file was written (2 Dec 2026).
ARG OMNIEGOCAP_COMMIT=fdcbd4a
RUN git clone https://github.com/KyungWonCho/OmniEgoCap.git /opt/OmniEgoCap \
    && cd /opt/OmniEgoCap && git checkout "$OMNIEGOCAP_COMMIT"
WORKDIR /opt/OmniEgoCap

RUN pip install --upgrade pip setuptools wheel \
    && pip install torch==2.7.1+cu118 torchvision==0.22.1+cu118 --index-url https://download.pytorch.org/whl/cu118
# Keep the requirements from replacing the pinned torch.
RUN printf 'torch==2.7.1+cu118\ntorchvision==0.22.1+cu118\n' > /opt/constraints.txt
ENV PIP_CONSTRAINT=/opt/constraints.txt
RUN pip install -r requirements.txt && pip install -e .
RUN pip install --no-build-isolation "git+https://github.com/facebookresearch/theseus.git"
RUN pip install gdown smplx
RUN python -c "import torch, theseus, omniegocap; print(torch.__version__); assert torch.__version__.startswith('2.7.1'), torch.__version__"

# The checkpoint and the SMPL-H files are mounted at run time (see run.sh).
CMD ["bash"]
