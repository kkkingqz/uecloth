#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/StockCloth
base=Artifacts/GarmentFitting/2026-12-15_17-28-32-660187248Z_Stage1_Anny_A_Teagan_Simon
out=Artifacts/StockCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_Teagan_32_34_scenario
echo "$out"
mkdir -p "$out"
cp "$p"/{prepare.py,series.md} "$out"
(cd "$base" && sha256sum --quiet -c SHA256SUMS)
timeout -k 4 120 "${BLENDER:-blender}" -b --factory-startup -t 3 -noaudio --python-exit-code 1 \
  -P "$out/prepare.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "$base" "$out" >"$out/log" 2>&1
(cd "$out" && sha256sum * >SHA256SUMS)
