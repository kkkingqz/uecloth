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
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
manifest() {
    sha256sum "$here"/*.{py,sh,cpp} "$here/../TissueMotion/observations.py" \
        "$sf/AdaptiveCore/audit.cpp" "$sf/BodyRig/clearance.cpp" Experiments/GarmentRelease/contacts.cpp \
        Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} "$rigs"/{S,B,T}/rig.npz \
        "$reserve"/{S,B,T}/{controls,Reserve}.npz "$basis"/{S,B,T}/basis.npz
}
case ${1:-full} in
    manifest) manifest; exit ;;
    full) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$base" V03_1_Anny_Static_Compression_and_Volume)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
git status -sb >>"$out/base"
manifest >"$out/inputs.sha256"
g++ -std=c++17 -shared -fopenmp -fPIC -O3 -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/inspect.cpp" -o "$out/inspect.so"
for name in primary repeat; do
    for task in series hold; do
        time "$py" "$here/$task.py" "$out/inspect.so" "$rigs" "$reserve" "$basis" "$out/$name"
    done
    "$py" "$here/profiles.py" "$out/inspect.so" "$rigs" "$reserve" "$basis" "$out/$name" "$out/$name"
done
(cd "$out/primary"; sha256sum *.csv *.svg {S,B,T}/*.{npy,npz} >../results.sha256)
(cd "$out/repeat"; sha256sum -c ../results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
