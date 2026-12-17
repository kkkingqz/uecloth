#!/usr/bin/env bash
# Called from the project root with an empty output directory.
set -euo pipefail
out=$1
flags=(-O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease)
g++ "${flags[@]}" Experiments/BakedWardrobe/PPFTee/check.cpp -o "$out/check.so"
g++ "${flags[@]}" Experiments/BakedWardrobe/Slide/points.cpp -o "$out/measure.so"
