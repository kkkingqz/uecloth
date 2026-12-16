#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/TissueUnderCloth
src="$PWD/Artifacts/GarmentRelease/2026-12-16_05-11-38Z_Anny_Teagan_Simon_pairs_Chaos_release"
ref="$PWD/Artifacts/TissueKinematics/2026-12-16_07-24-11Z_Anny_seven_figures_elbow_support_60Hz"
case "$1" in
    cloth) limit=1800; name=Teagan_32_34_seven_figures_moving_Chaos_T2 ;;
    band) limit=900; name=Anny_seven_figures_sliding_band_control ;;
    *) exit 2 ;;
esac
d=$(trp_result_directory "$PWD/Artifacts/GarmentMotion" "$name")
echo "$d"
cp "$e"/{series.md,prepare.py,run.sh} Source/TRPCylinder/Private/{GarmentRelease.inl,GarmentCompression.inl,GarmentMotion.inl,GarmentMotion.h,StockCloth.cpp,HybridCloth.cpp,TissueMovement.h} "$d"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv-anny/bin/python "$e/prepare.py" "$src" "$ref" "$d" "$1" >"$d/prep.log" 2>&1
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$d"/*.{bin,skin,input} "$d"/{cases.txt,markers.csv,trajectory.csv,settings.json,selected.csv} >"$d/inputs.sha256"
if [[ $1 == band ]];then sha256sum "$d"/*.band >>"$d/inputs.sha256";fi
args=("$PWD/TRP.uproject" -game "-TRPRelease=$d" -ReleaseJobs=14
 -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
 "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
 -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
time timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_RELEASE_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
