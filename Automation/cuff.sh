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
gap=${TRP_CUFF_GAP_MM:-1}
neighbors=${TRP_CUFF_NEIGHBORS:-4}
[[ "$gap" =~ ^[0-9]+([.][0-9]+)?$ && "$neighbors" =~ ^(2|4)$ ]] || exit 2
out=$(trp_result_directory "$PWD/Artifacts/Cuff" "Chaos_Anny_Cuff_${size}_Gap${gap}mm_N${neighbors}_Rigid_Soft")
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
    (cd "$out" && sha256sum *.obj *.json)
} > "$out/environment.txt"
timeout --kill-after=15s "${TRP_TIMEOUT:-600s}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" \
    "$PWD/TRP.uproject" -game "-TRPCuff=$out" "-TRPCuffGapMm=$gap" "-TRPCuffNeighbors=$neighbors" -nullrhi -nosound -unattended \
    -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" > "$out/run.log" 2>&1
grep -F 'TRP_CUFF_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then
    exit 1
fi
test -s "$out/trace.csv"
.venv-anny/bin/python Automation/cuff-report.py "$out"
