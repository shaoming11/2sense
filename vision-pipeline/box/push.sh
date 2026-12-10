#!/usr/bin/env bash
# Copy the box scripts from the Mac to a box. Run it ON THE MAC:
#
#   vision-pipeline/box/push.sh ubuntu@<ip>
#
# It copies this folder to ~/xray/box on the box, and ../pipeline to ~/xray/pipeline.
# It does not copy secrets:
# send the env file yourself with
#   scp ~/xray-rebuild.env ubuntu@<ip>:~/xray/.env
set -euo pipefail

target="${1:?usage: push.sh ubuntu@<ip>}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ssh "$target" 'mkdir -p ~/xray/box'
rsync -az --delete --exclude '.DS_Store' --exclude '__pycache__' "$here/" "$target:~/xray/box/"
echo "pushed $here -> $target:~/xray/box"
# The clip format and its checks, used by every component's converter.
if [ -d "$here/../pipeline" ]; then
  ssh "$target" 'mkdir -p ~/xray/pipeline'
  rsync -az --delete --exclude '.DS_Store' --exclude '__pycache__' "$here/../pipeline/" "$target:~/xray/pipeline/"
  echo "pushed $here/../pipeline -> $target:~/xray/pipeline"
fi
echo "next, on the box: ~/xray/box/setup.sh"
