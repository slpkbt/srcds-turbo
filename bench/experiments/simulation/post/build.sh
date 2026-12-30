#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=${1:?Set the SRCDS Turbo source directory}
out=${2:?Set a lab output file}
"${CXX:-g++}" -std=c++20 -Wall -Wextra -Werror -O3 -fPIC -shared -ffp-contract=off -fvisibility=hidden -I"$repo/native" "$here/post.cpp" -pthread -ldl -Wl,-z,defs,--build-id=none -o "$out"
sha256sum "$out"
