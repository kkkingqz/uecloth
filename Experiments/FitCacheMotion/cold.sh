#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
e=Experiments/FitCacheMotion
d=$(trp_result_directory "$PWD/Artifacts/FitCacheMotion" Teagan_Simon_rebuild_cache_three)
echo "$d"
cp "$e"/{series.md,cold.py,cold.sh} "$d"
g++ -std=c++17 -O3 -shared -fPIC Automation/shirt-placement.cpp -o "$d/search.so" >"$d/gcc.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
time timeout 900 .venv-anny/bin/python "$e/cold.py" "$PWD/Artifacts/GarmentOpening/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams" "$PWD/Artifacts/GarmentRelease/2026-12-16_05-11-38Z_Anny_Teagan_Simon_pairs_Chaos_release" "$d" >"$d/prepare.log" 2>&1
