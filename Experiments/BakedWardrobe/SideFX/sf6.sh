#!/usr/bin/env bash
# SF6 is independent of all Anny, Tee-A01 and UE assets.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/CuffCompression"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
test -x "$b"
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import PIL, numpy'
cases=(volume_low volume_high pressure_low pressure_high otis_low otis_high
       volume_driven pressure_driven pressure_local pressure_damped otis_driven otis_contact otis_inward
       volume_elastic volume_rigid pressure_elastic pressure_rigid pressure_tight pressure_control pressure_soft pressure_locked)
out=$(trp_result_directory "$base" SF6_Cuff_Soft_Cylinder_Vellum_Otis)
echo "$out"
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$d/ChestResponse/skin.cpp" -o "$out/skin.so" >"$out/compile.log" 2>&1
if [[ $# == 2 && $1 == --verify ]]; then
    src=$(realpath -e "$2")
    for k in "${cases[@]}"; do
        mkdir "$out/$k"
        cp "$src/$k"/{trajectory.npz,audit.json,exit.json,telemetry.json} "$out/$k/"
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
    (cd "$out"; python3 "$a/batch.py" "${cases[@]}" >batch.log 2>&1)
else
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
unset HFS SHFS OCL_ICD_VENDORS
cd "$out"
"$py" "$a/measure.py" "${cases[@]}" >analysis.log 2>&1
"$py" "$a/chart.py"
if [[ ${SF6_PREVIEW:-1} == 1 ]]; then
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/blender.py" -- \
         volume_driven pressure_driven pressure_local otis_driven otis_inward >preview.log 2>&1
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/blender.py" -- \
         pressure_locked volume_elastic pressure_elastic pressure_soft >elastic.log 2>&1
fi
sha256sum *.csv compression.png */{trajectory.npz,audit.json,exit.json,telemetry.json,frames.csv} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
