#!/usr/bin/env bash
# Только локальная сборка уже полученной Миры, без сетевых запросов Creator.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
umask 077
lab=Experiments/VisualWardrobe/MetaHumanHead
tools=Experiments/VisualWardrobe/SkinTexture/tools
py=${TRP_SKIN_PYTHON:-Artifacts/skin-env/bin/python}
root=Artifacts/VisualWardrobe
default_body=$root/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton
if [[ -f Artifacts/makehuman/body/bodies.csv ]]; then default_body=Artifacts/makehuman/body; fi
if [[ -f Artifacts/makehuman104/body/bodies.csv ]]; then default_body=Artifacts/makehuman104/body; fi
body=${TRP_ANNY_BODY:-$default_body}
export KIT=${KIT:-$root/2026-12-20_14-34-25Z_Anny_S_B_T_Body_and_Garment_Texture_Transfer_v1/Body}
export OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=${NUMBA_NUM_THREADS:-4}
out=$(realpath "$(trp_result_directory "$root" Anny_Mira_Idle)")
echo "$out"
export TRP_MIRA_DATA="$out"
editor() {
    local log="$1"
    shift
    timeout --kill-after=15s 600s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" "$@" \
        -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
        -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
        '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False' \
        >"$log" 2>&1
    if grep -Eq '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then return 1; fi
}
editor "$out/export.log" -game "-TRPMiraGeometry=$out/head.bin"
grep 'TRP_MIRA_GEOMETRY_COMPLETE' "$out/export.log"
"$py" "$lab/fit_mira.py" "$out" "$body" >"$out/fit.log" 2>&1
"$py" "$lab/skin_maps.py" "$out" >"$out/tone.txt" 2>"$out/maps.log"
"$py" "$tools/bake.py" "$KIT/Meshes/Anny_S.glb" 4096 "$out/bake" >"$out/bake.log" 2>&1
BODY_ONLY=1 TONE_RGB="$(cat "$out/tone.txt")" "$py" "$tools/gen.py" "$out/Anny_Body" "$out/bake" 512 >"$out/skin.log" 2>&1
editor "$out/material.log" -run=pythonscript "-script=$PWD/$lab/skin_material.py"
grep 'TRP_MIRA_MATERIAL_SAVED' "$out/material.log"
cp "$out"/Anny_?.bin Content/TRPGenerated/MetaHuman/Anny/
"$lab/run.sh" body
