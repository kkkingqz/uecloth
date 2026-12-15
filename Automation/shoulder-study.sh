#!/usr/bin/env bash
# Requires UE editor module and an existing loaded-series.sh result.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
previous=$(realpath "${1:?loaded-series.sh result}")
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_Shoulder_Release_Sliding_and_Surface_Load)
echo "$out"
echo "$previous" >"$out/previous.txt"
mkdir "$out/direct"
cp -a "$previous/direct/Elbow" "$out/direct/"
export OPENBLAS_NUM_THREADS=1
for group in ShoulderA ShoulderC FlexA FlexC ShoulderJointA ShoulderJointC FlexJointA FlexJointC;do
    ./Automation/loaded-shirt.sh "$out" "$group" >"$out/$group.log" 2>&1
done
.venv-anny/bin/python Automation/shoulder-report.py "$out" >"$out/report.log" 2>&1
.venv-anny/bin/python Automation/shoulder-strain.py "$out" >"$out/strain.log" 2>&1
.venv-anny/bin/python Automation/shoulder-chart.py "$out" >"$out/contact.html" 2>"$out/chart.log"
