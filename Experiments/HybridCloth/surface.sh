#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
cp Experiments/HybridCloth/surface.py "$3/"
timeout -k 5 300 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
    -P "$3/surface.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
    -- "$1" "$2" "$3" "$3" "$4" >"$3/surface.log" 2>&1
