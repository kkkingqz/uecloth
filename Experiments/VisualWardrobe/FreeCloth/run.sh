#!/usr/bin/env bash
# V07 research only. Uses the existing UE1 room. No packaging or provider calls.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
root=Artifacts/VisualWardrobe
mat=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
room=$mat/Room
B=Experiments/VisualWardrobe/FreeCloth
O=Docs/Reports/VisualWardrobe/V07
py=.venv-anny/bin/python
export PYTHONPATH="$PWD/$mat/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
batches=(material screen cost serial refine)
inputs() {
    sha256sum "$B"/*.{cpp,py,sh} Source/TRP/Private/FittingRoom/{Surface*,FreeClothStudy.cpp} \
        Source/TRP/{Public/Garment/PatternCloth.h,TRP.Build.cs} Automation/{triangle-pairs.h,triangle-tree.h,shirt-placement.cpp} \
        Experiments/GarmentRelease/contacts.cpp Content/TRPGenerated/M_SF7.uasset \
        "$room"/bodies.txt "$room"/{S,B,T}/wardrobe.txt "$room"/S/{W30,W44}/{sf7.bin,support.bin,color.txt,clips.txt,fabric.txt}
}
outputs() {
    (cd "$1"
     sha256sum input/*/* fixed/{bodies.txt,S/wardrobe.txt,S/*/*} {material,screen,cost,serial,refine,hold}/{plan.txt,*.bin,*.csv} metrics/*.csv >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    archive)
        "$py" "$B/external.py" "$root" "$O" "$2/metrics/external.csv"
        sha256sum "$O"/OpenRouter/2026-12-20_*V07_OpenRouter/{observations.json,SHA256SUMS} \
            "$root"/2026-12-20_09-09-54Z_V07_OpenRouter/0[1-7]/{setup.json,run.log,*.csv} \
            "$root"/2026-12-20_10-05-53Z_V07_OpenRouter/08/{setup.json,run.log,*.csv} >"$2/archive.sha256"
        exit ;;
    run) ;;
    *) exit 2 ;;
esac
o=$(trp_result_directory "$root" V07_Vulkan_W30_W44_Chaos_Density_Colliders_and_Live_Material)
echo "$o"
git rev-parse HEAD >"$o/base"
mkdir "$o/metrics"
inputs >"$o/inputs.sha256"
"$py" "$B/assets.py" "$room" "$o/input" >"$o/assets.log" 2>&1
"$py" "$B/proxies.py" "$room" "$o/input" >"$o/proxies.log" 2>&1
./Automation/build.sh >"$o/build.log" 2>&1
./Automation/smoke.sh >"$o/smoke.log" 2>&1
for batch in "${batches[@]}"; do
    "$py" "$B/plan.py" "$o" "$batch"
    "$B/editor.sh" "$o/$batch" "$room" "$batch"
done
"$py" "$B/hold.py" prepare "$room" "$o"
"$B/editor.sh" "$o/hold" "$o/fixed" serial
g++ -O3 -std=c++17 -fPIC -shared -IExperiments/GarmentRelease -IAutomation "$B/contact.cpp" -o "$o/contact.so" >"$o/contact.log" 2>&1
for batch in "${batches[@]}"; do
    "$py" "$B/review.py" "$room" "$o" "$batch" >"$o/$batch-geometry.log" 2>&1
done
"$py" "$B/material.py" "$room" "$o"
"$py" "$B/hold.py" measure "$room" "$o"
"$py" "$B/profiles.py" "$o"
"$py" "$B/slip.py" "$room" "$o"
"$py" "$B/dense.py" "$room" "$o" >"$o/dense.log" 2>&1
outputs "$o"
