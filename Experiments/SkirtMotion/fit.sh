#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
e=Experiments/SkirtMotion
d=$(trp_result_directory "$PWD/Artifacts/SkirtMotion" Anny_20_skirts_two_cuts_three_sizes_480)
echo "$d"
cp "$e"/{placement.py,pattern.py,fit.sh,series.md} "$d"
g++ -O3 -std=c++17 -shared -fPIC Automation/shirt-placement.cpp -o "$d/search.so" >"$d/build.log" 2>&1
g++ -O3 -std=c++17 -shared -fPIC -IAutomation Experiments/GarmentOpening/check.cpp -o "$d/crossings.so" >>"$d/build.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
time timeout 1800 .venv-anny/bin/python "$e/placement.py" "$PWD/Artifacts/GarmentOpening/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams" "$d" >"$d/run.log" 2>&1
