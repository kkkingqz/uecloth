#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/GarmentMotion
out="$PWD/Artifacts/GarmentMotion/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_arm_motion_review"
echo "$out"
mkdir -p "$out"
cp "$p"/{review.py,route.py,series.md} "$out"
g++ -O3 -std=c++17 -fPIC -shared Experiments/StockCloth/raster.cpp -o "$out/raster.so"
pids=()
for track in common paths;do
    timeout -k 4 600 .venv-anny/bin/python "$out/review.py" "$1" "$2" "$out/raster.so" "$3" "$out" "$track" >"$out/$track.log" 2>&1 &
    pids+=($!)
done
for pid in "${pids[@]}";do wait "$pid";done
