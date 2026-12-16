#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/GarmentRelease
src="$PWD/Artifacts/GarmentOpening/2026-12-15_21-11-39Z_Teagan_Simon_validated_starts_and_views/starts.csv"
op=$1
d=$(trp_result_directory "$PWD/Artifacts/GarmentRelease" "Anny_Teagan_Simon_${op}_Chaos_release")
echo "$d"
cp "$e"/{prepare.py,series.md,run.sh} Source/TRPCylinder/Private/{GarmentRelease.inl,StockCloth.cpp,ReleaseSkin.h,HybridCloth.cpp,GarmentCompression.inl} "$d"
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$src" >"$d/inputs.sha256"
OPENBLAS_NUM_THREADS=1 .venv-anny/bin/python "$e/prepare.py" "$src" "$d" "$op" >"$d/prep.log" 2>&1
limit=2400
if [[ "$op" == pilot ]];then limit=180;fi
args=("$PWD/TRP.uproject" -game "-TRPRelease=$d" "-ReleaseJobs=${2:-16}" "-ReleaseSteps=${3:-330}"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_RELEASE_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
