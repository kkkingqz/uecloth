#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
e=Experiments/SkirtMotion
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$e/regions.cpp" -o "$1/regions.so" >"$1/compiler.log" 2>&1
time timeout 2400 .venv-anny/bin/python "$e/observe.py" "$1" "$2" >"$1/observe.log" 2>&1
