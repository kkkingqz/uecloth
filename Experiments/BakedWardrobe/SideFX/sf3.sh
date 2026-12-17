#!/usr/bin/env bash
# SF3. Without --verify, run two Vellum settings twice each on one NVIDIA GPU.
set -euo pipefail
umask 077
ulimit -c 0
src=
if (( $# )); then
    if [[ $# != 2 || $1 != --verify ]]; then
        echo "usage: $0 [--verify SERIES_DIR]" >&2
        exit 2
    fi
    src=$(realpath -e "$2")
fi
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
d="$PWD/Experiments/BakedWardrobe/SideFX"
v="$d/VellumCloth"
py="$PWD/.venv-anny/bin/python"
export BLENDER=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
test -x "$BLENDER"
unset DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
"$py" -c 'import numpy'
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" SF3_Vellum_Cloth_Sphere_60Hz)
echo "$out"
mkdir "$out/series"
cd "$out/series"
if [[ -z "$src" ]]; then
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
    grep -Eq 'OpenCL Device +NVIDIA' "$out/gpu.log"
    grep -Eq 'OpenCL Type +GPU' "$out/gpu.log"
    python3 "$v/run.py" >runner.log 2>&1
else
    printf '%s\n' "$src" >"$out/source.txt"
    for name in soft stiff soft_repeat stiff_repeat; do
        mkdir "$name"
        cp -r "$src/$name"/{bgeo,cloth.abc,reference.npz,settings.json,telemetry.json,progress.jsonl,solve.json,exit.json} "$name/"
    done
fi
"$v/check.sh"
"$py" "$v/metrics.py"
sha256sum */{bgeo/*.bgeo.sc,cloth.abc,cloth.blend,reference.npz,*.json,progress.jsonl} *.json *.csv *.mp4 *.png >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
