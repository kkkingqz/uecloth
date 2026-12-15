#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
run=$3
out=Artifacts/HybridCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Geometry_$(basename "$run" |cut -d_ -f3-)
echo "$out"
mkdir -p "$out"
cp Experiments/StockCloth/measure.py "$out/"
echo "$run" >"$out/run.txt"
(cd "$run";grep -v "  console.log$" SHA256SUMS | sha256sum --quiet -c -)
timeout -k 5 600 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
  -P "$out/measure.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "$1" "$2" "$run" "$out" >"$out/check.log" 2>&1
(cd "$out";sha256sum * >SHA256SUMS)
