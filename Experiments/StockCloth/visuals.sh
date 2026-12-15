#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=Artifacts/StockCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_32_34_review
echo "$out"
mkdir -p "$out/media"
cp Experiments/StockCloth/{raster.cpp,views.py} "$out/"
g++ -std=c++17 -O3 -Wall -shared -fPIC "$out/raster.cpp" -o "$out/raster.so"
for size in 32 34;do
    .venv-anny/bin/python "$out/views.py" "$1" "$2" "$out/raster.so" "$out/media" \
      "$size,compare,base,tether,distance,substeps,skin" "$size,substeps,0,1,300,360,435,480,540,600,720" \
      "$size,base,300,435,480" "$size,movie,base,substeps" "$size,movie,substeps,skin" \
      "$size,thick,300,435" "$size,movie,thick,substeps"
done
.venv-anny/bin/python "$out/views.py" "$1" "$2" "$out/raster.so" "$out/media" \
  32,substeps,328,330,420 32,skin,328,332,360,435,480 34,substeps,2 34,skin,360,435,480
