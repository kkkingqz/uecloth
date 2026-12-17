#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
export SF70
SF70=$(realpath -e "${SF70:-$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface}")
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/StandingGravity"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cases=(zero medium strong strong_dense strong_dense_vent)
reuse=
if [[ $# == 2 && $1 == --verify ]]; then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify PREVIOUS_RUN]" >&2
    exit 2
fi
"$d/sf7_0.sh" --verify "$SF70"
out=$(trp_result_directory "$base" SF7_1_Anny_S_Standing_Gravity_Pressure)
echo "$out"
sha256sum "$SF70"/{rig.npz,smooth/stand_core.npz,smooth/SMOOTH_SURFACE.bgeo.sc} >"$out/inputs.sha256"
g++ -O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$a/intersections.cpp" -o "$out/checks.so" >"$out/compile.log" 2>&1
cd "$out"
if [[ -n $reuse ]]; then
    # The input set is ordered. Ignore the local archive mount prefix.
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for name in "${cases[@]}"; do
        mkdir "$name"
        cp "$reuse/$name"/{trajectory.npz,audit.json,exit.json,telemetry.json} "$name/"
    done
else
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$a/batch.py" "${cases[@]}" >batch.log 2>&1
fi
unset OCL_ICD_VENDORS
"$py" "$a/measure.py" "${cases[@]}" >analysis.log 2>&1
"$py" "$a/controls.py" >controls.log 2>&1
"$py" "$a/sections.py" --measure >>controls.log 2>&1
sha256sum inputs.sha256 *.csv */{trajectory.npz,audit.json,exit.json,telemetry.json,frames.csv,regions.csv,standing.npz} >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]]; then
    for file in *.csv */*.csv; do cmp "$file" "$reuse/$file"; done
fi
if [[ ${SF71_PREVIEW:-1} == 1 ]]; then
    "$py" "$a/sections.py" >sections.log 2>&1
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/preview.py" >preview.log 2>&1
fi
