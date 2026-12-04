#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sudo docker build -t xray/vipe:latest "$HERE"
sudo docker run --rm --gpus all xray/vipe:latest python -c "import torch, vipe; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"
