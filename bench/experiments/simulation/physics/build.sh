#!/usr/bin/env bash
# Portable Linux x86-64 build. No server is started or modified.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
sdk=$(realpath "$1")
out=$(realpath -m "$2")
if [[ -e $out ]]; then echo "Choose a new output directory." >&2; exit 1; fi
root=${ROOT:-$(git -C "$src" rev-parse --show-toplevel)}
test -f "$root/native/lua_api.hpp"
test -f "$root/bench/experiments/direct/source_interface.hpp"
test -f "$sdk/public/vphysics_interface.h"
mkdir -p "$out"
compiler=${CXX:-g++}
flags=(-std=c++20 -O3 -fPIC -ffp-contract=off -fvisibility=hidden
    -I"$root/native" -I"$root/bench/experiments/direct" -ffunction-sections -fdata-sections
    -fvisibility-inlines-hidden -DPLATFORM_64BITS -DGAME_DLL -DRAD_TELEMETRY_DISABLED
    -DGMOD_USE_SOURCESDK -DCOMPILER_GCC -DPOSIX -D_POSIX -DLINUX -D_LINUX -DGNUC
    -DNO_MALLOC_OVERRIDE -isystem "$sdk/common" -isystem "$sdk/public"
    -isystem "$sdk/public/tier0" -isystem "$sdk/public/tier1"
    -isystem "$sdk/game/shared" -isystem "$sdk/game/server" -Wl,--gc-sections,-z,defs)
for unit in probe module; do
    "$compiler" "${flags[@]}" -shared "$src/$unit.cpp" -pthread -ldl -Wl,--build-id=none -o "$out/$unit.so"
done
# Explicit opt-in to recording. The location is compiled into the diagnostic.
if [[ -n "${SST_DIAG_DIR:-}" ]]; then
    target=$(realpath "$SST_DIAG_DIR")
    test -d "$target"
    for unit in recorder recorder_flags; do
        "$compiler" "${flags[@]}" "-DSST_DIAG_DIR=\"$target\"" -shared "$src/$unit.cpp" \
            -pthread -ldl -Wl,--build-id=none -o "$out/$unit.so"
    done
fi
bash "$src/offline.sh" "$out"
