#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/TissueVolume
base="$PWD/Artifacts/ReleaseContact"
op=$1
case "$op" in
    band) limit=600; series=Anny_arm_waist_paired_bands ;;
    volume) limit=1200; series=Teagan_Simon_volume_Chaos_eight ;;
    *) exit 2 ;;
esac
d=$(trp_result_directory "$PWD/Artifacts/TissueVolume" "$series")
echo "$d"
cp "$e"/{series.md,prepare.py,run.sh} Source/TRPCylinder/Private/{GarmentRelease.inl,GarmentCompression.inl,HybridCloth.cpp,ReleaseSkin.h} "$d"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv-anny/bin/python "$e/prepare.py" "$d" "$op" "$base/2026-12-16_06-14-34Z_Anny_mass_release_contact_controls" \
    "$base/2026-12-16_06-31-51Z_Anny_transfer_release_contact_controls" \
    "$PWD/Artifacts/GarmentRelease/2026-12-16_05-11-38Z_Anny_Teagan_Simon_pairs_Chaos_release" >"$d/prep.log" 2>&1
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$d"/*.{bin,skin,zones} "$d/cases.txt" >"$d/inputs.sha256"
args=("$PWD/TRP.uproject" -game "-TRPRelease=$d" "-ReleaseJobs=${2:-12}" "-ReleaseSteps=${3:-330}"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
time timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_RELEASE_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
