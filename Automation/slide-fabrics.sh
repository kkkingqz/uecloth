#!/usr/bin/env bash
# Isolate the longitudinal limit on one existing cut without altering the source grid.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
grid=$(realpath "${1:?shirt-grid.sh output}")
(cd "$grid"; sha256sum --quiet -c SHA256SUMS)
out=$(trp_result_directory "$PWD/Artifacts/FittedShirt" Anny_A_80cm_Longitudinal_Stretch)
echo "$out"
exec >"$out/preflight.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
g++ -std=c++17 -O3 -shared -fPIC Automation/shirt-placement.cpp -o "$out/place.so"
g++ -std=c++17 -O3 -fopenmp Automation/shirt-intersections.cpp -o "$out/inspect"
cut="$out/A/width-100"
mkdir -p "$cut"
cp "$grid/A/width-100"/{input.txt,pattern.json,whole.bin,shirt.bin,shirt.npz,rig.bin,rig.npz,former.bin} "$cut/"
cp Experiments/GarmentSliding/fabrics.json "$cut/"
for material in length02 length10 length20; do
    mkdir "$cut/$material"
    cp "$cut"/{input.txt,pattern.json,fabrics.json,whole.bin,shirt.bin,shirt.npz} "$cut/$material/"
    .venv-anny/bin/python Automation/shirt-fit.py "$cut/$material" "$material" "$out"
done
(cd "$out"; sha256sum A/width-100/{*.bin,*.json,*.npz,*/fit.*} >SHA256SUMS)
