#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base="${SF7_INPUTS:-$(cd "$here/../../.." && pwd)/Artifacts/BakedWardrobe}"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=8
export PYTHONPATH="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
dir=${1:?root}/ControlTrial
src=${2:?inputs}
ref=${3:?reserve}
py=${4:?python}
mkdir -p "$dir/summary" "$dir/Precision16"
cp "$1/check.so" "$src/stencil.npz" "$dir/"
for b in S B T; do
    mkdir "$dir/$b"
    cp "$src/$b"/*.npz "$ref/$b"/{Reserve,bound}.npz "$dir/$b/"
done
"$py" "$here/editor_input.py" "$dir" "$dir/Precision16/Editor" S B T
TRP_PROFILE_WEIGHT_BITS=16 "$here/../BodyVariants/editor.sh" "$dir/Precision16/Editor" > "$dir/Precision16/editor.log" 2>&1
cd "$dir"
"$py" "$here/precision.py" >Precision16/control.log 2>&1
