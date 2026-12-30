#!/usr/bin/env bash
# Usage: SH_SOURCE=/path/to/core/sourcehook SANITIZE=1 bash build.sh SDK COMMON OUT
set -euo pipefail
sdk=$(realpath "$1")
common=$(realpath "$2")
out=$(realpath -m "$3")
src=$(cd "$(dirname "$0")" && pwd)
repo=$(realpath "$src/../../..")
compiler=${CXX:-g++}
test -f "$sdk/public/eiface.h"
test -f "$common/include/GarrysMod/Lua/Interface.h"
mkdir "$out"
flags=(-fPIC -fvisibility=hidden -O3 -ffp-contract=off -std=c++20
    -I"$repo/native" -I"$src/../direct" -I"$src" -isystem "$common/include"
    -DSWDS -D_DLL_EXT=.so -DDBGFLAG_STRINGS_STRIP -DTIER0_DLL_EXPORT
    -Wl,--build-id=none,-z,defs -ffunction-sections -fdata-sections -fvisibility-inlines-hidden
    -DPLATFORM_64BITS -DGAME_DLL -DRAD_TELEMETRY_DISABLED -DGMOD_USE_SOURCESDK
    -DCOMPILER_GCC -DPOSIX -D_POSIX -DLINUX -D_LINUX -DGNUC -DNO_MALLOC_OVERRIDE
    -isystem "$sdk/common" -isystem "$sdk/public" -isystem "$sdk/public/tier0"
    -isystem "$sdk/public/tier1" -isystem "$sdk/game/shared" -isystem "$sdk/game/server"
    -Wl,--gc-sections -pthread -ldl)
bash "$src/candidate.sh" "$out/candidate"
for unit in check_movement check_slide compare_motion; do
    "$compiler" -std=c++20 -O3 -ffp-contract=off "$src/$unit.cpp" -o "$out/$unit"
done
"$out/check_movement"
"$out/check_slide"
python3 -B "$src/test_compare_motion.py" "$out/compare_motion"
for unit in shadow typed; do
    "$compiler" "$src/$unit.cpp" "${flags[@]}" -shared -o "$out/$unit.so"
done
if [[ -n ${SH_SOURCE:-} ]]; then
    mkdir "$out/obj"
    for unit in sourcehook sourcehook_impl_{chookidman,chookmaninfo,cproto,cvfnptr}; do
        "$compiler" -I"$SH_SOURCE" -DSH_GCC -DPOSIX -DLINUX -DGNUC -DPLATFORM_64BITS -D_LINUX \
            -fPIC -fvisibility=hidden -fvisibility-inlines-hidden -std=c++17 -O2 \
            -c "$SH_SOURCE/$unit.cpp" -o "$out/obj/$unit.o"
    done
    zone() {
        local name=$1
        shift
        "$compiler" "$src/zones.cpp" "${flags[@]}" -std=c++17 -I"$SH_SOURCE" "$out"/obj/*.o \
            "$@" -shared -o "$out/$name.so"
    }
    zone zones
    zone command -DCHECK_COMMAND
    zone rays -DMEASURE_RAYS
    zone ground -DMEASURE_RAYS -DCHECK_GROUND
    zone retry -DMEASURE_RAYS -DCHECK_GROUND -DTIME_GROUND
fi
if [[ ${SANITIZE:-0} == 1 ]]; then
    for unit in check_movement check_slide compare_motion; do
        "$compiler" -std=c++20 -O1 -g -fno-omit-frame-pointer -ffp-contract=off -no-pie -fno-pie \
            -fsanitize=address,undefined -fno-sanitize-recover=all "$src/$unit.cpp" -o "$out/${unit}_san"
    done
    "$out/check_movement_san"
    "$out/check_slide_san"
    python3 -B "$src/test_compare_motion.py" "$out/compare_motion_san"
fi
