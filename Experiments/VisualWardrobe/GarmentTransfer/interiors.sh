#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath "${1:?main result directory required}")
cd "$here/../../.."
root="$PWD/Artifacts/VisualWardrobe"
matrix="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
patterns="$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary"
rigs="$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
basis="$root/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
export PYTHONPATH="$matrix/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_THREAD_LIMIT=2
mkdir "$out/interiors"
exec >"$out/interiors/run.log" 2>&1
sha256sum --quiet -c "$out/inputs.sha256"
sha256sum --quiet -c "$out/anchors/inputs.sha256"
sha256sum "$here"/interiors.{py,sh} "$here/../ProfileTransfer/locate.cpp" "$out"/anchors/results.sha256 > "$out/interiors/inputs.sha256"
g++ -std=c++17 -fPIC -O3 -fopenmp -shared -IAutomation -IExperiments/GarmentRelease \
    "$here/../ProfileTransfer/locate.cpp" -o "$out/interiors/locate.so"
for name in primary repeat; do
    (cd "$out/anchors/$name"; sha256sum --quiet -c ../results.sha256)
    mkdir "$out/interiors/$name"
    time "$PWD/.venv-anny/bin/python" "$here/interiors.py" "$out/interiors/$name" "$out/geometry.so" \
        "$patterns" "$matrix" "$rigs" "$basis" "$out/anchors/$name"
done
(cd "$out/interiors/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/interiors/repeat"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$out/interiors/inputs.sha256"
echo complete
