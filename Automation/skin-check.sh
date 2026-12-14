#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/SkinZones" "Anny_A_ChaosCloth_FiveRegions_Drive_Resize")
echo "$out"
if [[ -n ${1:-} ]]; then input=$1; else
    ./Automation/anny-women.sh --model > "$out/export.log"
    input=$(head -1 "$out/export.log")
fi
(cd "$input"; sha256sum --quiet -c SHA256SUMS; grep -qx A profile.txt)
echo "$input" > "$out/input.txt"
sha256sum "$input"/{base,topology}.npz Binaries/Linux/libUnrealEditor-TRP.so Automation/{skin-zones,fit-model}.py Source/TRP/Private/{CuffScene,NativeCloth}.cpp > "$out/environment.txt"
.venv-anny/bin/python Automation/skin-zones.py "$input" "$out" >"$out/zones.log" 2>&1
.venv-anny/bin/python Automation/fit-model.py "$input" "$out/Anny.trp" "$out/Anny.zones" >>"$out/zones.log" 2>&1
timeout --kill-after=15s 360 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPFit=$out/Anny.trp" "-TRPZones=$out/Anny.zones" "-TRPFitCheck=$out" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" > "$out/run.log" 2>&1
grep -F 'TRP_ZONES_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$out/run.log"; then exit 1; fi
(cd "$out" && sha256sum Anny.* *.f32 > SHA256SUMS)
