#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/CuffScene" "Anny_FullBody_Cloth_Resize")
echo "$out"
if (( $# )); then input=$1; else
    TRP_ARM_ROWS=49 ./Automation/anny.sh > "$out/anny.log"
    input=$(head -n1 "$out/anny.log")
fi
(cd "$input" && sha256sum --quiet -c SHA256SUMS)
.venv-anny/bin/python Automation/fit-model.py "$input" "$out/Anny.trp"
timeout --kill-after=15s 180 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPFit=$out/Anny.trp" "-TRPFitCheck=$out" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" > "$out/run.log" 2>&1
grep -F 'TRP_FIT_CHECK_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then exit 1; fi
