#!/usr/bin/env bash
set -euo pipefail
d=Experiments/BakedWardrobe/PPFTee
export PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
folder="$3/$5/$4"
test -s "$folder/status"
.venv-anny/bin/python "$d/analyze.py" "$@" >"$folder/analysis.log" 2>&1
"$b" -b -t 2 --factory-startup --python-exit-code 1 -P "$d/blender.py" -- "$@" >"$folder/blender.log" 2>&1
tail -n4 "$folder/blender.log"
