#!/usr/bin/env bash
# Reread the saved controls. No Houdini or Unreal process, no writes to a capture.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath -e "${1:?absolute or relative path of the V02.1 capture}")
cd "$here/../../.."
source Automation/result-directory.sh
vw="$PWD/Artifacts/VisualWardrobe"
base="$PWD/Artifacts/BakedWardrobe"
pose="$vw/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton"
profiles="$vw/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds"
ue="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
original="$base/2026-12-18_16-39-17Z_SF7_Anny_S_347_Motion_and_Compression"
py="$PWD/.venv-anny/bin/python"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
export PYTHONPATH="$ue/S/libs"
dir=$(trp_result_directory "$vw" V02_1_Bare_Response_Analysis)
echo "$dir"
exec >"$dir/review.log" 2>&1
git rev-parse HEAD > "$dir/revision.txt"
echo "$src" > "$dir/source.txt"
cd "$src"
sha256sum --quiet -c inputs.sha256
cd "$here/../../.."
sha256sum "$src"/inputs.sha256 "$ue"/S/block{0,1}/{targets.npz,clips.json,free/trajectory.npz,free/audit.json} \
    "$original"/{targets.npz,main/trajectory.npz,display/main/trajectory.npz} \
    "$pose"/stencil.npz \
    "$profiles"/{,ControlTrial/}Precision16/Editor/{profiles.txt,*/mesh.bin} \
    "$here"/*.py "$here"/*.cpp "$here"/review.sh "$here/../BodyVariants/compare.py" \
    "$src"/{B,T}/reference/acceleration.npy "$src"/S/reference/peak_accel.npy >"$dir/inputs.sha256"
for b in B S T; do
    folder="$pose/$b"
    sha256sum "$folder"/*.npz >>"$dir/inputs.sha256"
done
while read -r b; do
    sha256sum "$profiles/$b"/*.npz >>"$dir/inputs.sha256"
done <"$profiles/Precision16/Editor/profiles.txt"
out="$dir/results"
check="$dir/contacts"
mkdir "$out" "$check"
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$here/surface_pairs.cpp" -o "$check/pairs.so"
"$py" "$here/check_root.py" "$src" "$out" "$pose" "$profiles"
"$py" "$here/basis.py" "$src" "$out" "$pose" "$profiles/ControlTrial/Precision16/Editor"
"$py" "$here/history.py" "$src" "$out" "$ue" "$original"
"$py" "$here/check_contacts.py" "$src" "$check" {B,S,T}/{reference,passive}
(cd "$src" && sha256sum --quiet -c captures.sha256)
sha256sum "$src"/captures.sha256 >>"$dir/inputs.sha256"
"$py" "$here/split.py" "$src" "$out" B S T
"$py" "$here/replay.py" "$src" "$out" "$check"
cd "$dir"
find results contacts -type f ! -name '*.so' -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS
sha256sum --quiet -c inputs.sha256 SHA256SUMS
echo complete
