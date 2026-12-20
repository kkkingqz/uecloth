#!/usr/bin/env bash
# V02.3. From the project checkout, using read-only V02 reference archives.
set -euo pipefail
umask 077
ulimit -c 0
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
vw="$PWD/Artifacts/VisualWardrobe"
motion="$vw/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
roll="$vw/2026-12-20_11-41-00Z_V02_2_B_S_T_Local_Gravity"
basis="$vw/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
dir=$(trp_result_directory "$vw" V02_3_UE_Secondary_Motion_B_S_T)
echo "$dir"
exec >"$dir/run.log" 2>&1
git rev-parse HEAD >"$dir/revision.txt"
git status --short >"$dir/initial-tree.txt"
"$here/manifest.sh" "$motion" "$roll" "$basis" >"$dir/inputs.sha256"
./Automation/build.sh >"$dir/build.log" 2>&1
"$py" "$here/test_motion.py"
for pass in input repeat; do
    profiles=(B S T)
    if [[ $pass == repeat ]]; then profiles=(T S B); fi
    "$py" "$here/prepare.py" "$dir/$pass" "$motion" "$roll" "$basis" "${profiles[@]}"
    "$here/editor.sh" "$dir/$pass" >"$dir/editor-$pass.log" 2>&1
    grep TRP_SECONDARY_COMPLETE "$dir/editor-$pass.log"
done
(cd "$dir/input"; sha256sum ?/fields.bin ?/coeff.npy ?/*/*.bin >../outputs.sha256)
(cd "$dir/repeat"; sha256sum --quiet -c ../outputs.sha256)
./Automation/smoke.sh >"$dir/smoke.log" 2>&1
grep TRP_SMOKE_READY "$dir/smoke.log"
analysis="$dir/analysis"
args=("$analysis" "$motion" "$roll" "$basis")
"$py" "$here/reconstruct.py" "$dir/input" "${args[@]}" B S T
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$here/../TissueMotion/surface_pairs.cpp" "$here/../BodyVariants/silhouette.cpp" -o "$analysis/geometry.so"
"$py" "$here/geometry.py" "${args[@]}" B S T
"$py" "$here/measure.py" "${args[@]}"
"$py" "$here/gravity_control.py" "${args[@]}"
"$py" "$here/summary.py" "$analysis"
(cd "$analysis"; sha256sum *.csv ?/*/{motion_stats.npz,geometry.csv} >SHA256SUMS; sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$dir/inputs.sha256"
echo complete
