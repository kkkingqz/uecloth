#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/GarmentCompression
out="$PWD/Artifacts/GarmentCompression/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_30_fit_comparison"
echo "$out"
mkdir -p "$out"
timeout -k 5 300 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
    -P "$p/fit_results.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
    -- "$1" "$out" "$2" >"$out/fit.log" 2>&1
cat "$out/fit.csv"
