#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
g++ -std=c++17 -shared -O3 -fPIC -fopenmp -IAutomation -IExperiments/GarmentRelease \
    -IExperiments/BakedWardrobe/SideFX/AdaptiveCore "$here/contact.cpp" -o "$1/contact.so"
