#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
TRP_NATASHA=$(realpath -e "${1:?каталог Наташи}")
export TRP_NATASHA
stage=${2:?export, geometry, grooms, assemble или check}
cd "$here/../../../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
export TRP_MHC_ROOT=/Game/TRPGenerated/MetaHuman/Natasha TRP_MHC_NAME=MHC_Natasha
script=$here/$stage.py
args=()
case $stage in
    export)
        script=$here/../../MetaHumanHead/head.py
        export TRP_HEAD_MODE=export_bound
        marker=TRP_RIG_BOUND ;;
    geometry)
        args=(-game "-TRPMiraGeometry=$TRP_NATASHA/head.bin"
              "-TRPHeadAsset=$TRP_MHC_ROOT/FullRig/MHC_Natasha_Head.MHC_Natasha_Head")
        marker=TRP_MIRA_GEOMETRY_COMPLETE ;;
    grooms) marker=TRP_GROOM_OK ;;
    assemble|check)
        TRP_CHARACTER=$(realpath -e "${3:?результат CharacterGenerator}")
        export TRP_CHARACTER
        marker=TRP_ASSEMBLED
        if [[ $stage == check ]]; then marker=TRP_CHECKED; fi ;;
    *) echo "Неизвестный шаг $stage" >&2; exit 2 ;;
esac
if [[ $stage != geometry ]]; then args=("-ExecutePythonScript=$script" -RenderOffscreen); fi
log=$(trp_result_directory "$TRP_NATASHA" "Natasha_$stage")/editor.log
echo "$log"
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" "${args[@]}" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoAssetRegistryCacheWrite -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" \
    -LocalDataCachePath="$PWD/DerivedDataCache" >"$log" 2>&1
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
grep -F "$marker" "$log"
