#!/usr/bin/env bash
# Wait (up to 2 minutes) until a freshly started Roxxe has its chat part and Mac part connected.
LOG="$HOME/Library/Application Support/Roxxe/companion.log"
START=$(( $(wc -l < "$LOG") + 1 ))
for _ in $(seq 1 120); do
  if tail -n +"$START" "$LOG" | grep -q "Companion listening on port"; then
    tail -n +"$START" "$LOG" | grep -o "Embedded Roxxe hub running at [^ ]*" | tail -1
    exit 0
  fi
  sleep 1
done
echo "Roxxe didn't start in 2 minutes"; tail -n +"$START" "$LOG" | grep -E "ERROR|Error" | tail -5; exit 1
