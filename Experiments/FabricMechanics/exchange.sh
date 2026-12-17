#!/usr/bin/env bash
# 01.8.0. Only generated inputs by default. Optional read-only archive replay.
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_8_0_ClothSolverExchange)
echo "$out"
d=Experiments/FabricMechanics
py=${TRP_EXCHANGE_PYTHON:-.venv-anny/bin/python}
scene_args=()
test_args=()
for mode in "$@"; do
    case "$mode" in
        --archives) scene_args=(--archives Artifacts/FabricMechanics) ;;
        --arm) test_args=(--arm Artifacts/GarmentArchitecture/2026-12-15_13-11-40Z_Anny_A_Elbow_T2_Smoothing_Neckline_Newton_B03/newton) ;;
        *) echo "Usage: $0 [--archives] [--arm]" >&2; exit 2 ;;
    esac
done
git rev-parse HEAD >"$out/head"
sha256sum "$d"/{*.py,exchange.sh} >"$out/sources.sha256"
"$py" -c 'import sys,numpy;print(sys.version,numpy.__version__)' >"$out/environment.txt"
"$py" "$d/exchange_cases.py" "$out/suite" "${scene_args[@]}" 2>&1 | tee "$out/export.log"
cmp "$out/suite/index.json" Docs/Reports/FabricMechanics/exchange-index.json
"$py" "$d/exchange_checks.py" "$out/suite" "${test_args[@]}" 2>&1 | tee "$out/checks.log"
(cd "$out/suite" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
