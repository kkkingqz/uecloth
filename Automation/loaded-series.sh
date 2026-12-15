#!/usr/bin/env bash
# Run after the local module build and smoke check. Never package or publish.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
prior=$(realpath "${1:?garment-ease.py result directory}")
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_Full_Weight_Hold_Motion_Ease_and_Fixed_Step)
echo "$out"
echo "$prior" >"$out/previous.txt"
export OPENBLAS_NUM_THREADS=1
run_group(){
    ./Automation/loaded-shirt.sh "$out" "$1" >"$out/$1.log" 2>&1
}
run_group Hold
run_group Move
./Automation/prepare-loaded-cuts.sh "$out" "$prior" >"$out/cuts.log" 2>&1
for group in Girth Shape Fold;do run_group "$group";done
.venv-anny/bin/python Automation/direct-shirt-motion.py "$grid" "$out/direct" >"$out/direct.log" 2>&1
for group in Bend Turn Elbow;do
    (cd "$out/direct/$group"; sha256sum ?/width-100/{*.bin,*.npz,input.txt,sport/fit.*} >SHA256SUMS)
    run_group "$group"
done
run_group Free
./Automation/timed-sleeve.sh "$out" fixed >"$out/fixed.log" 2>&1
g++ -std=c++17 -O3 -fopenmp Automation/tube-check.cpp -o "$out/tube-check" >"$out/tube-build.log" 2>&1
.venv-anny/bin/python Automation/tube-check.py "$out" fixed >"$out/tube.log" 2>&1
.venv-anny/bin/python Automation/loaded-report.py "$out" >"$out/report.log" 2>&1
.venv-anny/bin/python Automation/loaded-chart.py "$out" "$prior" >"$out/comparison.html" 2>"$out/chart.log"
