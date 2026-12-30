#!/usr/bin/env bash
# Build in a new lab directory. The script does not touch an installed game.
set -eu
sdk=$(realpath "$1")
out=$(realpath -m "$2")
src=$(cd "$(dirname "$0")" && pwd)
repo=$(realpath "$src/../../..")
test -f "$sdk/public/eiface.h"
if test -e "$out"; then echo "Choose a new output directory" >&2; exit 1; fi
mkdir -p "$out"
compiler=${CXX:-g++}
flags=(-std=c++20 -O3 -fPIC -ffp-contract=off -fvisibility=hidden
    -I"$repo/native" -I"$src" -ffunction-sections -fdata-sections
    -fvisibility-inlines-hidden -DPLATFORM_64BITS -DGAME_DLL -DRAD_TELEMETRY_DISABLED
    -DGMOD_USE_SOURCESDK -DCOMPILER_GCC -DPOSIX -D_POSIX -DLINUX -D_LINUX -DGNUC
    -DNO_MALLOC_OVERRIDE -isystem "$sdk/common" -isystem "$sdk/public"
    -isystem "$sdk/public/tier0" -isystem "$sdk/public/tier1"
    -isystem "$sdk/game/shared" -isystem "$sdk/game/server" -Wl,--gc-sections,-z,defs)
trace=(-DSWDS -D_DLL_EXT=.so -DDBGFLAG_STRINGS_STRIP -DTIER0_DLL_EXPORT)
link=(-pthread -ldl -Wl,--build-id=none)
"$compiler" "${flags[@]}" -shared "$src/spatial.cpp" "$src/combined.cpp" -DSST_COMBINED \
    '-DTURBO_VERSION="1.0.0"' -static-libgcc -static-libstdc++ "${link[@]}" \
    -o "$out/gmsv_srcds_turbo_linux64.dll"
python3 -B "$src/assemble.py" "$out/srcds_turbo"
for unit in interfaces observe spatial lookahead; do
    "$compiler" "${flags[@]}" -shared "$src/$unit.cpp" "${link[@]}" -o "$out/$unit.so"
done
"$compiler" "${flags[@]}" -DSST_BATCH_LAB -shared "$src/spatial.cpp" "${link[@]}" -o "$out/batch.so"
"$compiler" "${flags[@]}" "${trace[@]}" -O2 -shared "$src/trace/module.cpp" "${link[@]}" -o "$out/trace.so"
"$compiler" "${flags[@]}" "${trace[@]}" "$src/check_geometry.cpp" "${link[@]}" -o "$out/check_geometry"
"$compiler" "${flags[@]}" "${trace[@]}" "$src/trace/components.cpp" "${link[@]}" -o "$out/check_trace"
"$compiler" "${flags[@]}" "${trace[@]}" -O2 -shared "$src/trace/hybrid/module.cpp" "${link[@]}" -o "$out/hybrid.so"
"$compiler" "${flags[@]}" "${trace[@]}" "$src/trace/hybrid/components.cpp" "${link[@]}" -o "$out/check_hybrid"
"$compiler" -std=c++20 -O2 -pthread "$src/check_workers.cpp" -o "$out/check_workers"
"$out/check_geometry"
"$out/check_trace"
"$out/check_hybrid"
"$out/check_workers"

# Standalone controls only. No sanitizer is linked into any server payload.
if [[ ${SANITIZE:-0} == 1 ]]; then
    checks=(-O1 -g -fno-omit-frame-pointer -fno-pie -no-pie
        # SDK ConVar RTTI is provided only inside the game process.
        -fsanitize=address,undefined -fno-sanitize=vptr -fno-sanitize-recover=all)
    for unit in check_geometry trace/components trace/hybrid/components check_workers; do
        binary="$out/${unit//\//_}_san"
        "$compiler" "${flags[@]}" "${trace[@]}" "${checks[@]}" "$src/$unit.cpp" "${link[@]}" -o "$binary"
        "$binary"
    done
fi
