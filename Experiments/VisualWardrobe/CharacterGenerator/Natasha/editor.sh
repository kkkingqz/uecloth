#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
TRP_HEAD_INPUTS=$(realpath -e "${1:?каталог входов головы}")
export TRP_HEAD_INPUTS
stage=${2:?import, export, bind, geometry, grooms, assemble или check}
cd "$here/../../../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
export TRP_MHC_ROOT=${TRP_MHC_ROOT:-/Game/TRPGenerated/MetaHuman/Natasha}
export TRP_MHC_NAME=${TRP_MHC_NAME:-MHC_Natasha}
script=$here/$stage.py
args=()
case $stage in
    import) script=$here/import_character.py; marker=TRP_IMPORT_OK ;;
    bind) script=$here/../../MetaHumanHead/head.py; export TRP_HEAD_MODE=bind; marker=TRP_RIG_BOUND ;;
    export)
        script=$here/../../MetaHumanHead/head.py
        export TRP_HEAD_MODE=export_bound
        marker=TRP_RIG_BOUND ;;
    cards) script=$here/../Blender/cards.py; marker=TRP_CARDS_OK ;;
    reference)
        args=(-game "-TRPMiraGeometry=$TRP_HEAD_INPUTS/reference.bin"
              "-TRPHeadAsset=${TRP_GROOM_SOURCE:?нужна исходная голова привязки}")
        marker=TRP_MIRA_GEOMETRY_COMPLETE ;;
    geometry)
        args=(-game "-TRPMiraGeometry=$TRP_HEAD_INPUTS/head.bin"
              "-TRPHeadAsset=$TRP_MHC_ROOT/FullRig/${TRP_MHC_NAME}_Head.${TRP_MHC_NAME}_Head")
        marker=TRP_MIRA_GEOMETRY_COMPLETE ;;
    grooms) marker=TRP_GROOM_OK ;;
    assemble|check)
        TRP_CHARACTER=$(realpath -e "${3:?результат CharacterGenerator}")
        export TRP_CHARACTER
        marker=TRP_ASSEMBLED
        if [[ $stage == check ]]; then marker=TRP_CHECKED; fi ;;
    *) echo "Неизвестный шаг $stage" >&2; exit 2 ;;
esac
case $stage in
    geometry|reference) ;;
    import) args=(-run=pythonscript "-script=$script") ;;
    *) args=("-ExecutePythonScript=$script" -RenderOffscreen) ;;
esac
log=$(trp_result_directory "$TRP_HEAD_INPUTS" "${TRP_MHC_NAME}_$stage")/editor.log
echo "$log"
timeout --kill-after=15s "${TRP_TIMEOUT:-900s}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" "${args[@]}" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoAssetRegistryCacheWrite -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" \
    -LocalDataCachePath="$PWD/DerivedDataCache" >"$log" 2>&1
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
grep -F "$marker" "$log"
