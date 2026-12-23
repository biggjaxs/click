#!/bin/bash
# Puts the small part of Ollama (it runs on the processor) inside the finished app: dist/Roxxe/ai or dist/roxxe/ai.
# The download is checked against the checksum Ollama publishes.   bash packaging/ci/add_engine.sh windows|linux
set -euo pipefail
cd "$(dirname "$0")/../.."
U=https://github.com/ollama/ollama/releases/latest/download
T=$(mktemp -d)
if [ "$1" = windows ]; then F=ollama-windows-amd64.zip; else F=ollama-linux-amd64.tar.zst; fi
curl -sSfL --retry 5 -o "$T/$F" "$U/$F"
curl -sSfL --retry 5 -o "$T/sums" "$U/sha256sum.txt"
want=$(grep -E "[ */]$F\$" "$T/sums" | cut -d' ' -f1); got=$(sha256sum "$T/$F" | cut -d' ' -f1)
[ -n "$want" ] && [ "$want" = "$got" ] || { echo "::error::the AI engine's download doesn't match its checksum"; exit 1; }
if [ "$1" = windows ]; then
  A=dist/Roxxe/ai; mkdir -p "$A"
  7z x -y -bso0 -bsp0 "-o$A" "$T/$F" '-xr!cuda*' '-xr!mlx*' '-xr!rocm*' '-xr!vulkan*'
  mv "$A/ollama.exe" "$A/RoxxeBrain.exe"
else
  A=dist/roxxe/ai; mkdir -p "$A"
  tar --zstd -xf "$T/$F" -C "$A" --exclude='*cuda*' --exclude='*mlx*' --exclude='*rocm*' --exclude='*vulkan*' --exclude='*jetpack*'
  mv "$A/bin/ollama" "$A/bin/roxxe-brain"
fi
curl -sSfL -o "$A/LICENSE-ollama.txt" https://raw.githubusercontent.com/ollama/ollama/main/LICENSE
rm -rf "$T"; du -sh "$A"
