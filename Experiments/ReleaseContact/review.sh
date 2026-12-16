#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Experiments/GarmentOpening/paths.sh
new=Experiments/ReleaseContact
d=$(realpath "$1")
op=$2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
py=.venv-anny/bin/python
mkdir -p "$d/results"
cp "$new"/{observe.py,folds.py,first_hit.py,summary.py,endpoints.sh,review.sh} "$d"
g++ -std=c++17 -O3 -shared -fPIC -IAutomation Experiments/GarmentRelease/contacts.cpp -o "$d/contacts.so" >"$d/gcc.log" 2>&1
"$py" "$new/observe.py" "$d" "${3:-6}" >"$d/observe.log" 2>&1 &
pid=$!
"$new/endpoints.sh" "$d"
wait "$pid"
opening_blender "$new/first_hit.py" "$d" >"$d/first_hit.log" 2>&1
cp "$d/first_hit.csv" "$d/results/${op}_hit.csv"
opening_blender "$new/folds.py" "$d" >"$d/folds.log" 2>&1
cp "$d/folds.csv" "$d/results/${op}_folds.csv"
"$py" "$new/summary.py" "$d" "$d/results/$op" >"$d/summary.log" 2>&1
cat "$d/summary.log"
