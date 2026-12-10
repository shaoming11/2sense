#!/usr/bin/env bash
# A small CPU-only Python environment for scoring DexYCB predictions with the
# authors' toolkit (HaWoR's fork) next to our own metric code. Run on the box.
# Kept out of the HaWoR image so the image stays what HaWoR's README describes.
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"
ENV="$XRAY_HOME/envs/dexycb-eval"
SRC="$XRAY_HOME/src"
mkdir -p "$SRC" "$XRAY_HOME/envs"

# HaWoR's fork of the DexYCB toolkit, pinned to the commit that was read.
if [ ! -d "$SRC/dex-ycb-toolkit" ]; then
  git clone -q https://github.com/ThunderVVV/dex-ycb-toolkit.git "$SRC/dex-ycb-toolkit"
fi
git -C "$SRC/dex-ycb-toolkit" fetch -q --depth 1 origin ad97815f946f220f91fd70b1e75191d422ab85bf 2>/dev/null || true
# The fork has no submodules. Its evaluator imports FreiHAND's eval code, which
# upstream pulls in as a submodule.
if [ ! -d "$SRC/dex-ycb-toolkit/freihand" ]; then
  git clone -q https://github.com/lmb-freiburg/freihand.git "$SRC/dex-ycb-toolkit/freihand"
  git -C "$SRC/dex-ycb-toolkit/freihand" checkout -q 5ea4ab9763fea0eec988a52bfa563333cb16523f
fi

# open3d needs the system EGL and GL libraries even when nothing is drawn.
for p in libegl1 libgl1; do
  dpkg -s "$p" >/dev/null 2>&1 || { sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq; sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq libegl1 libgl1; break; }
done

[ -d "$ENV" ] || uv venv --python 3.10 "$ENV"
# pip itself is imported by FreiHAND's eval.py. numpy < 2 for its np.trapz.
# open3d must be installed here: if FreiHAND's eval.py cannot import it, it runs
# `pip install open3d-python` by itself, which is a 2018 build that does not load
# on Python 3.10 [bench: 1 Dec 2026].
uv pip install --python "$ENV/bin/python" -q \
  'numpy<2' scipy pyyaml trimesh tabulate tqdm matplotlib pillow pip open3d scikit-image \
  torch --extra-index-url https://download.pytorch.org/whl/cpu
"$ENV/bin/python" -c "import numpy, scipy, trimesh, torch, tabulate, open3d; print('eval env ok: numpy', numpy.__version__, 'torch', torch.__version__)"
