#!/usr/bin/env bash
# Run Roxxe straight from this folder (for testing fixes before a new version is built).
# Quits any installed Roxxe first. Uses the same settings and memories as the installed app.
# It runs quietly in the background: you can close the Terminal window. Quit it from Roxxe's menu bar icon.
# Log: ~/Library/Application Support/Roxxe/companion.log   (to watch it live here instead: run-source.sh --show)
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
pkill -f "Roxxe.app/Contents/MacOS/Roxxe" 2>/dev/null
pkill -f "bin/python click_app[.]py" 2>/dev/null
sleep 2
cd "$ROOT/pc-companion"
export PYTHONPATH="$ROOT/pc-companion:$ROOT/pi-hub:$ROOT/shared:$ROOT/engine"
[ "$1" = "--show" ] && exec .venv/bin/python click_app.py
OUT="$HOME/Library/Application Support/Roxxe/source-run.log"   # start-up problems land here (fresh each time)
nohup .venv/bin/python click_app.py >"$OUT" 2>&1 </dev/null &
PID=$!
disown
echo "Starting Roxxe..."
sleep 6
if kill -0 "$PID" 2>/dev/null; then
  echo "Roxxe is running. You can close this window."
else
  echo "Roxxe didn't start. What went wrong:"; tail -15 "$OUT"; exit 1
fi
