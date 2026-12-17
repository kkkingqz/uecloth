#!/usr/bin/env bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
suite=$(realpath "${1:?Usage: ppf.sh SUITE NATIVE DRIVER}")
dist=$(realpath "${2:?Missing native 2026-12-16-19-06 x86_64 distribution}")
driver=$(realpath "${3:?Missing instrumented executable from ppf_driver.py}")
(cd "$suite" && sha256sum --quiet -c SHA256SUMS)
cmp "$suite/index.json" Docs/Reports/FabricMechanics/exchange-index.json
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_8_3_ZOZO_PPF_Strips_and_Cuffs)
echo "$out"
git rev-parse HEAD >"$out/head"
printf '%s\n' "$suite" "$dist" "$driver" >"$out/input.txt"
sha256sum "$d"/{ppf*,samples.py,cloth_exchange.py} "$driver" "$dist/bin/libppfbe_cuda.so" \
    "$dist/target/cuda/release/ppf-contact-solver" >"$out/sources.sha256"
nvidia-smi --query-gpu=name,driver_version --format=csv >"$out/gpu.csv"
"$py" "$d/ppf_cases.py" "$suite" "$out"
CARGO_TARGET_DIR="$dist/target/cuda" "$dist/ppf-contact-solver" python \
    "$PWD/$d/ppf_export.py" "$out/cases" "trp_183_$(date -u +%s)_$$" >"$out/export.log" 2>&1
"$py" -u "$d/ppf_run.py" "$out" "$driver" "$dist/target/cuda/release/ppf-contact-solver" >"$out/run.log" 2>&1
"$d/ppf_report.sh" "$out" "$suite"
