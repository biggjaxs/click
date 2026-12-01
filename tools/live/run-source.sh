#!/usr/bin/env bash
# Run Roxxe straight from this folder (for testing fixes before a new version is built).
# Quits any installed Roxxe first. Uses the same settings and memories as the installed app.
# Log: ~/Library/Application Support/Roxxe/companion.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
pkill -f "Roxxe.app/Contents/MacOS/Roxxe" 2>/dev/null
pkill -f "bin/python click_app[.]py" 2>/dev/null
sleep 2
cd "$ROOT/pc-companion"
export PYTHONPATH="$ROOT/pc-companion:$ROOT/pi-hub:$ROOT/shared:$ROOT/engine"
exec .venv/bin/python click_app.py
