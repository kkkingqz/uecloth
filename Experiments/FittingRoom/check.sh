#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
root=$(realpath "${1:?Pass the directory containing Room}")
if [[ -x "$root/Linux/Anny.sh" ]]; then
    command=(env -u LD_LIBRARY_PATH "$root/Linux/Anny.sh")
    kind=game
else
    command=("$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPFittingRoom=$root/Room"
        "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
        -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache")
    kind=editor
fi
log="$root/$kind-$(date -u +%H%M%S%N).log"
echo "$log"
timeout --kill-after=15s 300s "${command[@]}" -TRPRoomCheck -nullrhi -nosound -unattended -nosplash -nop4 \
    -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes >"$log" 2>&1
grep TRP_ROOM "$log"
test "$(grep -c TRP_ROOM_PAIR "$log")" = 12
test "$(grep -c TRP_ROOM_CLIP "$log")" = 4
grep -q TRP_ROOM_COMPLETE "$log"
grep -q 'LogExit: Exiting.' "$log"
if grep -m5 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
