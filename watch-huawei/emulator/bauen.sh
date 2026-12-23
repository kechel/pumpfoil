#!/bin/sh
# Baut den Emulator nach ~/huawei-lite-engine/bau (32 Bit wie die Uhr; BITS=64 fuer den 64-Bit-Bau).
# Braucht g++ mit -m32 (Debian: gcc-multilib g++-multilib) und cmake/ninja (hier per venv, falls nicht vorhanden).
set -e
cd "$(dirname "$0")"
W="${LITE_ENGINE:-$HOME/huawei-lite-engine}"; B="${BITS:-32}"
[ -x "$W/.venv/bin/cmake" ] && PATH="$W/.venv/bin:$PATH"
command -v cmake >/dev/null || { python3 -m venv "$W/.venv"; "$W/.venv/bin/pip" -q install cmake ninja; PATH="$W/.venv/bin:$PATH"; }
cmake -S . -B "$W/bau$B" -G Ninja -DBITS="$B" -DQ="$W/quellen" >/dev/null
cmake --build "$W/bau$B"
echo "$W/bau$B/lite-emu"
