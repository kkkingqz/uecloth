#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
g++ -std=c++17 -shared -O3 -fPIC -fopenmp -IAutomation -IExperiments/GarmentRelease \
    -IExperiments/BakedWardrobe/SideFX/AdaptiveCore "$here/measure.cpp" -o "$1/measure.so"
