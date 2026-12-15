#!/usr/bin/env bash
set -euo pipefail
{
cd "$(dirname "$0")/../.."
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_Simon_cloth_comparison
echo "$out"
mkdir -p "$out"
cp Experiments/GarmentFitting/material_checks.{py,sh} "$out/"
echo 'Сопоставить два материала при равных распределённых силах в трёх направлениях, изгиб и наклон с трением и без него. 26 образцов, 120 кадров, три повтора. Лимит 240 с на серию, остановить при нечисловом результате. Зафиксировать измеренные различия и пробелы.' >"$out/test.txt"
for n in 1 2 3; do
    mkdir "$out/$n"
    timeout -k 3 240 "${BLENDER:-blender}" -b --factory-startup -t 3 --python-exit-code 1 \
        -P "$out/material_checks.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
        -- "$out/$n" >"$out/$n/cloth.log" 2>&1
done
(cd "$out";sha256sum */* material_checks.* test.txt >SHA256SUMS)
}
