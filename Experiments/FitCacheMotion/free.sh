#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/FitCacheMotion
src="$PWD/Artifacts/TissueKinematics/2026-12-16_07-24-11Z_Anny_seven_figures_elbow_support_60Hz"
out=$(trp_result_directory "$PWD/Artifacts/FitCacheMotion" Anny_combined_reach_lean_turn)
echo "$out"
cp "$e"/{series.md,track.py,free.sh} "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv-anny/bin/python "$e/track.py" "$src" "$out" >"$out/prep.log" 2>&1
for d in "$out" "$out/straight"; do
args=("$PWD/TRP.uproject" -game "-TRPKinematics=$d"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
time timeout -k 8 900 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_KINEMATICS_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
done
