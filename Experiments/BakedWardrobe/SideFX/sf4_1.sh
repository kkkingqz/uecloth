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
unset DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import torch, numpy'
sf4=${SF4:-"$base/2026-12-17_12-47-32Z_SF4_Vellum_Tee_A01_Anny_S_B"}
diag="$d/TeeTransmission"
cases=(refS refB torso upper lower front sides stiff)
out=$(trp_result_directory "$base" SF4_1_Anny_S_Tee_Tension_Diagnostics)
echo "$out"
sha256sum "$p3"/{S,B}/input.npz "$p0"/{S,B}/arms_up.npz "$p0/patterns/G1.npz" "$p1/soft/shared_rest_m.npy" "$sf4"/baseline/{S,B}/shirt_cm.npy >"$out/inputs.sha256"
"$t/prepare.sh" "$out" >"$out/compile.log" 2>&1
if [[ $# == 2 && $1 == --verify ]]; then
    src=$(realpath -e "$2")
    for k in "${cases[@]}"; do
        mkdir "$out/$k"
        cp "$src/$k"/{shirt_cm.npy,collider_delta_m.npy,audit.json} "$out/$k/"
        if [[ $k == refS || $k == refB ]]; then
            cp "$src/$k"/stress-*.npz "$out/$k/"
        fi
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
    (cd "$out"; python3 "$diag/run.py" "$p0" "$p3" "${cases[@]}" >batch.log 2>&1)
else
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
export PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
cd "$out"
"$py" "$diag/tee_motion.py" "$p0" "$p1" "$p3" "$sf4" "$out" "${cases[@]}" >analysis.log 2>&1
"$py" "$diag/inspect_load.py" "$p0" "$out" refS refB
"$py" "$diag/chart.py" "$p0" "$out"
sha256sum *.csv motion.png */{*.csv,shirt_cm.npy,collider_delta_m.npy,audit.json} ref?/stress-*.npz >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
