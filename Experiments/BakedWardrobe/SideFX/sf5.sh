#!/usr/bin/env bash
# Compare the SF4 reference, a midpoint mesh and its original-vertex projection.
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
export BLENDER=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
test -x "$BLENDER"
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import torch, numpy'
x="$d/TeeResolution"
sf4=${SF4:-"$base/2026-12-17_12-47-32Z_SF4_Vellum_Tee_A01_Anny_S_B"}
out=$(trp_result_directory "$base" SF5_Anny_S_Vellum_Tee_Resolution)
echo "$out"
sha256sum "$p3/S/input.npz" "$p0/S/arms_up.npz" "$p0/patterns/G1.npz" "$p1/soft/shared_rest_m.npy" >"$out/inputs.sha256"
"$t/prepare.sh" "$out" >"$out/compile.log" 2>&1
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$d/ChestResponse/skin.cpp" -o "$out/skin.so" >>"$out/compile.log" 2>&1
if [[ $# == 2 && $1 == --verify ]]; then
    src=$(realpath -e "$2")
    for path in original dense; do
        mkdir "$out/$path"
        cp "$src/$path"/{tee.abc,shirt_cm.npy,telemetry.json,exit.json,audit.json} "$out/$path/"
    done
    if [[ -f "$src/inputs.sha256" ]]; then
        diff <(cut -d' ' -f1 "$src/inputs.sha256") <(cut -d' ' -f1 "$out/inputs.sha256")
    fi
elif [[ $# == 0 ]]; then
    (cd "$sf4"; grep ' baseline/S/' SHA256SUMS | sha256sum --quiet -c -)
    diff <(grep -E '/S/|patterns|shared_rest' "$sf4/inputs.sha256" | cut -d' ' -f1) <(cut -d' ' -f1 "$out/inputs.sha256")
    mkdir "$out/original"
    cp "$sf4"/baseline/S/{tee.abc,shirt_cm.npy,telemetry.json,exit.json,audit.json} "$out/original/"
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
    (cd "$out"; python3 "$x/batch.py" "$p0" "$p3" >batch.log 2>&1)
else
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
unset SHFS HFS OCL_ICD_VENDORS
"$t/check.sh" "$p0" "$p1" "$p3" "$out" "$out/original" S
"$x/check.sh" "$p0" "$p1" "$p3" "$out"
slide="$PWD/Experiments/BakedWardrobe/Slide"
tee="$PWD/Experiments/BakedWardrobe/Tee"
cd "$out"
PYTHONPATH="$slide:$tee" "$py" "$x/compare.py" "$p0"
"$py" "$x/chart.py"
if [[ ${SF5_PREVIEW:-1} == 1 ]]; then
    "$BLENDER" -b -t 16 --factory-startup --python-exit-code 1 -P "$t/preview.py" -- "$p3" --resolution >preview.log 2>&1
    "$BLENDER" -b -t 16 --factory-startup --python-exit-code 1 -P "$t/preview.py" -- "$p3" --compact >compact.log 2>&1
fi
sha256sum *.csv resolution.png {original,dense}/{tee.abc,telemetry.json,exit.json,audit.json} {original,dense,reduced,retained}/{shirt_cm.npy,blender.csv,frames.csv} retained/{mapping.npz,patterns/G1.npz} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
