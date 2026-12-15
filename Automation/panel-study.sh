#!/usr/bin/env bash
# Local UE experiment, without additional shoulder support.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_Sleeve_and_Bodice_Gravity_Five_Second_Hold)
echo "$out"
export OPENBLAS_NUM_THREADS=1
for group in Panels Matched;do
    ./Automation/loaded-shirt.sh "$out" "$group" >"$out/$group.log" 2>&1
done
.venv-anny/bin/python Automation/panel-report.py "$out" >"$out/analysis.log" 2>&1
.venv-anny/bin/python Automation/panel-chart.py "$out" >"$out/comparison.html" 2>"$out/chart.log"
