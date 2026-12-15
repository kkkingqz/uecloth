#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/GarmentTransfer
out=Artifacts/GarmentTransfer/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_A_D_F_review
echo "$out"
mkdir -p "$out"
cp "$p"/{review.py,review.sh,pack.py} Experiments/StockCloth/{raster.cpp,views.py} "$out"
g++ -O3 -std=c++17 -fPIC -shared "$out/raster.cpp" -o "$out/raster.so"
for track in common paths;do
    .venv-anny/bin/python "$p/review.py" "$1/A/$track" "$1/A/$track" "$out/raster.so" "$out/$track" "$track" "$2" >"$out/$track.log" 2>&1
done
.venv-anny/bin/python "$out/pack.py" "$out" >"$out/pack.log" 2>&1
(cd "$out";sha256sum -c archive.sha256; sha256sum --quiet -c SHA256SUMS)
