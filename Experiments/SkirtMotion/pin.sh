#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/SkirtMotion
d=$(trp_result_directory "$PWD/Artifacts/SkirtMotion" Anny_Chaos_kinematic_skirt_waist_36)
echo "$d"
jobs=12
limit=2400
cp "$e"/{series.md,pin.py,pin.sh} Source/TRPCylinder/Private/{GarmentRelease.inl,GarmentMotion.inl,GarmentMotion.h,TissueMovement.h,StockCloth.cpp} "$d"
.venv-anny/bin/python "$e/pin.py" "$1" "$d" >"$d/prep.log" 2>&1
shopt -s nullglob
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$d"/*.{bin,skin,input,spacer,rest} "$d"/{cases.txt,selected.csv,manifest.csv} >"$d/inputs.sha256"
args=("$PWD/TRP.uproject" -game "-TRPRelease=$d" "-ReleaseJobs=$jobs"
 -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
 "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
 -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
time timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_RELEASE_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
