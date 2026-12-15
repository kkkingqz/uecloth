#!/usr/bin/env bash
# Refit archived cuts without modifying their patterns or the old results.
set -euo pipefail
cd "$(dirname "$0")/.."
grid=$(realpath "${1:?archived grid}")
out=$(realpath "${2:?new study directory}")/grid
mkdir "$out"
exec >"$out/fit.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
(cd "$grid"; sha256sum --quiet -c SHA256SUMS)
g++ -std=c++17 -O3 -fPIC -shared Automation/shirt-placement.cpp -o "$out/place.so"
g++ -std=c++17 -O3 -fopenmp Automation/shirt-intersections.cpp -o "$out/inspect"
refit(){
    local cut=$1 fabric src="$grid/$1" dst="$out/$1"
    mkdir -p "$dst"
    cp "$src"/{pattern.json,fabrics.json,whole.bin,shirt.npz,shirt.bin,former.bin,rig.bin,input.txt,rest2d.bin,seams.json} "$dst"
    for fabric in sport stretch cotton woven;do
        mkdir "$dst/$fabric"
        cp "$src/$fabric"/{pattern.json,fabrics.json,whole.bin,shirt.npz,shirt.bin,input.txt} "$dst/$fabric"
        .venv-anny/bin/python Automation/shirt-fit.py "$dst/$fabric" "$fabric" "$out" >"$dst/$fabric/fit.log"
    done
}
export -f refit
export grid out
printf '%s\n' {A..E}/width-{100,116,108,94} | xargs -P 10 -I % bash -ec 'refit "$1"' _ %
(cd "$out"; sha256sum ?/width-*/{*.bin,*.json,*.npz} ?/width-*/*/fit.* >SHA256SUMS)
