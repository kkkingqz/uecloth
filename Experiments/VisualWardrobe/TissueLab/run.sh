#!/usr/bin/env bash
# Run from the project checkout. Only input archives are shared with older studies.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/VisualWardrobe"
pose="$base/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton"
editor="$base/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds/ControlTrial/Precision16/Editor"
motion="$base/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
roll="$base/2026-12-20_11-41-00Z_V02_2_B_S_T_Local_Gravity"
basis="$base/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
prior="$base/2026-12-20_12-14-30Z_V02_3_UE_Secondary_Motion_B_S_T/analysis"
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
manifest() {
    sha256sum Source/TRP/{TRP.cpp,TRP.Build.cs,Private/TissueLab/*} "$here"/*.{sh,py} \
        "$here/../SecondaryMotion/prepare.py" "$here/../Reserve/motion.py" \
        "$here/../TissueMotion/"{observations.py,check_contacts.py,surface_pairs.cpp} \
        "$here/../BodyVariants/compare.py" Experiments/GarmentRelease/contacts.cpp \
        "$pose"/{S,B,T}/{stand,arms_up,bend,bend_arms,elbow,squat,turn,walk,wide_step,sit,leg_out}.npz \
        "$editor"/{S,B,T}/mesh.bin "$editor/profiles.txt" "$motion"/{S,B,T}/{rig,targets,Reserve}.npz \
        "$roll"/{S,B,T}/{rig,targets,Reserve}.npz "$basis"/{S,B,T}/basis.npz \
        "$prior"/{S,B,T}/{roll,motion}/displacements.npy
}
case ${1:-full} in
    manifest) manifest; exit 0 ;;
    export|full) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$base" V02_4_Interactive_Tissue_Controls)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/revision.txt"
git status --short >"$out/initial-tree.txt"
"$py" "$here/export.py" "$out/data" "$pose" "$editor" "$motion" "$roll" "$basis"
(cd "$out/data"; sha256sum *.bin *.txt >../data.sha256)
if [[ ${1:-full} == export ]]; then echo exported; exit; fi
manifest >"$out/inputs.sha256"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
grep TRP_SMOKE_READY "$out/smoke.log"
for name in check repeat; do
    "$here/editor.sh" "$out/data" check "$out/$name" >"$out/$name.log" 2>&1
    grep TRP_TISSUE_CHECK_COMPLETE "$out/$name.log"
done
(cd "$out/check"; sha256sum *.csv *.bin *.json >../checks.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../checks.sha256)
mkdir "$out/results"
g++ -std=c++17 -shared -fopenmp -fPIC -O3 -IAutomation -IExperiments/GarmentRelease \
    "$here/../TissueMotion/surface_pairs.cpp" -o "$out/results/contacts.so"
"$py" "$here/review.py" "$out/check" "$out/results" "$editor" "$motion" "$roll" "$basis" "$prior"
"$here/editor.sh" "$out/data" preview "$out/preview" >"$out/preview.log" 2>&1
grep TRP_TISSUE_PREVIEW_COMPLETE "$out/preview.log"
for shot in start squat turn focus; do test -s "$out/preview/$shot.png"; done
(cd "$out/results"; sha256sum *.csv >SHA256SUMS)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
