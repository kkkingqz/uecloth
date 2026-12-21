#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
here=Experiments/VisualWardrobe/WaistSupport
prior=Experiments/VisualWardrobe/BeltRetention
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/$prior:$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
out=$1
while read -r name base mode; do
    path="$out/$name/motion/W49"
    if [[ ${2:-} == follow ]]; then
        until [[ -s "$path/exit.json" ]]; do sleep 5; done
    fi
    grep -q '"exit": 0' "$path/exit.json"
    .venv-anny/bin/python "$prior/measure.py" "$out" data "$name"
    .venv-anny/bin/python "$here/cuts.py" "$out" "$name"
done < "$here/jobs.txt"
