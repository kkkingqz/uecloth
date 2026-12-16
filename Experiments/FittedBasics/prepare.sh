#!/usr/bin/env bash
# Populate a newly exported room only. Do not rewrite a frozen room.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$(realpath "${1:?Pass the new result directory with the original Room files}")
test -s "$root/Room/catalog.txt"
if [[ -e "$root/Room.sha256" ]] || grep -q '|basic_' "$root/Room/catalog.txt"; then
    echo "Use a new, unsealed room" >&2
    exit 1
fi
e=Experiments/FittedBasics
py=.venv-anny/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" "$e/export.py" "$root/Room" >"$root/fitted-export.log"
g++ -std=c++17 -fPIC -O3 -shared -IAutomation Experiments/GarmentRelease/contacts.cpp \
    -o "$root/contacts.so" >"$root/contacts.log" 2>&1
"$e/editor.sh" "$root" bake >"$root/rest.log"
"$py" "$e/verify.py" "$root" >"$root/verify.log"
"$py" "$e/measure.py" "$root" >"$root/rest.csv"
