#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=Artifacts/HybridCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Blender_"$4"_rate"$5"_450steps
echo "$out"
mkdir -p "$out"
cp Experiments/HybridCloth/{independent.py,independent.sh,series.md} "$out"
sha256sum "$1/cache/$4"/{index.json,placement.npz} "$2/$4.npz" "$3/body.npy" >"$out/inputs.sha256"
timeout -k 5 900 "${BLENDER:-blender}" -b --factory-startup -t 3 -noaudio --python-exit-code 1 \
  -P "$out/independent.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "$1" "$2" "$3" "$out" "$4" "$5" >"$out/run.log" 2>&1
(cd "$out";sha256sum * >SHA256SUMS)
