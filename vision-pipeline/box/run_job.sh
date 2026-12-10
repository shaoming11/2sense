#!/usr/bin/env bash
# Run a command as a named job: keep a log, and send a Discord alert if it fails.
#
#   run_job.sh <name> -- <command> [args...]
#
# The log goes to ~/xray/logs/<name>-<timestamp>.log and to the terminal.
# Exits with the command's own exit code.
#
#   NOTIFY_ON_SUCCESS=1   also alert when the job finishes cleanly
#
# For anything long, start it inside tmux so it survives the SSH session:
#   tmux new -d -s <name> "~/xray/box/run_job.sh <name> -- <command>"
set -uo pipefail

XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
BOX_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -f "$XRAY_HOME/env.sh" ] && . "$XRAY_HOME/env.sh"

if [ "$#" -lt 2 ]; then
  echo "usage: run_job.sh <name> -- <command> [args...]" >&2
  exit 2
fi
name="$1"; shift
[ "${1:-}" = "--" ] && shift

mkdir -p "$XRAY_HOME/logs"
log="$XRAY_HOME/logs/$name-$(date +%Y%m%d-%H%M%S).log"
echo "[run_job] $name: $*" | tee "$log"
echo "[run_job] log: $log"

start=$SECONDS
"$@" 2>&1 | tee -a "$log"
rc=${PIPESTATUS[0]}
took=$(( SECONDS - start ))
echo "[run_job] $name exited $rc after ${took}s" | tee -a "$log"

alert() {
  "$BOX_DIR/notify.sh" "$1" "$log" || echo "[run_job] alert not sent (is DISCORD_WEBHOOK_URL in $XRAY_HOME/.env?)" >&2
}
if [ "$rc" -ne 0 ]; then
  alert "Job '$name' FAILED (exit $rc, ${took}s)"
elif [ "${NOTIFY_ON_SUCCESS:-0}" = "1" ]; then
  alert "Job '$name' finished (${took}s)"
fi
exit "$rc"
