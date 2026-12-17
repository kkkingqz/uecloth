#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
p0=${P0:-"$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"}
p1=${P1:-"$base/2026-12-17_09-48-50Z_P1_Tee_B_S_T_Blender_UE"}
p3=${P13:-"$base/2026-12-17_11-03-23Z_P1_3_ZOZO_PPF_Tee_A01_B_S_T"}
d="$PWD/Experiments/BakedWardrobe/SideFX"
t="$d/VellumTee"
py="$PWD/.venv-anny/bin/python"
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import torch, numpy'
u="$d/ChestResponse"
cases=(hard soft bare volume bare_volume)
out=$(trp_result_directory "$base" SF4_2_Anny_S_Chest_Compliance)
echo "$out"
sha256sum "$p3/S/input.npz" "$p0/S/arms_up.npz" "$p0/patterns/G1.npz" "$p1"/soft/S/{stand,bend}_fixed.npz "$p1/local42/S/binding.npz" >"$out/inputs.sha256"
"$t/prepare.sh" "$out" >"$out/compile.log" 2>&1
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$u/skin.cpp" -o "$out/skin.so" >>"$out/compile.log" 2>&1
if [[ $# == 2 && $1 == --verify ]]; then
    src=$(realpath -e "$2")
    for k in "${cases[@]}"; do
        mkdir "$out/$k"
        cp "$src/$k"/{trajectory.npz,audit.json} "$out/$k/"
    done
elif [[ $# == 0 ]]; then
    root="$HOME/bin/sidefx"
    export SHFS="$root/shfs"
    cmp "$d/hython-trp" "$root/hython-trp"
    mkdir "$out/icd"
    printf '%s\n' libnvidia-opencl.so.1 >"$out/icd/nvidia.icd"
    export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0
    export HOUDINI_OCL_REPORT_BUILD_LOGS=1 HOUDINI_USE_HFS_OCL=0
    (
        cd "$root/hfs22.0.508"
        set +u
        source ./houdini_setup_bash -q || exit 1
        hgpuinfo -c
    ) >"$out/gpu.log" 2>&1
    grep -Eq 'OpenCL Type +GPU' "$out/gpu.log"
    (cd "$out"; python3 "$u/batch.py" "$p0" "$p3" "${cases[@]}" >batch.log 2>&1)
else
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
export PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
cd "$out"
for k in "${cases[@]}"; do
    "$py" "$u/measure_response.py" "$p0" "$p1" "$p3" "$out" "$k" >"$k/analysis.log" 2>&1
done
"$py" "$u/summary.py" "$p0" "$p1" "${cases[@]}"
"$py" "$u/chart.py"
sha256sum *.csv comparison.png */{frames.csv,trajectory.npz,audit.json} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
