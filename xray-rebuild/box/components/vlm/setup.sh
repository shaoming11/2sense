#!/usr/bin/env bash
# Vision-language models for row L.2 (action segments): Qwen3-VL through Hugging Face transformers,
# in its own uv environment. The environment and uv's cache go on the shared filesystem ($XRAY_FS),
# not the root disk, which was 97% full on 7 Dec. Weights download on first use to HF_HUB_CACHE
# (also on the filesystem, set in ~/xray/env.sh).
#   Qwen/Qwen3-VL-8B-Instruct  Apache-2.0, not gated, 8.8 B parameters (17.5 GB in bf16)  [src: HF API, 7 Dec 2026]
#   Qwen/Qwen3-VL-4B-Instruct  Apache-2.0, not gated, 4.4 B parameters (8.9 GB in bf16)
# The model card asks for transformers 4.57 or later (Qwen3VLForConditionalGeneration). Built 7 Dec 2026 [bench]:
# torch 2.15.0+cu132 and transformers 5.26.0 from PyPI (a cu124 torch pin was replaced by the resolver), CUDA seen.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; [ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
export PATH="$HOME/.local/bin:$PATH"
ENV="${XRAY_FS:?}/envs/vlm"; export UV_CACHE_DIR="$XRAY_FS/cache/uv"
uv venv --clear --python 3.11 "$ENV"
uv pip install --python "$ENV/bin/python" torch torchvision "transformers>=4.57" accelerate bitsandbytes pillow opencv-python-headless numpy
"$ENV/bin/python" -c "import torch, transformers; from transformers import Qwen3VLForConditionalGeneration; print('vlm ok', torch.__version__, transformers.__version__, torch.cuda.is_available())"
