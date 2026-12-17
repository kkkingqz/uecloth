#!/usr/bin/env bash
# One Tee-A01 and motion on S and B, plus an isolated no-external-friction control on S.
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
unset DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import torch, numpy'
out=$(trp_result_directory "$base" SF4_Vellum_Tee_A01_Anny_S_B)
echo "$out"
sha256sum "$p3"/{S,B}/input.npz "$p0"/{S,B}/arms_up.npz "$p0/patterns/G1.npz" "$p1/soft/shared_rest_m.npy" >"$out/inputs.sha256"
"$t/prepare.sh" "$out" >"$out/compile.log" 2>&1
mkdir "$out"/{baseline,slide}
if [[ $# == 2 && $1 == --verify ]]; then
    src=$(realpath -e "$2")
    for path in baseline/S baseline/B slide/S; do
        mkdir "$out/$path"
        cp "$src/$path"/{tee.abc,shirt_cm.npy,telemetry.json,exit.json,audit.json} "$out/$path/"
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
    (cd "$out/baseline"; python3 "$t/batch.py" "$p0" "$p3" >batch.log 2>&1)
    (cd "$out/slide"; python3 "$t/batch.py" "$p0" "$p3" --slide >batch.log 2>&1)
else
    echo "usage: $0 [--verify ORIGINAL_DIRECTORY]" >&2
    exit 2
fi
unset SHFS HFS OCL_ICD_VENDORS
for path in baseline/S baseline/B slide/S; do
    "$t/check.sh" "$p0" "$p1" "$p3" "$out" "$out/$path" "${path##*/}"
done
PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide" "$py" "$t/report.py" "$p0" "$p1" "$out"
cd "$out/baseline"
"$BLENDER" -b -t 16 --factory-startup --python-exit-code 1 -P "$t/preview.py" -- "$p3" >preview.log 2>&1
cd "$out"
sha256sum */?/{*.json,*.csv,tee.abc,shirt_cm.npy} summary/* baseline/*.{mp4,png} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
