#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/VisualWardrobe"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6 PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
input=$(realpath "${1:?pass the complete MovingContact output directory}")
sha256sum --quiet -c "$input/inputs.sha256"
out=$(trp_result_directory "$base" V03_4_B_T_Waist_Reverse_1mm)
echo "$out"
exec >"$out/run.log" 2>&1
sha256sum "$here"/{reverse.py,run.sh} "$input"/{inputs.sha256,inspect.so} >"$out/inputs.sha256"
for name in primary repeat; do
    time "$PWD/.venv-anny/bin/python" -B "$here/reverse.py" "$out/$name.csv" "$input/inspect.so" \
        "$base/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia" \
        "$base/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve" \
        "$base/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
done
cmp "$out/primary.csv" "$out/repeat.csv"
(cd "$out"; sha256sum primary.csv repeat.csv >results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
