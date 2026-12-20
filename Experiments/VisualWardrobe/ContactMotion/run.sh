#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root="$PWD/Artifacts/VisualWardrobe"
capture="${1:-$root/2026-12-20_14-37-06Z_V03_5_UE_Anny_Motion_Layers}"
out=$(trp_result_directory "$root" V03_5_Anny_Contact_and_Secondary_Motion)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
rigs="$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
reserve="$root/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve"
basis="$root/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
py=$PWD/.venv-anny/bin/python
sf=Experiments/BakedWardrobe/SideFX
sha256sum "$here"/{layers.py,audit.py,trace.py,surface.cpp,run.sh} "$here/../MovingContact/slide.py" \
    "$here/../Coverage"/{bands,measure}.py "$here/../StaticCompression"/{inspect.cpp,geometry.py,series.py} \
    "$here/../CompressionSources"/{common,spread}.py "$here/../Reserve"/{motion,sections}.py \
    "$here/../TissueMotion/observations.py" "$here/../BodyVariants/compare.py" "$here/../Body/dense_motion.py" \
    "$sf/AdaptiveCore/audit.cpp" "$sf/BodyRig/clearance.cpp" Experiments/GarmentRelease/contacts.cpp \
    Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} "$rigs"/{S,B,T}/{rig,Reserve}.npz \
    "$reserve"/{S,B,T}/controls.npz "$basis"/{S,B,T}/basis.npz "$capture"/{captures,inputs}.sha256 >"$out/inputs.sha256"
g++ -std=c++17 -O3 -fPIC -fopenmp -shared -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/surface.cpp" -o "$out/inspect.so"
for name in primary repeat; do
    (cd "$capture/$name"; sha256sum --quiet -c ../captures.sha256)
    mkdir "$out/$name"
    args=("$out/$name" "$capture/$name" "$out/inspect.so" "$rigs" "$reserve" "$basis")
    "$py" "$here/trace.py" "${args[@]}" > "$out/$name/trace.log" 2>&1 &
    pid=$!
    time "$py" "$here/audit.py" "${args[@]}"
    wait "$pid"
done
(cd "$out/primary"; sha256sum *.csv >../results.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
