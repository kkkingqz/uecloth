#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
if (( $# > 1 )); then echo 'Usage: ./Automation/cuff.sh [anny-directory]' >&2; exit 2; fi
if (( $# )); then
    input=$1
else
    output=$(./Automation/anny.sh)
    input=$(printf "%s\n" "$output" | sed -n '1p')
fi
(cd "$input" && sha256sum --quiet -c SHA256SUMS)
size=$(.venv-anny/bin/python -c 'import json,sys; c=json.load(open(sys.argv[1])); print("%gx%gcm"%(c["rest_perimeter_cm"],c["width_cm"]))' "$input/cuff.json")
rows=$(.venv-anny/bin/python -c 'import json,sys; print(json.load(open(sys.argv[1]))["rows"])' "$input/summary.json")
cycle=${TRP_CUFF_CYCLE_CM:-0}
ramp=${TRP_CUFF_RAMP:-60}
[[ "$cycle" =~ ^[0-9]+([.][0-9]+)?$ && "$ramp" =~ ^[0-9]+$ ]] || exit 2
gap=${TRP_CUFF_GAP_MM:-1}
neighbors=${TRP_CUFF_NEIGHBORS:-4}
volume=${TRP_CUFF_VOLUME:-global}
sigma=${TRP_CUFF_SIGMA_MM:-10}
case "$volume" in
    global) label=Global ;;
    weighted|regional|free) label="${volume^}_Sigma${sigma}mm" ;;
    *) echo "Unknown volume mode: $volume" >&2; exit 2 ;;
esac
[[ "$sigma" =~ ^[0-9]+([.][0-9]+)?$ ]] || exit 2
[[ "$gap" =~ ^[0-9]+([.][0-9]+)?$ && "$neighbors" =~ ^(2|4)$ ]] || exit 2
label="${label}_Rows$rows"
if [[ "$cycle" != 0 ]]; then label="${label}_To${cycle}cm_Ramp$ramp"; fi
out=$(trp_result_directory "$PWD/Artifacts/Cuff" "Chaos_Anny_Cuff_${size}_Gap${gap}mm_N${neighbors}_${label}")
echo "$out"
cp "$input"/*.obj "$input"/{cuff.json,summary.json} "$out/"
{
    git rev-parse HEAD
    git status --short
    cat "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor.version"
    echo
    sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so
    echo "$input"
    echo "contact_gap_mm=$gap excluded_rings=$neighbors"
    echo "skin_rows=$rows cycle_cm=$cycle ramp_steps=$ramp"
    echo "volume_mode=$volume sigma_mm=$sigma"
    (cd "$out" && sha256sum *.obj *.json)
} > "$out/environment.txt"
timeout --kill-after=15s "${TRP_TIMEOUT:-600s}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" \
    "$PWD/TRP.uproject" -game "-TRPCuff=$out" "-TRPCuffGapMm=$gap" "-TRPCuffNeighbors=$neighbors" -nullrhi -nosound -unattended \
    "-TRPCuffRows=$rows" "-TRPCuffCycle=$cycle" "-TRPCuffRamp=$ramp" \
    "-TRPCuffVolume=$volume" "-TRPCuffSigmaMm=$sigma" \
    -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" > "$out/run.log" 2>&1
grep -F "TRP_CUFF_GRID rows=$rows " "$out/run.log"
grep -F 'TRP_CUFF_COMPLETE' "$out/run.log"
grep -F "TRP_CUFF_VOLUME mode=$volume " "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then
    exit 1
fi
test -s "$out/trace.csv"
.venv-anny/bin/python Automation/cuff-report.py "$out"
