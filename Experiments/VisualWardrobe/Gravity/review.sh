#!/usr/bin/env bash
# Read a completed capture, or follow its local process while Houdini is still writing.
set -euo pipefail
umask 077
src=$(realpath -e "${1:?capture folder}")
pid=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
vw="$PWD/Artifacts/VisualWardrobe"
prev="$vw/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
old="$here/../TissueMotion"
out=$(trp_result_directory "$vw" V02_2_Orientation_Response_Analysis)
echo "$out"
exec >"$out/review.log" 2>&1
mkdir "$out/contacts"
git rev-parse HEAD > "$out/revision.txt"
echo "$src" > "$out/capture.txt"
sha256sum "$prev"/{S,B,T}/{passive,zero}/trajectory.npz "$here"/*.py "$here"/*.sh \
    "$old"/{observations.py,check_contacts.py,surface_pairs.cpp} >"$out/inputs.sha256"
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$old/surface_pairs.cpp" -o "$out/contacts/pairs.so"
require_file() {
    while [[ ! -s $1 ]]; do
        if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
            echo "Incomplete capture: $1"
            return 1
        fi
        sleep 4
    done
}
for b in S B T; do
    mkdir "$out/$b"
    for mode in gravity zero; do
        require_file "$src/$b/$mode/exit.json"
        "$py" "$old/check_contacts.py" "$src" "$out/contacts" "$b/$mode"
    done
    "$py" "$here/measure.py" "$src" "$out/$b" "$prev" "$b"
done
require_file "$src/captures.sha256"
(cd "$src" && sha256sum --quiet -c inputs.sha256 captures.sha256)
sha256sum "$src"/{inputs,captures}.sha256 >>"$out/inputs.sha256"
"$py" "$here/summary.py" "$src" "$out"
cd "$out"
find . -type f \( -name '*.npz' -o -name '*.csv' \) -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS
sha256sum --quiet -c inputs.sha256 SHA256SUMS
echo complete
