#!/usr/bin/env bash
set -euo pipefail
{
cd "$(dirname "$0")/../.."
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_opening_paths
echo "$out"
mkdir -p "$out"
cp Experiments/GarmentFitting/donning.{py,sh} "$out/"
echo 'Сравнить три наклона сечения головы, два набора из четырнадцати поз кисти с отдельной пробой большого пальца и прямой перенос целой футболки сверху. Проверить петлю по всей длине прохода и столкновения позы. Пересечение отвергает только проверенный путь. Лимит 120 с.' >"$out/test.txt"
timeout -k 4 120 "${BLENDER:-blender}" -b --factory-startup -t 3 --python-exit-code 1 \
  -P "$out/donning.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "${ANNY_ROOT:?provide Anny A}" "$1" "$out" >"$out/check.log" 2>&1
(cd "$out";sha256sum * >SHA256SUMS)
}
