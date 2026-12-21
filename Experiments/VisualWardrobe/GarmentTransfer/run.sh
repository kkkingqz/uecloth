#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root="$PWD/Artifacts/VisualWardrobe"
out=$(trp_result_directory "$root" V04_2_L_SBT_Unseen_Garment_Transfer)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
matrix="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
patterns="$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary"
rigs="$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
basis="$root/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
export PYTHONPATH="$matrix/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_THREAD_LIMIT=2
sf=Experiments/BakedWardrobe/SideFX
py="$PWD/.venv-anny/bin/python"
mat=Patterns/Womenswear/fabrics.json
(cd "$patterns"; sha256sum --quiet -c ../results.sha256)
sha256sum "$here"/{geometry.cpp,transfer.py,study.py,run.sh} "$here/../PatternResource/fit_inputs.py" \
    "$sf/AdaptiveCore/audit.cpp" "$sf/BodyRig/clearance.cpp" Experiments/GarmentRelease/contacts.cpp \
    Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} "$patterns"/../results.sha256 \
    "$patterns/stand.csv" "$patterns"/W*/pattern.{json,npz} "$mat" "$rigs"/{S,B,T}/rig.npz \
    "$basis"/{S,B,T}/basis.npz "$matrix"/{S,B,T}/rig.npz > "$out/inputs.sha256"
g++ -std=c++17 -O3 -fPIC -fopenmp -shared -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/geometry.cpp" -o "$out/geometry.so"
for name in primary repeat; do
    mkdir "$out/$name"
    time "$py" "$here/study.py" "$out/$name" "$out/geometry.so" "$patterns" "$matrix" "$rigs" "$basis" "$mat"
done
(cd "$out/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
