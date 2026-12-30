#!/usr/bin/env bash
# Build the pure numerical routines or replay an explicitly listed group of snapshots.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "$1")
shift
compiler=${CXX:-g++}
if (( $# == 0 )); then
    mkdir -p "$out"
    flags=(-std=c++20 -ffp-contract=off -O3 -Wall -Wextra)
    if [[ ${SANITIZE:-0} = 1 ]];then
        flags+=(-O1 -g -fno-omit-frame-pointer -no-pie -fno-pie -fsanitize=address,undefined -fno-sanitize-recover=all)
    fi
    for unit in test variants verify motion graph backward; do
        test ! -e "$out/$unit"
        "$compiler" "${flags[@]}" "$src/$unit.cpp" -o "$out/$unit"
    done
    "$out/test"
else
    "$out/variants" "$@"
    result=0
    "$out/verify" "$@" || result=$?
    for sample in "$@";do
        "$out/motion" "$sample"
    done
    exit "$result"
fi
