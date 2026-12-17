#!/usr/bin/env bash
set -euo pipefail
source Automation/ue-env.sh
d=$(realpath "$1")
timeout --kill-after=15s 600 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game "-TRPBakedTee=$d" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    > "$d/editor.log" 2>&1
grep -F 'TRP_TEE_COMPLETE' "$d/editor.log"
grep -Fq 'LogExit: Exiting.' "$d/editor.log"
! grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/editor.log"
