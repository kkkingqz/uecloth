#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
case "${1:-check}" in
    create|check) export TRP_HEAD_MODE="${1:-check}" ;;
    *) echo "Использование: $0 [create|check]" >&2; exit 2 ;;
esac
out="$PWD/Artifacts/VisualWardrobe/$(date -u +%Y-%m-%d_%H-%M-%S-%6NZ)_MetaHuman_Mira25_$TRP_HEAD_MODE"
mkdir -p "$out"
echo "$out"
log="$out/editor.log"
script="$PWD/Experiments/VisualWardrobe/MetaHumanHead/head.py"
args=(-run=pythonscript "-script=$script")
if [[ $TRP_HEAD_MODE == create ]]; then
    # ExportGeometry синхронизирует Content Browser и требует Slate.
    args=("-ExecutePythonScript=$script" -RenderOffscreen)
fi
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" "${args[@]}" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" \
    -LocalDataCachePath="$PWD/DerivedDataCache" >"$log" 2>&1 || { tail -50 "$log"; exit 1; }
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then
    exit 1
fi
if [[ $TRP_HEAD_MODE == create ]]; then
    grep -F "TRP_HEAD_SAVED" "$log"
    exec ./Experiments/VisualWardrobe/MetaHumanHead/run.sh check
fi
grep -F "TRP_HEAD_READY" "$log"
