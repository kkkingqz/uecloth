#!/usr/bin/env bash
# Reuse SF4's geometry predicates on the dense and retained surfaces.
set -euo pipefail
unset HFS SHFS DISPLAY WAYLAND_DISPLAY PYTHONOPTIMIZE OCL_ICD_VENDORS
x=$(dirname "$(realpath "$0")")
root=$(realpath "$x/../../../..")
export PYTHONPATH="$root/Experiments/BakedWardrobe/Slide:$root/Experiments/BakedWardrobe/Tee"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
py="$root/.venv-anny/bin/python"
job=$4
mkdir -p "$job/reduced"
"$py" "$x/measure.py" "$@" reduced >"$job/reduced/analysis.log" 2>&1 &
small=$!
"$py" "$x/measure.py" "$@" dense >"$job/dense/analysis.log" 2>&1
wait "$small"
(
    cd "$job"
    "$py" "$x/retain.py" "$1" "$3" >retain.log 2>&1
    "$py" "$x/retain.py" "$1" "$3" --holdout >holdout.log 2>&1
)
"$b" -b -t 2 --factory-startup --python-exit-code 1 -P "$x/../VellumTee/blender_tee.py" -- --dense "$1" "$2" "$3" "$job/dense" S >"$job/dense/blender.log" 2>&1
