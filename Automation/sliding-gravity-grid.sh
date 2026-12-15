#!/usr/bin/env bash
# One fixed pattern and one material on the five archived Anny rigs.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
grid=$(realpath "${1:?shirt-grid.sh output}")
(cd "$grid"; sha256sum --quiet -c SHA256SUMS)
out=$(trp_result_directory "$PWD/Artifacts/FittedShirt" Anny_A_to_E_Four_Cuts_Stretch_60_10)
echo "$out"
exec >"$out/preflight.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
g++ -std=c++17 -O3 -shared -fPIC Automation/shirt-placement.cpp -o "$out/place.so"
g++ -std=c++17 -O3 -fopenmp Automation/shirt-intersections.cpp -o "$out/inspect"
jobs=()
for body in A B C D E;do
    (
    for width in 94 100 108 116; do
        cut="$out/$body/width-$width"
        mkdir -p "$cut/length10"
        cp "$grid/$body/width-$width"/{input.txt,pattern.json,whole.bin,shirt.bin,shirt.npz,rig.bin,rig.npz,former.bin,rest2d.bin,seams.json} "$cut/"
        for fixed in pattern.json shirt.bin former.bin rest2d.bin seams.json;do
            cmp "$grid/A/width-$width/$fixed" "$cut/$fixed"
        done
        cp Experiments/GarmentSliding/fabrics.json "$cut/length10/"
        cp "$cut"/{input.txt,pattern.json,whole.bin,shirt.bin,shirt.npz} "$cut/length10/"
        .venv-anny/bin/python Automation/shirt-fit.py "$cut/length10" length10 "$out" >"$out/$body-$width.log" 2>&1
    done
    ) &
    jobs+=("$!")
done
for job in "${jobs[@]}";do wait "$job";done
(cd "$out"; sha256sum ?/width-*/{*.bin,*.json,*.npz,length10/fit.*,length10/fabrics.json} >SHA256SUMS)
