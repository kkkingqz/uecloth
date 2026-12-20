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
py="$PWD/.venv-anny/bin/python"
mkdir "$out/detail"
exec >"$out/detail/run.log" 2>&1
prior="$root/2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion"
cache="$root/2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip/primary"
sha256sum "$here"/{continuity.py,location.cpp,location.py,detail.sh} "$prior"/full/*.bin "$cache"/*.npz \
    "$here/../TissueLab/timing.py" "$here/../TissueMotion/check_contacts.py" >"$out/detail/inputs.sha256"
g++ -std=c++17 -fPIC -fopenmp -shared -O3 -IAutomation -IExperiments/GarmentRelease "$here/location.cpp" -o "$out/detail/location.so"
for name in primary repeat; do
    args=("$capture/$name" "$out/inspect.so" "$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
          "$root/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve"
          "$root/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis")
    dst="$out/detail/$name"
    mkdir "$dst"
    "$py" "$here/continuity.py" "$dst" "$prior" "$cache" "${args[@]}"
    "$py" "$here/location.py" "$dst" "$out/detail/location.so" "${args[@]}"
done
(cd "$out/detail/primary"; sha256sum *.csv >../results.sha256)
(cd "$out/detail/repeat"; sha256sum --quiet -c ../results.sha256)
echo complete
