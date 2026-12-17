#!/usr/bin/env bash
set -euo pipefail
g++ -O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease Experiments/BakedWardrobe/Slide/points.cpp -o "$1/measure.so"
Experiments/BakedWardrobe/Tee/finish.sh "$1"
