#!/bin/sh
# Builds native/build/dkh on Linux (the worker container, 2026-11-29): the Makefile's flags are macOS/clang-on-arm (-mcpu=native,
# -DLUA_USE_MACOSX); here -march=native, -DLUA_USE_LINUX, and -ldl -lm for Lua. Run from native/.
set -e
DKX=${DKX:-$HOME/dkx-build/DK-x86-AI/dkx}
LUASRC=${LUASRC:-$HOME/mame-0264-lto/3rdparty/lua/src}
mkdir -p build/lua
for c in "$LUASRC"/*.c; do
  b=$(basename "$c" .c)
  case "$b" in lua|luac) continue;; esac
  [ build/lua/$b.o -nt "$c" ] || clang -O2 -march=native -ffp-contract=off -DLUA_USE_LINUX -w -c -o build/lua/$b.o "$c"
done
clang++ -std=c++17 -O3 -march=native -ffp-contract=off -I"$DKX" -I"$LUASRC" -w -o build/dkh dkh.cpp plan.cpp rivsim.cpp "$DKX"/unity.cpp build/lua/*.o -lz -lm -ldl
echo "built build/dkh ($(stat -c %s build/dkh) bytes)"
