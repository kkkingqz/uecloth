#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
root="$PWD/Artifacts/VisualWardrobe"
out=$(realpath "${1:?analysis directory}")
capture="${2:-$root/2026-12-20_14-37-06Z_V03_5_UE_Anny_Motion_Layers}"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
mkdir "$out/sweep"
exec >"$out/sweep/run.log" 2>&1
sha256sum --quiet -c "$out/inputs.sha256"
sha256sum "$here"/sweep.{sh,py} "$out/inspect.so" "$capture/captures.sha256" >"$out/sweep/inputs.sha256"
for name in primary repeat; do
    time "$PWD/.venv-anny/bin/python" "$here/sweep.py" "$out/sweep/$name.csv" "$capture/$name" \
        "$out/inspect.so" "$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia" \
        "$root/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve" \
        "$root/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
done
cmp "$out/sweep/primary.csv" "$out/sweep/repeat.csv"
(cd "$out/sweep"; sha256sum *.csv > results.sha256)
echo complete
