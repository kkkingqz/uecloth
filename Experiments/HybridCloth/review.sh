#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/HybridCloth
out=$1
mkdir -p "$out/media" "$out/routes"
if [[ $5 == pre ]];then
    cp "$p"/{review.sh,review.py,series.md} Experiments/StockCloth/{views.py,raster.cpp} "$out"
    g++ -std=c++17 -O3 -fPIC -shared "$out/raster.cpp" -o "$out/raster.so"
fi
track=common
target=media
if [[ $5 == paths ]];then track=paths; target=routes;fi
.venv-anny/bin/python "$p/review.py" "$2" "$3" "$out/raster.so" "$out/$target" "$4" "$track" "$5" >"$out/$5.log" 2>&1
