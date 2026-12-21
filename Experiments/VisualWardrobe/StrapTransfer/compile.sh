#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
"$here/compile.sh" "$1"
g++ -std=c++17 -shared -O3 -fPIC -fopenmp -IAutomation -IExperiments/GarmentRelease \
    -IExperiments/BakedWardrobe/SideFX/AdaptiveCore "$strap/folds.cpp" -o "$1/folds.so"
