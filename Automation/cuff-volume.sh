#!/usr/bin/env bash
# Reuse identical OBJ inputs within each size. Run all trials sequentially.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
if (( $# == 0 )); then
    regular=$(./Automation/anny.sh | sed -n '1p')
    tight=$(./Automation/anny.sh Experiments/Anny/cuff-tight.json | sed -n '1p')
    set -- "$regular" "$tight"
elif (( $# != 2 )); then
    echo "Usage: $0 [anny-30cm anny-27cm]" >&2
    exit 2
fi
.venv-anny/bin/python - "$1" "$2" <<'PY'
import json, sys
from pathlib import Path
regular, tight = map(Path,sys.argv[1:])
for path, rest in [(regular,30),(tight,27)]:
    spec=json.loads((path/"cuff.json").read_text())
    if spec["rest_perimeter_cm"] != rest or spec["width_cm"] != 4:
        raise SystemExit(f"Expected {rest} × 4 cm cuff in {path}")
for name in ["base","slim","muscle","full"]:
    for mesh in ["arm","cuff"]:
        obj=f"{mesh}-{name}.obj"
        if (regular/obj).read_bytes() != (tight/obj).read_bytes():
            raise SystemExit(f"Different starting geometry for {obj}")
PY
export TRP_CUFF_GAP_MM=1 TRP_CUFF_NEIGHBORS=4 TRP_CUFF_SIGMA_MM=10
out=$(trp_result_directory "$PWD/Artifacts/Cuff" "Anny_Volume_30cm_27cm_Gap1mm")
echo "$out"
runs=()
for input in "$@"; do
    for mode in free global weighted regional; do
        log="$out/trial-${#runs[@]}-$mode.log"
        TRP_CUFF_VOLUME=$mode ./Automation/cuff.sh "$input" > "$log" 2>&1 || { tail -20 "$log" >&2; exit 1; }
        run=$(head -n1 "$log")
        runs+=("$run")
        echo "$run" | tee -a "$out/runs.txt"
    done
done
.venv-anny/bin/python Automation/cuff-report.py "${runs[@]}" --output "$out" > "$out/summary.log"
(cd "$out" && sha256sum compare.html comparison.csv > SHA256SUMS)
