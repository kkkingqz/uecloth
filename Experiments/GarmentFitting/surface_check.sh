#!/usr/bin/env bash
set -euo pipefail
{
cd "$(dirname "$0")/../.."
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_joined_surfaces
echo "$out"
mkdir -p "$out"
cp Experiments/GarmentFitting/surface_check.{py,sh} "$out/"
echo 'Свести швы на копии каждого состояния выдержки первого повтора. Проверить пересечения и расхождение двух сеток. Лимит 600 с.' >"$out/test.txt"
timeout -k 4 600 "${BLENDER:-blender}" -b --factory-startup -t 3 -noaudio --python-exit-code 1 \
  -P "$out/surface_check.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "${ANNY_ROOT:?provide Anny A}" "$1" "$2" "$out" >"$out/check.log" 2>&1
(cd "$out";sha256sum * >SHA256SUMS)
}
