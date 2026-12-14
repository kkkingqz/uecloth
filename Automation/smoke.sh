#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
mkdir -p Artifacts/G0-02
log="$PWD/Artifacts/G0-02/smoke-$(date -u +%Y%m%dT%H%M%S%NZ).log"
echo "$log"
timeout --kill-after=15s "${TRP_TIMEOUT:-180s}" \
    "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game -TRPSmoke -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    2>&1 | tee "$log"
grep -Fq "TRP_DROP_PLUGIN_READY" "$log"
grep -Fq 'TRP_SMOKE_READY map=Entry' "$log"
grep -Fq 'LogExit: Exiting.' "$log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then
    exit 1
fi
