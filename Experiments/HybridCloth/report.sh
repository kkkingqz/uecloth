#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/HybridCloth
out=Artifacts/HybridCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_Teagan_stage_three
echo "$out"
mkdir -p "$out"
cp "$p"/{report.sh,report.py,check.py,series.md} "$out/"
.venv-anny/bin/python "$out/report.py" "$1" "$2" "$out" >"$out/report.log" 2>&1
.venv-anny/bin/python "$out/check.py" "$out" >"$out/check.log" 2>&1
"$p/surface.sh" "$2" "$3" "$out" "$1"
.venv-anny/bin/python "$p/cuff.py" "$1" "$out" "$out" "$2"
(cd "$out";sha256sum * >SHA256SUMS)
