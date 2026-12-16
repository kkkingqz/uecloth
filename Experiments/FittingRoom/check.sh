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
if [[ ${2:-} == --comparisons || ${2:-} == --wardrobe || ${2:-} == --drape || ${2:-} == --oscillation ]]; then
    flag=-TRPWardrobeCheck
    tag=TRP_WARDROBE
    if [[ $2 == --comparisons ]]; then
        flag=-TRPComparisonCheck
        tag=TRP_COMPARE
        set -- "$1" "$2" -TRPBody=A -TRPGarment=teagan34 -TRPCompare "${@:3}"
    fi
    if [[ $2 == --drape ]]; then flag=-TRPDrapeCheck; tag=TRP_DRAPE; fi
    log="$root/$kind-${2#--}-$(date -u +%H%M%S%N).log"
    if [[ $2 == --oscillation ]]; then
        flag=-TRPOscillationCheck
        tag=TRP_OSCILLATION
        set -- "$1" "$2" "-TRPOscillationCsv=${log%.log}.csv" "${@:3}"
    fi
    echo "$log"
    timeout --kill-after=15s 1200s "${command[@]}" "$flag" "${@:3}" -nullrhi -nosound -unattended -nosplash -nop4 \
        -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes >"$log" 2>&1
    grep "$tag" "$log"
    grep -q "${tag}_COMPLETE" "$log"
    grep -q 'LogExit: Exiting.' "$log"
    if grep -m5 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
    exit 0
fi
if [[ ${2:-} == --stage8 ]]; then
    log="$root/$kind-stage8-$(date -u +%H%M%S%N).log"
    echo "$log"
    timeout --kill-after=15s 600s "${command[@]}" -TRPStageCheck "${@:3}" -nullrhi -nosound -unattended -nosplash -nop4 \
        -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes >"$log" 2>&1
    grep TRP_STAGE "$log"
    grep -q TRP_STAGE_COMPLETE "$log"
    grep -q 'LogExit: Exiting.' "$log"
    if grep -m5 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
    exit 0
fi
log="$root/$kind-$(date -u +%H%M%S%N).log"
echo "$log"
timeout --kill-after=15s 300s "${command[@]}" -TRPRoomCheck -nullrhi -nosound -unattended -nosplash -nop4 \
    -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes >"$log" 2>&1
grep TRP_ROOM "$log"
manifest="$root/Room/catalog.txt"
if [[ $kind == game ]]; then manifest="$root/Linux/Room/catalog.txt"; fi
pairs=$(grep -c '^pair|' "$manifest")
test "$pairs" -ge 12
test "$(grep -c TRP_ROOM_PAIR "$log")" = "$pairs"
test "$(grep -c TRP_ROOM_CLIP "$log")" = 4
grep -q TRP_ROOM_COMPLETE "$log"
grep -q 'LogExit: Exiting.' "$log"
if grep -m5 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
