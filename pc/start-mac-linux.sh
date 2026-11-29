#!/usr/bin/env bash
# Moli PC trainer – run:  bash pc/start-mac-linux.sh   (keeps running 24/7, restarts itself if it ever stops)
cd "$(dirname "$0")/.."
command -v node >/dev/null || { echo "Node.js is not installed – get it from https://nodejs.org"; exit 1; }
while true; do
  node pc/moli-pc.js; [ $? -eq 3 ] && exit 0   # already running elsewhere
  echo "Moli stopped – restarting in 30 seconds (Ctrl+C twice to stop for good)…"; sleep 30
done
