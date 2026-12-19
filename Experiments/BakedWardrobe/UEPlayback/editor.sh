#!/usr/bin/env bash
# Usage: editor.sh PATH_TO_Room [check | capture OUTPUT | play [extra UE args]]
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
root=$(realpath "${1:?directory with sf7.bin}")
test -s "$root/sf7.bin" || test -s "$root/wardrobe.txt" || test -s "$root/bodies.txt"
mode=${2:-play}
shift
if (($#)); then shift; fi
args=(-vulkan -windowed -ResX=1280 -ResY=1080 -ForceRes -NoVSync
    '-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0')
case "$mode" in
    check) args=(-nullrhi -TRPSurfaceCheck -unattended) ;;
    capture)
        dest=$(realpath -m "${1:?directory for screenshots}")
        mkdir -p "$dest"
        shift
        args+=(-RenderOffscreen -unattended "-TRPSurfaceCapture=$dest") ;;
    play) ;;
    *) exit 2 ;;
esac
exec "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPFittingRoom=$root" \
    "${args[@]}" -nosound -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" "$@"
