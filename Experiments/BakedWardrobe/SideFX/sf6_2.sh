#!/usr/bin/env bash
# SF6.2 is independent of all Anny, Tee-A01 and UE assets.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/HemisphereSlip"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
if [[ ${SF62_PREVIEW:-1} == 1 ]]; then test -x "$b"; fi
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import PIL, numpy'
cases=(none still low normal high dynamic slack tight flex shallow stiff
       yielding strong medium_wrap high_tight gravity gravity_still high_dynamic repeat fine volume
       yield_none yield_weight yield_weight_still yield_repeat yield_fine yield_shallow light light_still)
out=$(trp_result_directory "$base" SF6_2_Vellum_Hemisphere_Stick_Slip)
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
"$py" "$a/metrics.py" "${cases[@]}" >analysis.log 2>&1
"$py" "$a/outcomes.py"
"$py" "$a/profiles.py"
if [[ ${SF62_PREVIEW:-1} == 1 ]]; then
    "$py" "$a/profiles.py" --movie --gravity
    (
        cd "$HOME/bin/sidefx/hfs22.0.508"
        set +u
        source ./houdini_setup_bash -q || exit 1
        hffmpeg -hide_banner -loglevel error -framerate 20 -i "$out/movie/step-%03d.png" \
               -c:v libopenh264 -b:v 6M -pix_fmt yuv420p -y "$out/slip.mp4"
        hffmpeg -hide_banner -loglevel error -framerate 20 -i "$out/weighted/step-%03d.png" \
               -c:v libopenh264 -b:v 6M -pix_fmt yuv420p -y "$out/loaded.mp4"
    ) >movie.log 2>&1
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/blender.py" -- \
        yield_none flex yielding yield_weight >preview.log 2>&1
fi
sha256sum *.csv profile.png */{trajectory.npz,audit.json,exit.json,telemetry.json,frames.csv} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
