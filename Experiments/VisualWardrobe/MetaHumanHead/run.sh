#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
case "${1:-check}" in
    create|check|rig|textures|export|bind|body|motion) export TRP_HEAD_MODE="${1:-check}" ;;
    *) echo "Использование: $0 [create|check|rig|textures|export|bind|body|motion]" >&2; exit 2 ;;
esac
umask 077
out="$PWD/Artifacts/VisualWardrobe/$(date -u +%Y-%m-%d_%H-%M-%S-%6NZ)_MetaHuman_Mira25_$TRP_HEAD_MODE"
mkdir -p "$out"
echo "$out"
log="$out/editor.log"
script="$PWD/Experiments/VisualWardrobe/MetaHumanHead/head.py"
args=(-run=pythonscript "-script=$script")
if [[ $TRP_HEAD_MODE == rig || $TRP_HEAD_MODE == textures ]]; then
    cp -p Content/TRPGenerated/MetaHuman/MHC_Mira25.uasset "$out/"
    sha256sum "$out/MHC_Mira25.uasset" > "$out/before.sha256"
elif [[ $TRP_HEAD_MODE == bind ]]; then
    cp -p Content/TRPGenerated/MetaHuman/FullRig/MHC_Mira25_Head.uasset "$out/"
fi
if [[ $TRP_HEAD_MODE == body ]]; then
    args=(-game "-TRPMiraBody=$out/body.bin")
elif [[ $TRP_HEAD_MODE == motion ]]; then
    args=(-game "-TRPMiraMotion=$out/motion.csv")
elif [[ $TRP_HEAD_MODE != check ]]; then
    # ExportGeometry и уведомления о получении DNA используют Slate.
    args=("-ExecutePythonScript=$script" -RenderOffscreen)
fi
timeout --kill-after=15s 900s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" "${args[@]}" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" \
    -LocalDataCachePath="$PWD/DerivedDataCache" >"$log" 2>&1
if grep -qE '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then
    echo "Ошибка UE. См. $log" >&2
    exit 1
fi
if [[ $TRP_HEAD_MODE == create ]]; then
    grep -F "TRP_HEAD_SAVED" "$log"
    exec ./Experiments/VisualWardrobe/MetaHumanHead/run.sh check
fi
if [[ $TRP_HEAD_MODE == rig ]]; then
    grep -E 'TRP_FULL_RIG_(SAVED|PRESENT)' "$log"
    ./Experiments/VisualWardrobe/MetaHumanHead/run.sh check | grep -F 'full_rig=True'
    exit 0
fi
case "$TRP_HEAD_MODE" in
    textures) grep -F "TRP_TEXTURES_READY" "$log" ;;
    export) grep -F "TRP_RIG_HEAD_SAVED" "$log" ;;
    bind) grep -F "TRP_RIG_BOUND" "$log" ;;
    body)
        grep -F "TRP_MIRA_BODY_COMPLETE" "$log"
        root=Artifacts/VisualWardrobe
        default_body=$root/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton
        if [[ -f Artifacts/makehuman/body/bodies.csv ]]; then default_body=Artifacts/makehuman/body; fi
        if [[ -f Artifacts/makehuman104/body/bodies.csv ]]; then default_body=Artifacts/makehuman104/body; fi
        body=${TRP_ANNY_BODY:-$default_body}
        catalog=${TRP_WARDROBE_CATALOG:-$root/2026-12-21_07-57-04Z_V09_5_Anny_Wardrobe_Session_Recovery/catalog}
        export OPENBLAS_NUM_THREADS=1
        "${TRP_SKIN_PYTHON:-Artifacts/skin-env/bin/python}" "$(dirname "$script")/body_idle.py" \
            "$out" "$body" "$catalog" >"$out/retarget.log" 2>&1
        mkdir -p Content/TRPGenerated/MetaHuman/Anny
        cp "$out"/Idle_*.bin Content/TRPGenerated/MetaHuman/Anny/
        ;;
    motion) grep -F "TRP_MIRA_MOTION_COMPLETE" "$log" ;;
    check) grep -F "TRP_HEAD_READY" "$log" ;;
esac
