#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
dir=$(realpath "${1:?directory with profiles.txt}")
test -s "$dir/profiles.txt"
if find "$dir" \( -name drivers.bin -o -name shapes.bin \) -print -quit | grep -q .; then
    echo "Use a fresh input directory" >&2
    exit 1
fi
exec "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPSecondaryMotion=$dir" \
    -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache"
