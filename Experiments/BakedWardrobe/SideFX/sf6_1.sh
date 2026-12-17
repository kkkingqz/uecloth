#!/usr/bin/env bash
# SF6.1 uses only the Anny S mesh and motion mask from P1.3.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/BandeauPressure"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
if [[ ${SF61_PREVIEW:-1} == 1 ]]; then test -x "$b"; fi
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$py" -c 'import PIL, numpy'
input=${P13:-"$base/2026-12-17_11-03-23Z_P1_3_ZOZO_PPF_Tee_A01_B_S_T"}/S/input.npz
input=$(realpath -e "$input")
cases=(zero bare zoned top_uniform top_zoned top_slide top_grip top_floating
       top_firm_zoned bare_floating top_firm_floating top_firm_thin
       bare_heavy top_firm_heavy top_firm_mass_grip top_firm_mass_weightless
       top_firm_mass_still top_firm_mass_vent firm_mass_bare_vent
       sling_firm_mass_floating sling_firm_mass_grip sling_firm_mass_shallow
       sling_firm_mass_still sling_firm_mass_repeat sling_firm_mass_vent
       sling_firm_mass_grip_still sling_firm_mass_grip_repeat)
pairs=(bare/zero zoned/bare top_zoned/bare top_floating/bare_floating
       top_firm_floating/bare_floating top_firm_heavy/bare_heavy
       top_firm_heavy/top_firm_mass_still top_firm_mass_grip/bare_heavy
       top_firm_heavy/top_firm_mass_weightless top_firm_mass_vent/firm_mass_bare_vent
       sling_firm_mass_floating/bare_heavy sling_firm_mass_grip/bare_heavy
       sling_firm_mass_floating/sling_firm_mass_still sling_firm_mass_repeat/sling_firm_mass_floating
       sling_firm_mass_vent/firm_mass_bare_vent sling_firm_mass_shallow/bare_heavy
       sling_firm_mass_grip/sling_firm_mass_grip_still sling_firm_mass_grip_repeat/sling_firm_mass_grip)
out=$(trp_result_directory "$base" SF6_1_Anny_S_Pressure_Bandeau)
echo "$out"
sha256sum "$input" >"$out/inputs.sha256"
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
    (cd "$out"; python3 "$a/batch.py" "$input" "${cases[@]}" >batch.log 2>&1)
else
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
unset HFS SHFS OCL_ICD_VENDORS
cd "$out"
"$py" "$a/analyze.py" "$input" "${cases[@]}" >analysis.log 2>&1
"$py" "$a/compare.py" "${pairs[@]}"
"$py" "$a/chart.py"
if [[ ${SF61_PREVIEW:-1} == 1 ]]; then
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/blender.py" -- "$input" \
         zoned top_zoned top_firm_heavy sling_firm_mass_floating >preview.log 2>&1
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/blender.py" -- "$input" \
         top_firm_heavy top_firm_mass_grip sling_firm_mass_floating sling_firm_mass_grip >friction.log 2>&1
fi
sha256sum *.csv response.png */{trajectory.npz,audit.json,exit.json,telemetry.json,frames.csv} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS inputs.sha256
