#!/usr/bin/env bash
set -euo pipefail
unset HFS SHFS DISPLAY WAYLAND_DISPLAY PYTHONOPTIMIZE
t=$(dirname "$(realpath "$0")")
root=$(realpath "$t/../../../..")
export PYTHONPATH="$root/Experiments/BakedWardrobe/Slide:$root/Experiments/BakedWardrobe/Tee"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
"$root/.venv-anny/bin/python" "$t/analyze_tee.py" "$@" >"$5/analysis.log" 2>&1
"$b" -b -t 2 --factory-startup --python-exit-code 1 -P "$t/blender_tee.py" -- "$1" "$2" "$3" "$5" "$6" >"$5/blender.log" 2>&1
