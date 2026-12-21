#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
dir=$(realpath "${1:?directory with input.bin}")
test -s "$dir/input.bin"
opts=()
if [[ ${TRP_RETARGET:-0} == 1 ]]; then opts+=(-TRPRetarget); fi
if [[ ${TRP_PROFILE_WEIGHT_BITS:-8} == 16 ]]; then opts+=(-TRPProfileWeights16); fi
exec "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPBodyVariants=$dir" \
    "${opts[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache"
