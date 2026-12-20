#!/usr/bin/env bash
# V02.5 reuses an intact V02.4 pack. Override with a fresh V02.4 export if needed.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/VisualWardrobe"
editor="$base/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds/ControlTrial/Precision16/Editor"
motion="$base/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
basis="$base/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
src=${TISSUE_PACK:-"$base/2026-12-20_12-39-07Z_V02_4_Interactive_Tissue_Controls/data"}
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
manifest() {
    sha256sum Source/TRP/{TRP.cpp,TRP.Build.cs,Private/TissueLab/*} "$here"/*.{sh,py} \
        "$here/../Reserve/motion.py" "$here/../BodyVariants/compare.py" \
        "$here/../TissueMotion/"{observations.py,check_contacts.py,surface_pairs.cpp} \
        Experiments/GarmentRelease/contacts.cpp "$src"/*.{txt,bin} "$editor"/{S,B,T}/mesh.bin \
        "$editor/profiles.txt" "$motion"/{S,B,T}/{rig,Reserve}.npz "$basis"/{S,B,T}/basis.npz
}
case ${1:-full} in
    manifest) manifest; exit ;;
    export|full) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$base" V02_5_Frame_Pacing_and_New_Motion)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
git status -sb >>"$out/base"
manifest >"$out/inputs.sha256"
time "$py" "$here/reach.py" "$src" "$out/pack" "$editor" "$motion"
(cd "$out/pack"; sha256sum *.bin *.txt >../pack.sha256)
if [[ ${1:-full} == export ]]; then echo exported; exit; fi
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
for name in check repeat; do
    "$here/editor.sh" "$out/pack" timing "$out/$name" >"$out/$name.log" 2>&1
    grep TRP_TISSUE_TIMING_COMPLETE "$out/$name.log"
done
(cd "$out/check"; sha256sum *.csv *.bin >../checks.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../checks.sha256)
mkdir "$out/results"
g++ -std=c++17 -shared -fopenmp -fPIC -O3 -IAutomation -IExperiments/GarmentRelease \
    "$here/../TissueMotion/surface_pairs.cpp" -o "$out/results/contacts.so"
"$py" "$here/timing.py" "$out/pack" "$out/check" "$out/results" "$motion" "$basis"
"$here/editor.sh" "$out/pack" preview "$out/preview" >"$out/preview.log" 2>&1
grep TRP_TISSUE_PREVIEW_COMPLETE "$out/preview.log"
for shot in start squat turn focus reach; do test -s "$out/preview/$shot.png"; done
(cd "$out/results"; sha256sum *.csv >SHA256SUMS)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
