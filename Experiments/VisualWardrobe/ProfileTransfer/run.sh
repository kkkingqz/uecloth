#!/usr/bin/env bash
# Usage: run.sh [file of profile definitions]. Inputs and outputs never share a path.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base="${SF7_INPUTS:-$PWD/Artifacts/BakedWardrobe}"
vw="$PWD/Artifacts/VisualWardrobe"
src="${V01_BODY:-$vw/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton}"
ref="${V01_RESERVE:-$vw/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve}"
export SF70="$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=8
export PYTHONPATH="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
py="$PWD/.venv-anny/bin/python"
a="$PWD/Experiments/BakedWardrobe/SideFX/AdaptiveCore"
dir=$(trp_result_directory "$vw" V01_4_Anny_Profile_Transfer_Bounds)
echo "$dir"
exec >"$dir/run.log" 2>&1
git rev-parse HEAD >"$dir/revision.txt"
git status --short >"$dir/initial-tree.txt"
cp "${1:-$here/profiles.json}" "$dir/profiles.json"
sha256sum "$src/SHA256SUMS" "$ref/SHA256SUMS" "$SF70/rig.npz" >"$dir/inputs.sha256"
for folder in "$src" "$ref"; do (cd "$folder" && sha256sum --quiet -c SHA256SUMS); done
./Automation/build.sh >"$dir/build.log" 2>&1
for name in audit check pairs locate; do
    case "$name" in
        locate) code="$here/locate.cpp" ;;
        audit) code="$a/audit.cpp" ;;
        check) code="$here/../Reserve/clearance.cpp" ;;
        pairs) code="$here/../Body/dense_pairs.cpp" ;;
    esac
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease -I"$a" \
        "$code" -o "$dir/$name.so"
done
"$py" "$here/generate.py" "$src" "$dir" "$dir/profiles.json" >"$dir/generate.log" 2>&1
mapfile -t bodies < <(tail -n +2 "$dir/shapes.csv" | cut -d, -f1)
"$py" "$here/editor_input.py" "$dir" "$dir/Editor" "${bodies[@]}"
TRP_PROFILE_WEIGHT_BITS=8 "$here/../BodyVariants/editor.sh" "$dir/Editor" >"$dir/editor.log" 2>&1
grep TRP_BODY_VARIANTS_COMPLETE "$dir/editor.log"
"$here/shells.sh" "$dir" "$a" "$py" "${bodies[@]}" >"$dir/shells.log" 2>&1
./Automation/smoke.sh >"$dir/smoke.log" 2>&1
cd "$dir"
"$py" "$here/check.py" calibration "$src" "$ref"
"$here/inspect.sh" "$dir" "$py" "${bodies[@]}"
"$py" "$here/collect.py"
"$py" "$here/failures.py"
# Read-back tests only. No packaged game or animation data in BodyCache.
mkdir Precision16
cp -r BodyCache Precision16/Editor
for b in "${bodies[@]}"; do
    cp "Editor/$b/mesh.bin.poses" "Precision16/Editor/$b/"
done
TRP_PROFILE_WEIGHT_BITS=16 "$here/../BodyVariants/editor.sh" "$dir/Precision16/Editor" > Precision16/editor.log 2>&1
"$py" "$here/precision.py" > Precision16/run.log 2>&1
find BodyCache Editor summary Precision16 -type f ! -name '*.log' -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS
sha256sum profiles.json calibration.npz inputs.sha256 */combined.csv >>SHA256SUMS
sha256sum --quiet -c SHA256SUMS
