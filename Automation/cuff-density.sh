#!/usr/bin/env bash
# Compare identical arm samples at the original and half axial pitch, then
# stress the coarser simulation with an immediate change of rest perimeter.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/Cuff" "Anny_Grid_2.5mm_1.25mm_Cycle_30_27_30cm")
echo "$out"
for rows in 49 97; do
    TRP_ARM_ROWS=$rows ./Automation/anny.sh > "$out/export-$rows.log"
done
export TRP_CUFF_GAP_MM=1 TRP_CUFF_NEIGHBORS=4 TRP_CUFF_VOLUME=free
export TRP_CUFF_SIGMA_MM=5 TRP_CUFF_CYCLE_CM=27
runs=()
for variant in 49-12 49-60 97-60 49-1; do
    rows=${variant%-*}
    input=$(head -n1 "$out/export-$rows.log")
    TRP_CUFF_RAMP=${variant#*-} ./Automation/cuff.sh "$input" > "$out/run-$variant.log" 2>&1 || {
        tail -n12 "$out/run-$variant.log" >&2
        exit 1
    }
    run=$(head -n1 "$out/run-$variant.log")
    runs+=("$run")
    echo "$run" | tee -a "$out/runs.txt"
done
.venv-anny/bin/python Automation/cuff-report.py "${runs[@]}" --output "$out" > "$out/summary.log"
(cd "$out" && sha256sum compare.html comparison.csv > SHA256SUMS)
