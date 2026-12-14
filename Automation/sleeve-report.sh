#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "$1")
(cd "$out" && sha256sum --quiet -c SHA256SUMS)
g++ -O3 -std=c++17 -fopenmp Automation/sleeve-intersections.cpp -o "$out/intersections"
args=()
script=Automation/sleeve-report.py
if grep -q 'raise_deg' "$out/trials.csv"; then
    args=(--layers)
    script=Automation/sleeve-layers-report.py
fi
(cd "$out" && OMP_NUM_THREADS=6 ./intersections "${args[@]}" *.f32 >pairs.csv)
.venv-anny/bin/python "$script" "$out" | tee "$out/summary.txt"
