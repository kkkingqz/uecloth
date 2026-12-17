#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
out=$(realpath "$1")
suite=$(realpath "$2")
g++ -std=c++17 -O3 -fPIC -shared "$d/ppf_gap.cpp" -o "$out/gap.so"
flatpak run org.blender.Blender -b --factory-startup -t 3 --python-exit-code 1 \
    -P "$PWD/$d/ppf_bvh.py" -- "$out" >"$out/bvh.log" 2>&1
"$py" "$d/ppf_analysis.py" "$out" "$suite" | tee "$out/analysis.log"
"$py" "$d/ppf_frames.py" "$out"
"$py" "$d/ppf_plot.py" "$out"
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
