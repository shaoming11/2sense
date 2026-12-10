# MINT (wuji-ego-mint): a stage 2 hand candidate that also predicts its own camera.
# One candidate among several: building it does not choose it. The eval picks.
#
# Versions follow the repo's own files: Python 3.10, PyTorch 2.8.0 and torchvision
# 0.23.0 built for CUDA 12.8 (environments/requirements-torch-official.txt), and the
# pinned environments/requirements-inference.txt. Nothing is compiled: the PyTorch
# wheels carry their own CUDA libraries, so a plain Ubuntu base is enough.
#
# The repo's own installer (scripts/create_env.sh) builds a conda environment and
# defaults to a mirror in China for PyPI. Here the same pinned files are installed
# with pip from PyPI and download.pytorch.org.
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-dev python3-pip python-is-python3 \
      git ca-certificates ffmpeg libgl1 libglib2.0-0 libegl1 libosmesa6 \
    && rm -rf /var/lib/apt/lists/*

# Pinned to the commit that was read when this file was written (14 Sep 2026).
ARG MINT_COMMIT=1bd21e4edd6d5d2d59789ce64ee5450de24a7c2b
RUN git clone https://github.com/ZZJ-Asher/wuji-ego-mint.git /opt/mint \
    && cd /opt/mint && git checkout "$MINT_COMMIT"
WORKDIR /opt/mint

RUN pip install -r environments/requirements-torch-official.txt
RUN pip install -r environments/requirements-inference.txt

# Fail the build here if the requirements moved torch off the pinned version.
RUN python -c "import torch, torchvision; print(torch.__version__, torchvision.__version__); assert torch.__version__.startswith('2.8.0'), torch.__version__"

# The official MANO files are pickles that hold chumpy arrays, so loading them needs
# chumpy. The repo's requirements do not list it and its README says only to copy the
# MANO files in; without it, decoding a hand fails with "No module named 'chumpy'"
# [bench: 2 Dec 2026]. Same source as HaWoR's requirements use. Last, to keep the
# layers above cached.
RUN pip install "chumpy @ git+https://github.com/mattloper/chumpy"

# The checkpoint and the MANO files are mounted at run time (see run.sh).
CMD ["bash"]
