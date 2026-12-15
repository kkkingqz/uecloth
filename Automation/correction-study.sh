#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
panels=$(realpath "${1:?result of panel-study.sh}")
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_One_Two_Four_Corrections_Per_Frame)
echo "$out"
echo "$panels" >"$out/panels.txt"
export OPENBLAS_NUM_THREADS=1
for group in RateBodice RateFull;do
    ./Automation/loaded-shirt.sh "$out" "$group" >"$out/$group.log" 2>&1
done
.venv-anny/bin/python Automation/correction-report.py "$out" >"$out/report.log" 2>&1
.venv-anny/bin/python Automation/correction-onset.py "$out" >"$out/onset.log" 2>&1
.venv-anny/bin/python Automation/correction-chart.py "$out" >"$out/comparison.html" 2>"$out/chart.log"
