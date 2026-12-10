#!/usr/bin/env bash
# Alert when the GPU has been idle for 30 minutes, because the box bills either way.
# Run from cron every 5 minutes (box/setup.sh installs the cron line).
#
# It samples GPU utilization once per run. Six idle samples in a row (30 minutes)
# sends an alert, and it repeats every further 30 minutes while the GPU stays idle.
# One busy sample resets the count.
#
#   IDLE_UTIL_MAX   highest utilization (%) that still counts as idle. Default 0.
set -uo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
BOX_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="$XRAY_HOME/logs/.idle_count"
SAMPLES_PER_ALERT=6
MINUTES_PER_SAMPLE=5
mkdir -p "$XRAY_HOME/logs"

# Busiest GPU decides: a multi-GPU box is idle only if every card is.
util="$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -1)"
if ! [[ "$util" =~ ^[0-9]+$ ]]; then
  echo "$(date -Is) nvidia-smi gave no reading"
  exit 1
fi

if [ "$util" -gt "${IDLE_UTIL_MAX:-0}" ]; then
  echo 0 > "$STATE"
  exit 0
fi

count=$(( $(cat "$STATE" 2>/dev/null || echo 0) + 1 ))
echo "$count" > "$STATE"
if [ $(( count % SAMPLES_PER_ALERT )) -eq 0 ]; then
  minutes=$(( count * MINUTES_PER_SAMPLE ))
  echo "$(date -Is) idle for ${minutes} min, alerting"
  nvidia-smi --query-gpu=name,utilization.gpu,memory.used --format=csv,noheader \
    | "$BOX_DIR/notify.sh" "GPU idle for ${minutes} min and the box is still billing" \
    || echo "$(date -Is) alert not sent (is DISCORD_WEBHOOK_URL in $XRAY_HOME/.env?)"
fi
