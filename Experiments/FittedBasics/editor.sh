#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
root=$(realpath "${1:?Result directory containing Room}")
mode=${2:?bake, move or preview}
key=${3:-}
stamp=$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)
tag="$root/${stamp}_${mode}_${key:-all}"
args=(-nullrhi -TRPBasicsCheck)
if [[ -n $key ]]; then args+=("-TRPBasicFilter=$key"); fi
case "$mode" in
    bake) mkdir "$tag"; args+=("-TRPBakeBasics=$tag");;
    move) mkdir "$tag"; args+=("-TRPBasicSamples=$tag");;
    preview)
        mkdir "$tag"
        args=(-RenderOffscreen -sm5 -windowed -ResX=1440 -ResY=900 "-TRPBody=${4:-A}"
              "-TRPGarment=${key:?garment key}" "-TRPRoomPreview=$tag")
        ;;
    *) exit 2;;
esac
timeout --kill-after=15s 1800s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPFittingRoom=$root/Room" "-abslog=$tag.editor.log" -nosound -unattended -nosplash -nop4 \
    -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch '-ddc=(Local)' \
    "-LocalDataCachePath=$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    "${args[@]}" > "$tag.log" 2>&1
grep -q 'LogExit: Exiting.' "$tag.log"
if grep -Eq ': Error:|Fatal error:|Ensure condition failed:' "$tag.log"; then exit 1; fi
if [[ $mode != preview ]]; then
    grep 'TRP_BASIC' "$tag.log"
    grep -q 'TRP_BASICS_COMPLETE' "$tag.log"
fi
if [[ $mode == bake ]]; then
    cp "$tag"/*.start "$root/Room/"
fi
