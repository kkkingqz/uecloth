#!/usr/bin/env bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../../.."
root=$(realpath -e "$1")
room=$(realpath -e "$2")
test -s "$root/plan.txt"
test ! -e "$root/run.log"
source Automation/ue-env.sh
extra=""
display=(-RenderOffscreen -unattended)
if [[ ${4:-} == shoulder ]]; then display=(-TRPShoulderLab); fi
if [[ ${4:-} == shoulder-check ]]; then display+=(-TRPShoulderLab -TRPShoulderCheck); fi
selection=(-TRPBody=S -TRPGarment=W21_S_base)
if [[ ${3:-} == dressing ]]; then selection=(-TRPDressingCheck); fi
if [[ ${3:-} == motion ]]; then selection=(-TRPDressedMotion); fi
if [[ ${3:-} == serial ]]; then extra=",p.Chaos.DisablePhysicsParallelFor 1,p.Chaos.SingleWorkerPhysics 1,p.Chaos.DisableCollisionParallelFor 1"; fi
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "-TRPFittingRoom=$room" "${selection[@]}" \
    -vulkan -windowed -ForceRes -NoVSync -nosound -nosplash -nop4 -stdout -FullStdOutLogOutput -NoLogTimes \
    '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False' \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0${extra:-}" \
    -TRPFreeStudy "-TRPStudioProfile=$root" "${display[@]}" -NoCrashDialog \
    -ResX=1440 -ResY=900 >"$root/run.log" 2>&1
grep -E 'TRP_RENDER|V07_BEGIN|V07_COMPLETE' "$root/run.log"
grep -q 'TRP_RENDER api=Vulkan .*hardware=1 timestamps=1' "$root/run.log"
if [[ ${4:-} != shoulder ]]; then grep -q V07_COMPLETE "$root/run.log"; fi
