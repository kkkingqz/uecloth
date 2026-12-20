#!/usr/bin/env bash
# Standalone offline comparison, always write a new directory.
set -euo pipefail
umask 077
ulimit -c 0
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/VisualWardrobe"
sf=Experiments/BakedWardrobe/SideFX
rigs="$base/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
reserve="$base/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve"
basis="$base/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
control="$base/2026-12-20_13-26-57Z_V03_1_Anny_Static_Compression_and_Volume/primary"
launcher="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/B/launcher-16/hython-trp"
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py="$PWD/.venv-anny/bin/python"
manifest() {
    sha256sum "$here"/*.{py,sh,vfl} "$here/../StaticCompression/"{geometry.py,series.py,inspect.cpp} \
        "$here/../TissueMotion/observations.py" "$launcher" "$sf"/{PatternShowcase/environment.sh,StandingGravity/experiment.py,Exchange/scene.py,hython_probe.py} \
        "$sf"/{AdaptiveCore/audit.cpp,BodyRig/clearance.cpp,DenseMaterial/studio_preset.py,CuffCompression/solve.py,CuffCompression/cylinder.py} \
        Experiments/GarmentRelease/contacts.cpp Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} \
        Docs/Reports/BakedWardrobe/SF7_Preset_347/SF7_Anny_S_347.json "$rigs"/{S,B,T}/rig.npz \
        "$reserve"/{S,B,T}/{controls,Reserve}.npz "$basis"/{S,B,T}/basis.npz "$control"/{S,B,T}/*.npz
}
case ${1:-full} in
    manifest) manifest; exit ;;
    --reuse) saved=$(realpath -e "$2"); (cd "$saved"; sha256sum --quiet -c captures.sha256) ;;
    full) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$base" V03_2_Anny_SOP_Blender_Vellum_Comparison)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
git status -sb >>"$out/base"
manifest >"$out/inputs.sha256"
g++ -std=c++17 -shared -fopenmp -fPIC -O3 -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/../StaticCompression/inspect.cpp" -o "$out/inspect.so"
if [[ -n ${saved:-} ]]; then
    ln -s "$saved/vellum" "$out/vellum"
else
    for b in S B T; do
        mkdir -p "$out/vellum/$b"
        ln -s "$rigs/$b/rig.npz" "$reserve/$b/Reserve.npz" "$basis/$b/basis.npz" "$control/$b/"*.npz "$out/vellum/$b/"
    done
    "$here/solve.sh" "$out/vellum" > "$out/solve.log" 2>&1
fi
(cd "$out"; sha256sum vellum/{S,B,T}/{chest.L,abdomen,glute.L}/{trajectory.npz,audit.json,press.npy} >captures.sha256)
time "$py" "$here/reference.py" "$out" "$control" "$out/inspect.so" "$rigs" "$reserve" "$basis" >"$out/python.log"
time "$py" "$here/spread.py" "$out" >"$out/spread.log"
time "$blender" -b --factory-startup -t 3 -noaudio --python-exit-code 1 -P "$here/blender_keys.py" -- "$out" >"$out/blender.log" 2>&1
(source "$sf/PatternShowcase/environment.sh"
 time "$launcher" "$here/sop.py" "$out") >"$out/sop.log" 2>&1
time "$py" "$here/extract.py" "$out" >"$out/extract.log"
time "$py" "$here/compare.py" "$out" "$out/inspect.so"
(cd "$out"; sha256sum {python,blender,sop,sop_blur,python_blur,whole,crop,restored}/*.npz *.csv >results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
