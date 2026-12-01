#!/usr/bin/env bash
# Post an alert to Discord through a channel webhook, mentioning the user so the
# phone gets a push. No bot, no login: the webhook URL is the only secret.
#
# Usage:
#   notify.sh "title" [logfile]       # posts the title plus the last 20 lines of logfile
#   echo "details" | notify.sh "title"
#
# Reads from the environment (or from ~/xray/.env if it exists):
#   DISCORD_WEBHOOK_URL   the channel webhook URL (secret)
#   DISCORD_USER_ID       your Discord user ID, so the message pings you
#   NOTIFY_DRY_RUN=1      print the JSON instead of sending it
set -euo pipefail

ENV_FILE="${XRAY_ENV_FILE:-$HOME/xray/.env}"
if [ -f "$ENV_FILE" ]; then
  set -a; . "$ENV_FILE"; set +a
fi

title="${1:-xray box alert}"
logfile="${2:-}"

if [ -n "$logfile" ] && [ -f "$logfile" ]; then
  body="$(tail -n 20 "$logfile")"
elif [ ! -t 0 ]; then
  body="$(tail -n 20)"
else
  body=""
fi

payload="$(TITLE="$title" BODY="$body" HOST="$(hostname)" USER_ID="${DISCORD_USER_ID:-}" python3 -I -c '
import json, os
uid = os.environ["USER_ID"]
ping = f"<@{uid}> " if uid else ""
title, host = os.environ["TITLE"], os.environ["HOST"]
head = f"{ping}**[xray box]** {title} ({host})"
body = os.environ["BODY"].replace("```", "ʼʼʼ")
room = 1990 - len(head) - 10          # Discord caps content at 2000 characters [est]
if len(body) > room:
    body = "…" + body[-(room - 1):]
content = head + (f"\n```\n{body}\n```" if body else "")
print(json.dumps({
    "content": content,
    "allowed_mentions": {"users": [uid] if uid else []},
}))
')"

if [ "${NOTIFY_DRY_RUN:-0}" = "1" ]; then
  printf '%s\n' "$payload"
  exit 0
fi

: "${DISCORD_WEBHOOK_URL:?DISCORD_WEBHOOK_URL is not set (put it in $ENV_FILE)}"
curl -fsS -m 15 -H "Content-Type: application/json" -d "$payload" "$DISCORD_WEBHOOK_URL" >/dev/null
