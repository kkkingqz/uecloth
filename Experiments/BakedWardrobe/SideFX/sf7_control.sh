#!/usr/bin/env bash
# SF7 shoulder transfer and velocity blend. One fresh Vellum process per case.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
repo=$PWD
base=$PWD/Artifacts/BakedWardrobe
export P0="${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}"
export SF70="${SF70:-$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface}"
export AC="${AC:-$base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T}"
d="$PWD/Experiments/BakedWardrobe/SideFX"
m="$d/TissueMotion"
py="$PWD/.venv-anny/bin/python"
a="$d/ChestControl"
export PREV="${PREV:-$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support}"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
arms=(initial_1 shaped_0.6 shaped_1.17 shaped_1.25 ramp_1.49)
pulse=(pulse_0.98 pulse_0 pulse_0.1 damping_0.01)
reuse=
settings=
if [[ $# == 2 && $1 == --verify ]]; then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
elif [[ $# == 2 && $1 == --settings ]]; then
    settings=$(realpath -e "$2")
    trial=$("$py" "$a/preset.py" "$settings")
    arms=()
    pulse=()
    if [[ $trial == shaped_* || $trial == ramp_* ]];then arms=("$trial");else pulse=("$trial");fi
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify PREVIOUS_SUITE | --settings ONE_CLIP.json]" >&2
    exit 2
fi
cases=("${arms[@]}" "${pulse[@]}")
out=$(trp_result_directory "$base" SF7_Anny_S_Chest_Transfer_Control)
echo "$out"
cd "$out"
if [[ -n $settings ]]; then cp "$settings" settings.json;fi
sha256sum "$P0/S/stand.npz" "$SF70/rig.npz" "$AC/S/Reserve.npz" "$PREV/series.npz" \
    "$PREV"/series_follow/{trajectory.npz,audit.json,exit.json,telemetry.json} \
    "$PREV"/series_{follow,active}/metrics.npz >inputs.sha256
"$py" "$a/control.py" >controls.log 2>&1
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$m/contact.cpp" -o contact.so >compile.log 2>&1
if [[ -n $reuse ]];then
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for k in "${cases[@]}";do
        mkdir "$k"
        cp "$reuse/$k"/{trajectory.npz,audit.json,exit.json,telemetry.json,progress.jsonl} "$k/"
    done
else
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$a/batch.py" "${cases[@]}" >solver.log 2>&1
    unset OCL_ICD_VENDORS
fi
if (( ${#arms[@]} ));then
    "$py" "$a/compare_lift.py" "$PREV/series_follow" "${arms[@]}" >compare.log 2>&1
fi
if (( ${#pulse[@]} ));then
    "$py" "$a/oscillation.py" series_follow series_active "${pulse[@]}" >oscillation.log 2>&1
fi
outputs=(inputs.sha256 *.csv)
for k in "${cases[@]}";do outputs+=("$k"/{trajectory.npz,audit.json,exit.json,telemetry.json,progress.jsonl});done
"$py" "$a/preview.py" >preview.log 2>&1
outputs+=(SF7_Chest_Control.html)
if [[ -n $settings ]];then outputs+=(settings.json);fi
sha256sum "${outputs[@]}" >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]]; then
    for file in *.csv;do cmp "$file" "$reuse/$file";done
fi
