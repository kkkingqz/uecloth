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
w="$d/TeeLift"
cases=(S_bare B_bare S_grip B_grip S_slick B_slick S_bare_six B_bare_six S_grip_six B_grip_six S_hard B_hard)
out=$(trp_result_directory "$base" SF6_4_Tee_A01_Arms_Up_Pressure_Anny_S_B)
echo "$out"
sha256sum "$p3"/{S,B}/input.npz "$p0"/{S,B}/arms_up.npz "$p0/patterns/G1.npz" \
    "$p1"/soft/{S,B}/{stand,bend}_fixed.npz "$p1"/local42/{S,B}/binding.npz "$p1/soft/shared_rest_m.npy" >"$out/inputs.sha256"
"$t/prepare.sh" "$out" >"$out/compile.log" 2>&1
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$u/skin.cpp" -o "$out/skin.so" >>"$out/compile.log" 2>&1
if [[ $# == 2 && $1 == --verify ]]; then
    src=$(realpath -e "$2")
    for k in "${cases[@]}"; do
        mkdir "$out/$k"
        cp "$src/$k"/{trajectory.npz,audit.json,telemetry.json,exit.json,shell.npz} "$out/$k/"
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
    (cd "$out"; python3 "$w/batch.py" "$p0" "$p3" "${cases[@]}" >batch.log 2>&1)
else
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
export PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
cd "$out"
# Each offline reader writes to one case. Houdini simulations above are strictly serial.
printf '%s\0' "${cases[@]}" | xargs -0 -n 1 -P "${SF64_READERS:-2}" \
    "$py" "$w/measure_lift.py" "$p0" "$p1" "$p3" >analysis.log 2>&1
"$py" "$w/summary.py" "${cases[@]}"
"$py" "$w/contact.py" "$p3" "${cases[@]}"
"$py" "$w/regions.py" "$p0" "$p3" "${cases[@]}"
"$py" "$w/inspect_skin.py" "$p3" "${cases[@]}" >rotations.log
sha256sum *.csv */{frames.csv,trajectory.npz,audit.json,shell.npz,exit.json,telemetry.json} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
if [[ ${SF64_PREVIEW:-1} == 1 ]]; then
    unset PYTHONPATH SHFS OCL_ICD_VENDORS
    b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
    for mode in grip slick grip_six hard; do
        "$b" -b -t 16 --factory-startup --python-exit-code 1 -P "$w/blender.py" -- "$p3" "$mode" front --check >"$mode-front.log" 2>&1
    done
    "$b" -b -t 16 --factory-startup --python-exit-code 1 -P "$w/blender.py" -- "$p3" grip detail >grip-detail.log 2>&1
    if [[ -n ${SF4_BASELINE:-} ]]; then
        for view in front detail; do
            "$b" -b -t 16 --factory-startup --python-exit-code 1 -P "$w/blender.py" -- "$p3" SF4 "$view" --previous "$SF4_BASELINE" >"SF4-$view.log" 2>&1
        done
    fi
    sha256sum *.mp4 >MOVIES.sha256
fi
