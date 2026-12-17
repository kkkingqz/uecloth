#!/usr/bin/env bash
set -euo pipefail
p=$1 out=$2 k=$3 clip=$4 mode=$5 frames=$6
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
"$blender" -b -t 3 --factory-startup --python-exit-code 1 -P Experiments/BakedWardrobe/Tee/drape.py -- "$@" > "$out/$k/${mode}_${clip}.log" 2>&1
