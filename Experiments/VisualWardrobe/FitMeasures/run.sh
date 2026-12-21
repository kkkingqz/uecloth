#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root="$PWD/Artifacts/VisualWardrobe"
out=$(trp_result_directory "$root" V04_3_L_Critical_Measures_and_Sparse_States)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
matrix="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
direct=${1:-$root/2026-12-20_15-38-51Z_V04_3_Anny_Mid_Wide_Deep_L_Vellum_Stand}
patterns="$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary"
export PYTHONPATH="$matrix/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_THREAD_LIMIT=2
sf=Experiments/BakedWardrobe/SideFX
py="$PWD/.venv-anny/bin/python"
(cd "$patterns"; sha256sum --quiet -c ../results.sha256)
sha256sum "$here"/{measures.py,compare.py,snapshot.py,series.py,prepare.py,direct.sh,run.sh} \
    "$here/../GarmentTransfer"/{geometry.cpp,transfer.py,study.py,anchors.py,interiors.py} \
    "$here/../ProfileTransfer/locate.cpp" "$here/../Reserve/sections.py" "$here/../PatternResource/fit_inputs.py" \
    "$sf"/{AdaptiveCore/audit.cpp,BodyRig/clearance.cpp,RepeatedMotion/joints.py,PatternShowcase/coupled.py,PatternShowcase/launch.py} \
    Experiments/GarmentRelease/contacts.cpp Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} \
    "$patterns"/../results.sha256 "$patterns/stand.csv" "$patterns"/W*/pattern.{json,npz} \
    "$matrix"/{S,B,T}/rig.npz "$direct"/{Mid,Wide,Deep}/{rig.npz,block0/targets.npz} \
    "$direct"/{Mid,Wide,Deep}/W*.npz >"$out/inputs.sha256"
g++ -std=c++17 -O3 -fPIC -fopenmp -shared -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/../GarmentTransfer/geometry.cpp" -o "$out/geometry.so"
g++ -std=c++17 -O3 -fPIC -fopenmp -shared -IAutomation -IExperiments/GarmentRelease \
    "$here/../ProfileTransfer/locate.cpp" -o "$out/locate.so"
nice -n 8 "$py" "$here/series.py" "$out" "$matrix" "$direct" "$patterns" "$out/geometry.so" "$out/locate.so" "${2:-}"
sha256sum "$direct"/{Mid,Wide,Deep}/block0/W*/{trajectory.npz,exit.json,audit.json} >"$out/captures.sha256"
(cd "$out/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../results.sha256)
(cd "$out"; sha256sum states/*.npz *.csv >states.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
