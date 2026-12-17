#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
p=$(realpath "${1:?P0 directory}")
a=$(realpath "${2:?P1 directory}")
v=$(realpath "${3:?P1.3 directory}")
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_5_Newton_Style3D_Tee_A01_B_S_T)
echo "$out"
exec >"$out/run.log" 2>&1
trap 'echo "Failure on line $LINENO" >&2' ERR
h=Experiments/BakedWardrobe/Style3DTee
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
for mode in standard shell fineShell firm slide warp shear fine; do
    case "$mode" in
        standard|shell|fineShell) avatars=BST ;;
        *) avatars=S ;;
    esac
    "$h/series.sh" "$p" "$a" "$out" "480-$mode" "$avatars"
done
.venv-anny/bin/python "$h/report.py" "$p" "$a" "$out"
.venv-anny/bin/python "$h/decimate.py" "$p" "$a" "$out"
(cd "$out" && sha256sum summary/* */?/blender_tee.npz */?/substeps_m.npy >outputs.sha256)
