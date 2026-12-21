#!/usr/bin/env bash
# One Linux editor process per outfit. No UE cook, no packaging.
set -euo pipefail
source "$(dirname "$0")/env.sh"
source Automation/ue-env.sh
ulimit -c 0
dir=$(realpath -m "$1")
uid=$2
mode=${3:-play}
test ! -e "$dir"
mkdir -p "$(dirname "$dir")"
socket_dir=$(mktemp -d "$HOME/.trp-fabric-XXXXXXXX")
export TRP_FRAME_SOCKET=$socket_dir/ue
"$py" -u "$lab94/worker.py" "$dir" "$uid" "$mode" >"$dir.worker.log" 2>&1 &
worker=$!
cleanup() {
    if kill -0 "$worker" 2>/dev/null; then kill "$worker" || true; fi
    rm -f "$TRP_FRAME_SOCKET"
    rmdir "$socket_dir"
}
trap cleanup EXIT
until [[ -S $TRP_FRAME_SOCKET ]]; do kill -0 "$worker"; sleep .2; done
extra=()
if [[ $mode == check || $mode == focus ]]; then extra=(-RenderOffscreen -unattended); fi
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPFittingRoom=$dir/room/$uid" "-TRPFabricLab=$dir" \
    -vulkan -windowed -ForceRes -NoVSync -nosound -nosplash -nop4 -stdout -FullStdOutLogOutput -NoLogTimes \
    '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False' \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0,t.MaxFPS 90" \
    -NoCrashDialog -ResX=1440 -ResY=960 "${extra[@]}" >"$dir/run.log" 2>&1
if [[ $mode == check || $mode == focus ]]; then
    grep -q 'TRP_RENDER api=Vulkan .*hardware=1 timestamps=1' "$dir/run.log"
    grep 'V94_COMPLETE' "$dir/run.log"
fi
