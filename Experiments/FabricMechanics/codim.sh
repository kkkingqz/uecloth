#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
suite=$(realpath "${1:?Usage: codim.sh /path/to/01.8.0/suite /path/to/Codim-IPC}")
src=$(realpath "${2:?Missing Codim-IPC source tree}")
(cd "$suite" && sha256sum --quiet -c SHA256SUMS)
cmp "$suite/index.json" Docs/Reports/FabricMechanics/exchange-index.json
test -f "$suite/runs/flat/manifest.json" || { echo 'Use exchange.sh --archives' >&2; exit 2; }
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_8_2_CodimIPC_Shear_Principal_and_Fibers)
echo "$out"
printf '%s\n' "$suite" "$src" >"$out/input.txt"
git rev-parse HEAD >"$out/head"
g++ --version >"$out/compiler.txt"
sha256sum "$d"/{codim*,cloth_exchange.py,style3d_geometry.py} >"$out/sources.sha256"
"$d/codim_build.sh" "$src" "$out" >"$out/build.log" 2>&1
"$py" -u "$d/codim_suite.py" "$suite" "$out" >"$out/compute.log" 2>&1
"$py" -u "$d/codim_held.py" "$suite" "$out" >"$out/held.log" 2>&1
mkdir "$out/relaxation"
ln -s ../held "$out/relaxation/runs"
for folder in "$out" "$out/relaxation"; do
    flatpak run org.blender.Blender -b --factory-startup -t 3 --python-exit-code 1 \
        -P "$PWD/$d/style3d_geometry.py" -- "$suite" "$folder" >"$folder/geometry.log" 2>&1
done
"$py" "$d/codim_analysis.py" "$suite" "$out" | tee "$out/analysis.log"
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
