#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Blender_Cloth_load_controls
echo "$out"
mkdir -p "$out"
cp Experiments/GarmentFitting/load_tests.{py,sh} "$out/"
echo "Проверить знак и симметрию отклика на гравитацию, перенос в пространстве, влияние массы и изгиба. 5 сцен по 120 кадров, 180 с суммарно. Остановить отдельный образец при ошибке, проверить смещение края, не использовать отклик с неверным знаком как эталон." >"$out/test.txt"
if [[ "${1:-standard}" == isolate ]]; then
    echo "Две сцены по 120 кадров. Отдельно проверить демпфирование изгиба, жесткость, число подшагов, массу и одинаковую распределенную силу для трех положений. Остановка при сбое образца или по лимиту 180 с." >"$out/test.txt"
fi
timeout -k 5 180 "${BLENDER:-blender}" -b --factory-startup -t 4 -noaudio --python-exit-code 1 \
    -P "$out/load_tests.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
    -- "${1:-standard}" "$out/data" >"$out/test.log" 2>&1
(cd "$out" && sha256sum load_tests.{py,sh} data/*.csv test.* >SHA256SUMS)
