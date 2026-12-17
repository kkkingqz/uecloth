#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
p=Experiments/BakedWardrobe
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH="$PWD/$p/Slide:$PWD/$p/Tee"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
folder="$3/$5/$4"
.venv-anny/bin/python "$p/Style3DTee/dense.py" "$@" >"$folder/analysis.log" 2>&1
"$b" -b -t 2 --factory-startup --python-exit-code 1 -P "$p/Style3DTee/dense.py" -- "$@" >"$folder/blender.log" 2>&1
tail -n4 "$folder/blender.log"
