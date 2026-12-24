#!/bin/bash
# Test computers: download the AI models Roxxe picks here, using the engine inside the finished app.   get_models.sh <engine program>
set -euo pipefail
E="$1"; [ -x "$E" ] || { echo "::error::the AI engine isn't inside the app: $E"; exit 1; }
"$E" serve > engine.log 2>&1 &
engine=$!
for i in $(seq 1 60); do curl -s http://127.0.0.1:11434/api/version && break; sleep 1; done
for m in ${MODELS:-qwen2.5:1.5b qwen3-vl:2b-instruct}; do "$E" pull "$m" < /dev/null > /dev/null 2>&1 || { tail -20 engine.log; echo "::error::the engine couldn't download $m"; exit 1; }; done
"$E" list
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"qwen2.5:1.5b","prompt":"The capital of France is","stream":false,"options":{"num_predict":8}}' | tee said.json
grep -qi paris said.json || { tail -30 engine.log; echo "::error::the AI engine inside the app doesn't answer"; exit 1; }
if [ "${RUNNER_OS:-}" = Windows ]; then taskkill //F //T //IM RoxxeBrain.exe > /dev/null; else kill $engine; fi  # (not pkill: this script's own command has the name in it)
sleep 2
