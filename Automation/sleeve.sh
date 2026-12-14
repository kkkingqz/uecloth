#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
series=${2:-compare}
if [[ $series == layers-* ]]; then
    [[ $series == layers-survey || $series == layers-tune || $series == layers-repeat ]] || exit 2
    out=$(trp_result_directory "$PWD/Artifacts/SleeveLayers" "Anny_ChaosCloth_CuffedSleeve_Shoulder_Elbow_$series")
else
    [[ $series == range || $series == refine || $series == mount || $series == curved || $series == compare || $series == flexion || $series == limit || $series == bend || $series == repeat || $series == finalists ]] || exit 2
    angles=Delta55deg
    if [[ $series == flexion ]]; then angles=Delta30_45_55deg; fi
    out=$(trp_result_directory "$PWD/Artifacts/Sleeve" "Anny_ChaosCloth_Elbow_${angles}_Narrow_Wide_$series")
fi
echo "$out"
if [[ -n ${1:-} ]]; then input=$1; else
    ./Automation/anny-women.sh --model >"$out/export.log"
    input=$(head -n1 "$out/export.log")
fi
(cd "$input" && sha256sum --quiet -c SHA256SUMS)
{
    if [[ -f "$input/profile.txt" ]]; then echo "Anny profile $(cat "$input/profile.txt")"; fi
    git rev-parse HEAD
    git status --short
    sha256sum "$input/"{base,topology}.npz Source/TRP/Private/{ClothMesh.h,SleeveMotion.cpp} Automation/sleeve-model.py Binaries/Linux/libUnrealEditor-TRP.so
} > "$out/environment.txt"
if [[ $series == layers-* ]]; then
    sha256sum Automation/sleeve-layers.py >> "$out/environment.txt"
    .venv-anny/bin/python Automation/sleeve-model.py "$input" "$out" finalists >"$out/model.log"
    .venv-anny/bin/python Automation/sleeve-layers.py "$out" "${series#layers-}" >>"$out/model.log"
else
    .venv-anny/bin/python Automation/sleeve-model.py "$input" "$out" "$series" >"$out/model.log"
fi
timeout --kill-after=15s "${TRP_TIMEOUT:-600s}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPSleeve=$out" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" > "$out/run.log" 2>&1
grep -F 'TRP_SLEEVE_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$out/run.log"; then exit 1; fi
(cd "$out" && sha256sum *.f32 *.bin *.npz trials.csv >SHA256SUMS)
