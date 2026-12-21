#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root=$PWD/Artifacts/VisualWardrobe
matrix=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
prev=$root/2026-12-20_15-44-47Z_V04_3_L_Critical_Measures_and_Sparse_States
v03=$root/2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip
py=$PWD/.venv-anny/bin/python
manifest() {
    sha256sum "$here"/*.{sh,py} "$here/../FitMeasures/measures.py" "$here/../MovingContact/slide.py" \
        "$here/../Coverage/bands.py" "$here/../StaticCompression"/{series,geometry}.py \
        "$here/../PatternResource/fit_inputs.py" "$here/../GarmentTransfer"/{transfer,interiors,anchors}.py \
        "$prev"/{inputs,results,states}.sha256 "$prev"/{geometry,locate}.so "$v03"/{inputs.sha256,inspect.so} \
        "$matrix"/{S,B,T}/block{0,1,2}/{clips.json,targets.npz} \
        "$matrix"/{S,B,T}/block{0,1,2}/W*/{measured.csv,exit.json,cloth.npy} \
        "$matrix"/{S,B,T}/{rig,W09,W21,W30,W44,W49}.npz \
        Experiments/BakedWardrobe/SideFX/PatternShowcase/{coupled.py,environment.sh,launch.py} \
        Experiments/BakedWardrobe/SideFX/RepeatedMotion/joints.py \
        Docs/Reports/BakedWardrobe/SF7_Preset_347/SF7_Anny_S_347.json
}
if [[ ${1:-} == manifest ]]; then manifest; exit 0; fi
out=$(trp_result_directory "$root" V04_4_L_Anny_Capacity_Pressure_Release_and_Hold)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
export PYTHONPATH="$out/libs:$matrix/S/libs" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 RAYON_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
"$py" -m pip install --target "$out/libs" --no-deps clarabel==0.11.1 cffi==2.1.1 pycparser==3.12
manifest >"$out/inputs.sha256"
(cd "$prev"; sha256sum --quiet -c states.sha256)
(cd "$prev/primary"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$prev/inputs.sha256" "$v03/inputs.sha256"
if [[ ${1:-} == --vellum ]]; then
    "$here/restart.sh" "$out"
else
    ln -s "$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold/restart" "$out/restart"
fi
grep -qx complete "$out/restart/run.log"
mkdir "$out/repeat"
for d in "$out" "$out/repeat"; do
    "$py" "$here/static_fit.py" "$d/fit"
    "$py" "$here/motion.py" "$d/archive"
    "$py" "$here/support.py" "$d/fit" "$d/support"
    "$py" "$here/local.py" "$d/local"
    "$py" "$here/belt.py" "$d"
done
"$py" "$here/motion.py" "$out/releases" "$out/restart"
"$py" "$here/review.py" "$out" --live
"$py" "$here/verify.py" "$out"
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
