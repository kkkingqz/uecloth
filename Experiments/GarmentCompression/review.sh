#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/GarmentCompression
out="$PWD/Artifacts/GarmentCompression/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_compression_review"
mkdir -p "$out"
echo "$out"
g++ -O3 -std=c++17 -shared -fPIC Experiments/StockCloth/raster.cpp -o "$out/raster.so"
reference=()
for run in "$@";do
    readarray -t metadata <"$run/source.txt"
    name="${metadata[0]}${metadata[1]}"
    echo "$run" >>"$out/sources.txt"
    if [[ "$name" == A30 ]];then reference=("$run");fi
    variant=main
    if [[ "$name" == Refit30 ]];then variant=Refit;fi
    timeout 300 .venv-anny/bin/python "$p/review.py" "$run" "$out/raster.so" "$out/$name" "$variant" "${reference[@]}" >"$out/$name.log" 2>&1
    if [[ "$name" == A30 ]];then
        timeout 300 .venv-anny/bin/python "$p/review.py" "$run" "$out/raster.so" "$out/LOD" LOD >"$out/LOD.log" 2>&1
    fi
done
