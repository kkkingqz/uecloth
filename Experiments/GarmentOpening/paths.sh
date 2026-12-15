#!/usr/bin/env bash
inputs="$PWD/Artifacts/BodySizePanel/2026-12-15_20-54-07-580354Z_Anny_25_Teagan_and_Simon_size_inputs/inputs.csv"
stage1="$PWD/Artifacts/GarmentFitting/2026-12-15_17-28-32-660187248Z_Stage1_Anny_A_Teagan_Simon/cache"
simon="$PWD/Artifacts/SimonShirt/2026-12-15_20-03-27-521504Z_Simon_34_closure_states_and_Teagan_control/closed_1/assembled/cache/34"
mats="$PWD/Artifacts/FittedShirt/2026-12-14_18-22-30Z_Anny_A_to_E_Four_Cuts_and_Four_Fabrics/A/width-100/fabrics.json"
export BLENDER="${BLENDER:-$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
source Automation/result-directory.sh
exp=Experiments/GarmentOpening
py=.venv-anny/bin/python
function opening_blender() {
    timeout -k 6 900 "$BLENDER" -b --factory-startup -t 2 -noaudio --python-exit-code 1 -P "$1" --python-expr 'import sys,os;sys.stdout.flush();sys.stderr.flush();os._exit(0)' -- "${@:2}"
}
