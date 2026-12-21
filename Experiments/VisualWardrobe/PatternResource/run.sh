#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/VisualWardrobe" V04_1_L_Pattern_Resources_and_Anny_Stand)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
matrix="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
kit="$PWD/Artifacts/VisualWardrobe/2026-12-20_14-34-24Z_Anny_S_B_T_Body_and_Garment_Texture_Transfer_v1/Garments"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONPATH="${PATTERN_LIBS:-$matrix/S/libs}" patt="$PWD/Patterns/Womenswear"
py="$PWD/.venv-anny/bin/python"
baked=Experiments/BakedWardrobe
sha256sum "$here"/*.py "$here/run.sh" "$patt"/garments/{W09,W21,W30,W44,W49}.json \
    "$patt/fabrics.json" "$baked/SideFX/PatternShowcase/patterns.py" \
    "$baked/UEPlayback/Wardrobe/items.json" >"$out/inputs.sha256"
"$py" -c 'import numpy, scipy, shapely, sys; print(sys.version,numpy.__version__,scipy.__version__,shapely.__version__)'
if [[ ${1:-} != --patterns-only ]]; then
    sha256sum "$baked/UEPlayback/Hybrid/gaps.cpp" Experiments/GarmentRelease/contacts.cpp \
        Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} >>"$out/inputs.sha256"
    g++ -shared -std=c++17 -fPIC -O3 -fopenmp -IAutomation -IExperiments/GarmentRelease \
        "$baked/UEPlayback/Hybrid/gaps.cpp" -o "$out/gaps.so"
fi
for name in primary repeat; do
    mkdir "$out/$name"
    (cd "$out/$name"
     time "$py" "$here/resource_pattern.py"
     if [[ ${1:-} != --patterns-only ]]; then
         time "$py" "$here/check.py" . "$matrix" "$kit" "$out/gaps.so"
     fi)
    if [[ $name == primary ]]; then
        (cd "$out/primary"; sha256sum *.csv W*/* >../results.sha256)
        if [[ -f "$out/primary/sources.txt" ]]; then
            while read -r file; do sha256sum "$file"; done <"$out/primary/sources.txt" >"$out/controls.sha256"
        fi
    else
        (cd "$out/repeat"; sha256sum --quiet -c ../results.sha256)
    fi
done
if [[ -f "$out/controls.sha256" ]]; then sha256sum --quiet -c "$out/controls.sha256"; fi
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
