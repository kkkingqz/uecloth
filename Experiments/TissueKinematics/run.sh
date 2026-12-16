#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/TissueKinematics
series=Anny_seven_figures_free_motion_60Hz
if [[ -n "$1" ]];then series=Anny_seven_figures_elbow_support_60Hz;fi
d=$(trp_result_directory "$PWD/Artifacts/TissueKinematics" "$series")
echo "$d"
src=Artifacts/GarmentOpening/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams/inputs.csv
cp "$e"/{run.sh,series.md,prepare.py,support.py} Source/TRPCylinder/Private/TissueKinematics.cpp "$src" "$d/"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
if [[ -n "$1" ]];then
    .venv-anny/bin/python "$e/support.py" "$1" "$d" >"$d/prepare.log" 2>&1
else
    .venv-anny/bin/python "$e/prepare.py" "$d" "$src" >"$d/prepare.log" 2>&1
fi
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$d"/*.{input,npz} "$d"/{trajectory.csv,markers.csv,settings.json} >"$d/inputs.sha256"
args=("$PWD/TRP.uproject" -game "-TRPKinematics=$d"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
time timeout -k 8 900 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_KINEMATICS_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
