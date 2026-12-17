#!/usr/bin/env bash
# SF6.3 is independent of all Anny, Tee-A01 and UE assets.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/CompressionSlip"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
if [[ ${SF63_PREVIEW:-1} == 1 ]]; then test -x "$b"; fi
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import PIL, numpy'
cases=(belt wrap front belt_round front_round wrap_round wrap_round_fine wrap_round_ease wrap_round_iterations wrap_round_elastic
       front_round_long_grip_moving front_round_long_slick_moving front_round_long_moving
       front_round_long_moving_damped front_round_long_moving_damped_fast front_round_long_moving_damped_fine)
full=wrap_round_ease
pull=front_round_long_moving_damped
out=$(trp_result_directory "$base" SF6_3_Vellum_Gravity_Compression_Slip)
echo "$out"
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$d/ChestResponse/skin.cpp" -o "$out/skin.so" >"$out/compile.log" 2>&1
g++ -std=c++17 -O3 -shared -fPIC "$a/project.cpp" -o "$out/project.so" >>"$out/compile.log" 2>&1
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
"$py" "$a/check_geometry.py" >geometry-test.log 2>&1
"$py" "$a/analyze.py" "${cases[@]}" >analysis.log 2>&1
if [[ ${SF63_PREVIEW:-1} == 1 ]]; then
    "$py" "$a/profiles.py" "$full" "$pull" --movie
    (
        cd "$HOME/bin/sidefx/hfs22.0.508"
        set +u
        source ./houdini_setup_bash -q || exit 1
        for name in compression motion; do
            hffmpeg -hide_banner -loglevel error -framerate 15 -i "$out/$name/step-%03d.png" \
                    -c:v libopenh264 -b:v 6M -pix_fmt yuv420p -y "$out/$name.mp4"
        done
    ) >movie.log 2>&1
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$d/HemisphereSlip/blender.py" -- \
        belt_round "$full" front_round >preview.log 2>&1
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$d/HemisphereSlip/blender.py" -- \
        front_round_long_slick_moving "$pull" "${pull}_fine" front_round_long_grip_moving >>preview.log 2>&1
else
    "$py" "$a/profiles.py" "$full" "$pull"
fi
sha256sum *.csv traction-*.png strong.png compression.png motion.png belt_round.png "$full.png" front_round.png \
    */{trajectory.npz,audit.json,exit.json,telemetry.json,frames.csv} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
