#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
ulimit -c 0
LD_LIBRARY_PATH="$2/../bin/linux64" python3 -B -X faulthandler "$here/test.py" "$@"
