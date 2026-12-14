#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [[ ${1:-} != G0-05 || $# -gt 3 ]]; then
    echo "Usage: $0 G0-05 [--nullrhi|--window] [config.json]" >&2
    exit 2
fi
if [[ -x "$here/TRP.sh" ]]; then
    mode=${2:---window}
    config=${3:-$here/config.json}
    root=$(dirname "$here")
    command=("$here/TRP.sh")
    binary="$here/TRP/Binaries/Linux/TRP"
else
    mode=${2:---nullrhi}
    root=$(dirname "$here")
    config=${3:-$root/Experiments/G0-05/config.json}
    source "$here/ue-env.sh"
    command=("$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$root/TRP.uproject" -game
        "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
        -NoZenAutoLaunch "-ddc=(Local)" "-LocalDataCachePath=$root/DerivedDataCache")
    binary="$root/Plugins/TRPDrop/Binaries/Linux/libUnrealEditor-TRPDrop.so"
fi
case "$mode" in
    --nullrhi) command+=(-nullrhi) ;;
    --window) command+=(-windowed -ResX=1280 -ResY=720) ;;
    *) echo 'Expected --nullrhi or --window' >&2; exit 2 ;;
esac
stamp=$(date -u +%Y%m%dT%H%M%S%NZ)
source "$here/result-directory.sh"
out=$(trp_result_directory "$root/Artifacts/G0-05" "Chaos_CubeDrop_${mode#--}")
echo "$out"
cp "$config" "$out/config.json"
{
    echo "scenario_id=G0-05 timestamp_utc=$stamp mode=$mode"
    uname -smr
    if [[ -f "$here/build-info.txt" ]]; then
        cat "$here/build-info.txt"
    else
        git -C "$root" rev-parse HEAD
        git -C "$root" status --short
        cat "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor.version"
        echo
    fi
    sha256sum "$out/config.json" "$binary"
} > "$out/environment.txt"
timeout --kill-after=15s "${TRP_TIMEOUT:-180s}" "${command[@]}" \
    -TRPDrop "-TRPOutput=$out" -unattended -nosound -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes > "$out/run.log" 2>&1 || {
        status=$?
        tail -20 "$out/run.log" >&2
        exit "$status"
    }
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then
    exit 1
fi
grep -F 'TRP_DROP_PLUGIN_READY' "$out/run.log"
grep -F 'TRP_DROP_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
test -s "$out/frames.csv"
test -s "$out/metrics.json"
cat "$out/metrics.json"
if [[ -f "$here/drop-report.py" ]] && command -v python3 > /dev/null; then
    python3 "$here/drop-report.py" "$out"
fi
