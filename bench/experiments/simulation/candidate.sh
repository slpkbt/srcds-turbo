#!/usr/bin/env bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
repo=$(realpath "$src/../../..")
out=$(realpath -m "${1:?choose a new output directory}")
mkdir "$out"
compiler=${CXX:-g++}
flags=(-std=c++20 -O3 -fPIC -ffp-contract=off -fvisibility=hidden
    -fvisibility-inlines-hidden -ffunction-sections -fdata-sections -I"$repo/native")
"$compiler" "${flags[@]}" -Dgmod13_open=open_post -Dgmod13_close=close_post \
    -c "$src/post/special/post.cpp" -o "$out/post.o"
"$compiler" "${flags[@]}" -shared '-DTURBO_VERSION="1.0.0"' "$src/bridge.cpp" "$out/post.o" \
    -static-libgcc -static-libstdc++ -pthread -ldl -Wl,--gc-sections,-z,defs,--build-id=none \
    -o "$out/gmsv_srcds_turbo_linux64.dll"
python3 -B "$src/assemble.py" "$out/srcds_turbo"
sha256sum "$out/gmsv_srcds_turbo_linux64.dll"
