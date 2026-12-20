#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/VisualWardrobe"
rigs="$base/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
reserve="$base/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve"
basis="$base/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
sf=Experiments/BakedWardrobe/SideFX
previous="$base/2026-12-20_14-03-20Z_V03_3_Anny_Coverage_and_Combined_Pressure/primary"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
manifest() {
    sha256sum "$here"/*.{py,sh} "$here/../Coverage"/{bands,measure}.py "$previous"/*.npz "$here/../StaticCompression"/{geometry.py,series.py,inspect.cpp} \
        "$here/../CompressionSources"/{common,spread}.py "$here/../Reserve/sections.py" "$here/../TissueMotion/observations.py" \
        "$sf/AdaptiveCore/audit.cpp" "$sf/BodyRig/clearance.cpp" Experiments/GarmentRelease/contacts.cpp \
        Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} "$rigs"/{S,B,T}/rig.npz \
        "$reserve"/{S,B,T}/{controls,Reserve}.npz "$basis"/{S,B,T}/basis.npz
}
case ${1:-full} in
    manifest) manifest; exit ;;
    full) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$base" V03_4_Anny_Travelling_Pressure_and_Slip)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
git status -sb >>"$out/base"
manifest >"$out/inputs.sha256"
g++ -std=c++17 -shared -fopenmp -fPIC -O3 -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/../StaticCompression/inspect.cpp" -o "$out/inspect.so"
"$py" -c 'import numpy,scipy,sys; print(sys.version,numpy.__version__,scipy.__version__)'
args=("$out/inspect.so" "$rigs" "$reserve" "$basis")
for name in primary repeat; do
    mkdir "$out/$name"
    "$py" "$here/fit_fields.py" "$out/$name" "$previous" "${args[@]}" > "$out/$name/profiles.log" 2>&1 &
    profiles=$!
    "$py" "$here/edge.py" "$out/$name" "${args[@]}" > "$out/$name/edge.log" 2>&1 &
    edges=$!
    time "$py" "$here/cycle.py" "$out/$name" "${args[@]}"
    wait "$profiles"
    wait "$edges"
done
(cd "$out/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/repeat"; sha256sum -c ../results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
