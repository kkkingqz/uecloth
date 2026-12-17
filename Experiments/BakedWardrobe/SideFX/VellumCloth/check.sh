#!/usr/bin/env bash
# Run from the folder with the four simulation results.
set -euo pipefail
unset HFS SHFS DISPLAY WAYLAND_DISPLAY PYTHONOPTIMIZE OCL_ICD_VENDORS
v=$(dirname "$(realpath "$0")")
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
for name in soft stiff soft_repeat stiff_repeat; do
    (
        cd "$name"
        "$b" -b -t 2 --factory-startup --python-exit-code 1 -P "$v/validate.py" -- import >import.log 2>&1
        "$b" -b -t 2 --factory-startup cloth.blend --python-exit-code 1 -P "$v/validate.py" -- reopen >reopen.log 2>&1
    )
done
"$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$v/preview.py" >preview.log 2>&1
