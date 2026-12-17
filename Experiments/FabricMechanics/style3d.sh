#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
suite=$(realpath "${1:?Usage: style3d.sh /path/to/01.8.0/suite}")
(cd "$suite" && sha256sum --quiet -c SHA256SUMS)
cmp "$suite/index.json" Docs/Reports/FabricMechanics/exchange-index.json
test -f "$suite/runs/flat/manifest.json" || { echo 'Generate the inputs with exchange.sh --archives' >&2; exit 2; }
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_8_1_Style3D_CUDA_Calibration_and_Controls)
echo "$out"
git rev-parse HEAD >"$out/head"
printf '%s\n' "$suite" >"$out/input.txt"
sha256sum "$d"/*style3d*.py "$d"/{style3d.sh,cloth_exchange.py,exchange_cases.py} \
    Docs/Reports/FabricMechanics/{limit,tensile,shear}.csv >"$out/sources.sha256"
nvidia-smi --query-gpu=name,driver_version --format=csv >"$out/gpu.csv"
"$py" -u "$d/style3d_suite.py" "$suite" "$out/main" >"$out/compute.log" 2>&1
"$py" "$d/style3d_checks.py" "$suite" "$out/main" >"$out/checks.log" 2>&1
flatpak run org.blender.Blender -b --factory-startup -t 3 --python-exit-code 1 \
    -P "$PWD/$d/style3d_geometry.py" -- "$suite" "$out/main" >"$out/geometry.log" 2>&1
"$py" "$d/style3d_analysis.py" "$suite" "$out/main" | tee "$out/analysis.log"
"$py" "$d/plot_style3d.py" "$suite" "$out/main"
(cd "$out/main" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
