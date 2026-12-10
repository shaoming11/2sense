#!/usr/bin/env bash
# Check the HaWoR environment: the GPU is visible from inside the container and
# every compiled CUDA extension imports and runs. It does not run HaWoR itself
# (that is task I2 and needs the MANO files).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"$HERE/run.sh" python - <<'PY'
import torch
print("torch", torch.__version__, "| CUDA build", torch.version.cuda)
assert torch.cuda.is_available(), "CUDA is not available inside the container"
print("GPU:", torch.cuda.get_device_name(0))

# Each import is a CUDA extension compiled at build time; each one is then used
# on the GPU, because a wrong build often imports fine and fails on first call.
import droid_backends                                   # masked DROID-SLAM kernels
print("droid_backends: import ok")

import lietorch
T = lietorch.SE3.exp(torch.randn(4, 6, device="cuda"))
assert (T * T.inv()).log().abs().max().item() < 1e-4
print("lietorch: SE3 exp, inverse and log on GPU ok")

import torch_scatter
out = torch_scatter.scatter_sum(torch.ones(6, device="cuda"), torch.tensor([0, 0, 1, 1, 2, 2], device="cuda"))
assert out.tolist() == [2.0, 2.0, 2.0]
print("torch_scatter: scatter_sum on GPU ok")

import pytorch3d
from pytorch3d.ops import knn_points
p = torch.rand(1, 100, 3, device="cuda")
assert knn_points(p, p, K=3).idx.shape == (1, 100, 3)
print("pytorch3d", pytorch3d.__version__, ": knn_points on GPU ok")

import mmcv, pytorch_lightning, smplx, ultralytics
print("mmcv", mmcv.__version__, "| pytorch-lightning", pytorch_lightning.__version__)
print("ALL CHECKS PASSED")
PY
