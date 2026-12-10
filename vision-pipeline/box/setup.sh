#!/usr/bin/env bash
# Base layer for a fresh xray GPU box (task I1, first part). Run it ON THE BOX:
#
#   ~/xray/box/setup.sh
#
# Safe to run again: every step checks before it acts.
#
# What it does:
#   1. Lays out ~/xray on the root disk (erased at terminate) and <filesystem>/xray on
#      the persistent filesystem (survives terminate).
#   2. Installs apt packages, uv, gdown and the Hugging Face CLI (hf).
#   3. Installs Claude Code (sign-in is separate, see gpu-workflow.md section 6).
#   4. Installs the idle-GPU check in cron.
#
# What it does NOT do: copy secrets (you scp the env file to ~/xray/.env yourself),
# build any component environment (see box/components/<name>/), or download datasets.
#
# Nothing secret goes on the filesystem: it outlives the box and is visible to
# everyone on the Lambda account.
set -euo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
BOX_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

say() { printf '\n== %s\n' "$*"; }

# ---- 1. layout ----------------------------------------------------------------
say "layout"
FS_MOUNT="${XRAY_FS_MOUNT:-}"
if [ -z "$FS_MOUNT" ]; then
  for d in /lambda/nfs/*; do
    if mountpoint -q "$d" 2>/dev/null; then FS_MOUNT="$d"; break; fi
  done
fi
if [ -z "$FS_MOUNT" ]; then
  echo "WARNING: no persistent filesystem is mounted under /lambda/nfs."
  echo "         Using $XRAY_HOME/fs-local. Everything there is ERASED at terminate."
  FS_MOUNT="$XRAY_HOME/fs-local"
  mkdir -p "$FS_MOUNT"
fi
XRAY_FS="$FS_MOUNT/xray"

# Root disk: code, containers' sources, logs, scratch. Erased at terminate.
mkdir -p "$XRAY_HOME"/{src,logs,scratch,datasets}
# Filesystem: what is slow or impossible to rebuild.
mkdir -p "$XRAY_FS"/{weights/hf,wheels,images,outputs,checkpoints,licensed}
ln -sfn "$XRAY_FS" "$XRAY_HOME/fs"
echo "root disk : $XRAY_HOME"
echo "filesystem: $XRAY_FS  (also $XRAY_HOME/fs)"

# Shell environment for every login and for the job wrapper.
cat > "$XRAY_HOME/env.sh" <<EOF
# Written by box/setup.sh. Sourced from ~/.bashrc and by box/run_job.sh.
export XRAY_HOME="$XRAY_HOME"
export XRAY_FS="$XRAY_FS"
# Only the download cache goes on the filesystem. HF_HOME is left alone so a
# saved Hugging Face token stays on the root disk.
export HF_HUB_CACHE="$XRAY_FS/weights/hf"
export PATH="\$HOME/.local/bin:\$XRAY_HOME/box:\$PATH"
EOF
if ! grep -q 'xray/env.sh' "$HOME/.bashrc"; then
  printf '\n[ -f "%s/env.sh" ] && . "%s/env.sh"\n' "$XRAY_HOME" "$XRAY_HOME" >> "$HOME/.bashrc"
fi
# shellcheck disable=SC1091
. "$XRAY_HOME/env.sh"

# ---- 2. packages --------------------------------------------------------------
say "apt packages"
APT_PKGS=(ffmpeg git-lfs aria2 zstd jq htop unzip python3-venv python3-pip cron)
missing=()
for p in "${APT_PKGS[@]}"; do
  dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p")
done
if [ "${#missing[@]}" -gt 0 ]; then
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${missing[@]}"
else
  echo "all present"
fi

say "uv, gdown, Hugging Face CLI"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version
uv tool list 2>/dev/null | grep -q '^gdown ' || uv tool install gdown
uv tool list 2>/dev/null | grep -q '^huggingface-hub ' || uv tool install huggingface_hub   # provides the hf command

# ---- 3. Claude Code -----------------------------------------------------------
say "Claude Code"
if command -v claude >/dev/null 2>&1; then
  claude --version
elif [ "${XRAY_SKIP_CLAUDE:-0}" = "1" ]; then
  echo "skipped (XRAY_SKIP_CLAUDE=1)"
else
  curl -fsSL https://claude.ai/install.sh | bash || echo "WARNING: Claude Code install failed; the rest of setup continues."
  command -v claude >/dev/null 2>&1 && claude --version || true
fi

# ---- 4. idle-GPU check --------------------------------------------------------
say "idle-GPU check (cron, every 5 minutes)"
chmod +x "$BOX_DIR"/*.sh
CRON_LINE="*/5 * * * * XRAY_HOME=$XRAY_HOME $BOX_DIR/idle_check.sh >> $XRAY_HOME/logs/idle_check.log 2>&1"
{ { crontab -l 2>/dev/null || true; } | { grep -v 'idle_check.sh' || true; }; echo "$CRON_LINE"; } | crontab -
crontab -l | grep idle_check.sh

# ---- summary ------------------------------------------------------------------
say "summary"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
df -h "$HOME" "$FS_MOUNT" | sed 's/^/  /'
if [ -f "$XRAY_HOME/.env" ]; then
  echo "env file: $XRAY_HOME/.env present ($(grep -c '=' "$XRAY_HOME/.env") variables)"
else
  echo "env file: MISSING. From the Mac: scp ~/xray-rebuild.env ubuntu@<ip>:~/xray/.env"
fi
echo "base setup done."
