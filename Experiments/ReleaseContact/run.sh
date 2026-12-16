#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/ReleaseContact
src="$PWD/Artifacts/GarmentRelease/2026-12-16_05-11-38Z_Anny_Teagan_Simon_pairs_Chaos_release"
op=$1
d=$(trp_result_directory "$PWD/Artifacts/ReleaseContact" "Anny_${op}_release_contact_controls")
echo "$d"
cp "$e"/{prepare.py,run.sh,series.md} Source/TRPCylinder/Private/{GarmentRelease.inl,StockCloth.cpp,ReleaseSkin.h,HybridCloth.cpp,GarmentCompression.inl} "$d"
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$src/selected.csv" >"$d/inputs.sha256"
limit=1200
export OPENBLAS_NUM_THREADS=1
if [[ "$op" == compressed ]];then
  limit=600
  cp "$e/compressed.py" "$d"
  .venv-anny/bin/python "$e/compressed.py" "$d" "$PWD/Artifacts/ReleaseContact/2026-12-16_06-11-06Z_Teagan_Simon_eight_edge_and_face_samples" \
    "$PWD/Artifacts/GarmentRelease/2026-12-16_05-17-27Z_Teagan_Simon_eight_unresolved_static_compression" \
    "$PWD/Artifacts/GarmentOpening/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams" >"$d/prep.log" 2>&1
else
  .venv-anny/bin/python "$e/prepare.py" "$d" "$src" "$op" >"$d/prep.log" 2>&1
fi
args=("$PWD/TRP.uproject" -game "-TRPRelease=$d" "-ReleaseJobs=${2:-12}" "-ReleaseSteps=${3:-330}"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_RELEASE_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
