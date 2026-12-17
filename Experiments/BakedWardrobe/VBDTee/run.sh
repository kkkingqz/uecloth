#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
p=$(realpath "${1:?P0 directory}")
a=$(realpath "${2:?P1 directory}")
v=$(realpath "${3:?P1.3 directory}")
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_4_Newton_VBD_Tee_A01_B_S_T)
echo "$out"
exec >"$out/run.log" 2>&1
trap 'echo "Failure on line $LINENO" >&2' ERR
h=Experiments/BakedWardrobe/VBDTee
r=Experiments/BakedWardrobe/PPFTee
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
printf '%s\n' "$p" "$a" "$v" > "$out/source.txt"
git rev-parse HEAD > "$out/head"
nvidia-smi --query-gpu=name,driver_version --format=csv >"$out/gpu.csv"
sha256sum "$v"/{B,S,T}/input.npz "$a/soft/shared_rest_m.npy" "$p/patterns/G1.npz" "$p"/{B,S,T}/arms_up.npz >"$out/inputs.sha256"
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$r/check.cpp" -o "$out/check.so"
g++ -O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease Experiments/BakedWardrobe/Slide/points.cpp -o "$out/measure.so"
for k in B S T; do
    mkdir "$out/$k"
    cp "$v/$k/input.npz" "$out/$k/"
done
for case in 240 480 240-local 480-local 480-local-slide; do
    for k in B S T; do
        if [[ "$case" == 480-local-slide && "$k" != S ]]; then continue; fi
        .venv-newton/bin/python -u "$h/solve_vbd.py" "$out" "$case" "$k" >"$out/$case-$k.log" 2>&1
        "$h/check.sh" "$p" "$a" "$out" "$k" "$case"
        .venv-anny/bin/python "$h/depth_vbd.py" "$p" "$a" "$out" "$k" "$case"
    done
done
.venv-anny/bin/python "$h/summary_vbd.py" "$p" "$a" "$out"
(cd "$out" && sha256sum summary/* */?/blender_tee.npz */?/substeps_m.npy >outputs.sha256)
