#!/usr/bin/env bash
# SAM 3D Objects (facebookresearch/sam-3d-objects), installed the way its doc/setup.md says: a conda
# environment from environments/default.yml, then pip with the cu121 indexes. Weights are gated on
# Hugging Face (the user's account has access); the token is read from ~/xray/.env, never printed.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
bash "$(dirname "$0")/../miniforge.sh"
M="$XRAY_HOME/miniforge/bin/mamba"; ENV="$XRAY_HOME/envs/sam3d"
SRC="$XRAY_HOME/src/sam-3d-objects"
[ -d "$SRC" ] || git clone https://github.com/facebookresearch/sam-3d-objects.git "$SRC"
cd "$SRC"
[ -d "$ENV" ] || "$M" env create -y -p "$ENV" -f environments/default.yml
export PATH="$ENV/bin:$PATH" CUDA_HOME="$ENV" TORCH_CUDA_ARCH_LIST="8.0" FORCE_CUDA=1
export CPATH="$ENV/targets/x86_64-linux/include:${CPATH:-}"      # where conda puts the CUDA headers
# pip's resolver backtracks for hours on these pins; uv resolves them in seconds. The doc's second index
# (pypi.ngc.nvidia.com) no longer resolves and is left out.
# nvidia-pyindex only registers that dead index and does not build under uv: dropped from the requirements
sed -i '/^nvidia-pyindex/d' requirements.txt
UV="uv pip install --python $ENV/bin/python --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cu121"
$UV -e '.[dev]'
$UV pip "setuptools<81" wheel ninja hatchling hatch-requirements-txt editables
$UV --no-build-isolation -e '.[p3d]'      # pytorch3d, gsplat and flash-attn import torch in their builds
$UV --no-build-isolation --find-links https://nvidia-kaolin.s3.us-east-2.amazonaws.com/torch-2.5.1_cu121.html -e '.[inference]'
./patching/hydra
$UV 'huggingface-hub[cli]<1.0'
CK="$XRAY_FS/weights/sam3d"
if [ ! -f "$CK/hf/pipeline.yaml" ]; then
  set -a; . "$XRAY_HOME/.env"; set +a
  mkdir -p "$CK"
  huggingface-cli download --repo-type model --local-dir "$CK/hf-download" --max-workers 1 facebook/sam-3d-objects > /dev/null
  mv "$CK/hf-download/checkpoints" "$CK/hf"; rm -rf "$CK/hf-download"
fi
mkdir -p checkpoints; ln -sfn "$CK/hf" checkpoints/hf
python -c "import torch, pytorch3d, kaolin, spconv; print('torch', torch.__version__, torch.cuda.is_available())"
