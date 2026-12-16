#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/SkirtMotion
case "$1" in
 main) limit=2400; jobs=15; name=Anny_skirts_waist_hem_walk_45 ;;
 supported) limit=2400; jobs=12; name=Anny_waist_support_skirts_36 ;;
 solo) limit=900; jobs=1; name=Anny_A_narrow_skirt_single_3 ;;
 *) exit 2 ;;
esac
d=$(trp_result_directory "$PWD/Artifacts/SkirtMotion" "$name")
echo "$d"
cp "$e"/{series.md,fixtures.py,run.sh,placement.py,pattern.py} Source/TRPCylinder/Private/{GarmentRelease.inl,GarmentMotion.inl,GarmentMotion.h,TissueMovement.h,StockCloth.cpp} "$d"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv-anny/bin/python "$e/fixtures.py" "$1" "$d" "$2" "$3" >"$d/prep.log" 2>&1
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
