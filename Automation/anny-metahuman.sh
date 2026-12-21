#!/usr/bin/env bash
# Usage: anny-metahuman.sh [PROFILE ...]
# Export Anny women (default A-E) for MetaHuman From Custom Mesh, Body Only.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
for p in "$@"; do [[ $p =~ ^[A-E]$ ]] || { echo "Unknown profile $p" >&2; exit 2; }; done
python=${TRP_ANNY_PYTHON:-$PWD/.venv-anny/bin/python}
out=$(trp_result_directory "$PWD/Artifacts/MetaHumanHead" "Anny_Age25_Body_Only_${*:-A_to_E}" | tr ' ' _)
echo "$out"
{
    "$python" --version
    "$python" -m pip freeze >"$out/requirements.txt"
    sha256sum Automation/anny-metahuman.sh Experiments/MetaHumanHead/{export_anny,meshtools}.py Experiments/Anny/women.json
    OPENBLAS_NUM_THREADS=1 "$python" Experiments/MetaHumanHead/export_anny.py "$out" "$@"
    (cd "$out" && sha256sum *.glb *.obj *.npz manifest.json >SHA256SUMS && sha256sum --quiet -c SHA256SUMS)
} >"$out/export.log" 2>&1
