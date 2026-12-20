#!/usr/bin/env bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
root=$(realpath -e "${1:?data directory}")
mode=${2:-play}
args=(-vulkan -windowed -ResX=1600 -ResY=1000 -ForceRes -NoVSync
    '-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0')
case "$mode" in
    check|timing|preview)
        dest=$(realpath -m "${3:?new output directory}")
        mkdir "$dest"
        if [[ $mode == timing ]]; then
            args=(-nullrhi -unattended "-TRPTissueTiming=$dest")
        elif [[ $mode == check ]]; then
            args=(-nullrhi -unattended "-TRPTissueCheck=$dest")
        else
            args+=(-RenderOffscreen -unattended "-TRPTissuePreview=$dest")
        fi
        shift 3 ;;
    play) shift; if (($#)); then shift; fi ;;
    *) exit 2 ;;
esac
exec "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPTissueLab=$root" \
    "${args[@]}" -nosound -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" "$@"
