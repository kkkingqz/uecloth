#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# > 1 )); then echo "Usage: $0 [cuff.json]" >&2; exit 2; fi
config=${1:-Experiments/Anny/cuff.json}
python="$PWD/.venv-anny/bin/python"
source Automation/result-directory.sh
size=$("$python" - "$config" <<'PYTHON'
import json, sys
with open(sys.argv[1]) as source:
    config = json.load(source)
print(f"{float(config['rest_perimeter_cm']):g}x{float(config['width_cm']):g}cm")
PYTHON
)
rows=${TRP_ARM_ROWS:-49}
[[ "$rows" == 49 || "$rows" == 97 ]] || exit 2
out=$(trp_result_directory "$PWD/Artifacts/Anny" "Anny_Arm_Cuff_${size}_Rows$rows")
echo "$out"
{
    "$python" --version
    "$python" -m pip check
    "$python" -m pip freeze > "$out/requirements.txt"
    sha256sum Automation/anny-export.py Automation/cuff.py "$config" Experiments/Anny/arm.html Experiments/Anny/Materials/*.png
    cp "$config" "$out/cuff.json"
    "$python" Automation/anny-export.py "$out"
    cd "$out"
    sha256sum arm.html *.npz *.obj cuff.json summary.json > SHA256SUMS
    sha256sum -c SHA256SUMS
    cp "$OLDPWD/Experiments/Anny/Cuff.md" .
    sha256sum arm.html *.obj cuff*.npz cuff.json summary.json Cuff.md > cuff-sums.txt
    "$python" -m zipfile -c Anny-Cuff.zip arm.html *.obj cuff*.npz cuff.json summary.json Cuff.md cuff-sums.txt
    "$python" -m zipfile -t Anny-Cuff.zip
    sha256sum Anny-Cuff.zip > Anny-Cuff.zip.sha256
} 2>&1 | tee "$out/export.log"
