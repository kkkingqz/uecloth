#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/Cylinder" "Chaos_Cylinder_Band")
echo "$out"
{
    git rev-parse HEAD
    git status --short
    cat "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor.version"
    echo
    sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so
} > "$out/environment.txt"
timeout --kill-after=15s "${TRP_TIMEOUT:-240s}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" \
    "$PWD/TRP.uproject" -game "-TRPCylinder=$out/profiles.csv" -nullrhi -nosound -unattended \
    -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" > "$out/run.log" 2>&1
grep -F 'TRP_CYLINDER_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then
    exit 1
fi
test -s "$out/profiles.csv"
python3 Automation/cylinder-summary.py "$out"
python3 Automation/cylinder-report.py "$out"
