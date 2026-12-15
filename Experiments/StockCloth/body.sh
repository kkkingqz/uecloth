#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=Artifacts/StockCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_full_body_check
echo "$out"
mkdir "$out"
cp Experiments/StockCloth/body.py "$out/"
timeout -k 3 180 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
  -P "$out/body.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "$1" "$out" >"$out/log" 2>&1
(cd "$out"; sha256sum * >SHA256SUMS)
