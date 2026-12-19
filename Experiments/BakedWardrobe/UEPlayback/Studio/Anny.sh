#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --check ]];then exec sha256sum --quiet -c SHA256SUMS;fi
args=()
if [[ ${1:-} == --profile || ${1:-} == --quick ]];then
    dest="$PWD/Measurements/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_UE1_4"
    mkdir -p "$dest"
    echo "$dest"
    if [[ $1 = --quick ]];then args+=(-TRPStudioSmoke);fi
    shift
    args+=("-TRPStudioProfile=$dest" -NoVSync -unattended -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes)
    exec >"$dest/run.log" 2>&1
fi
for option in TRPBody=S TRPGarment=W44 TRPSkirt=blend;do
    if [[ " $* " != *" -${option%=*}="* ]];then args+=("-$option");fi
done
exec ./TRP.sh "-TRPFittingRoom=$PWD/Room" "${args[@]}" "$@" -vulkan -windowed -ResX=1440 -ResY=900 \
   -nosound -nosplash '-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0'
