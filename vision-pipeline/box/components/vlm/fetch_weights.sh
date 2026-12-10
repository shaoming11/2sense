#!/usr/bin/env bash
# Download the row L.2 model weights into HF_HUB_CACHE (shared filesystem, from ~/xray/env.sh).
# Uses any environment that has huggingface_hub (the vlm one once built, else sam2's).
set -euo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"; . "$XRAY_HOME/env.sh"
PY="$XRAY_FS/envs/vlm/bin/python"; [ -x "$PY" ] && "$PY" -c "import huggingface_hub" 2>/dev/null || PY="$XRAY_HOME/envs/sam2/bin/python"
for m in "${@:-Qwen/Qwen3-VL-4B-Instruct Qwen/Qwen3-VL-8B-Instruct}"; do
  for x in $m; do "$PY" -c "import sys; from huggingface_hub import snapshot_download as s; print(s(sys.argv[1]))" "$x"; done
done
