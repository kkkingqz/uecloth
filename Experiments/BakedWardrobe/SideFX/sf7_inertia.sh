#!/usr/bin/env bash
# Compare free oscillation with matched motion and constant gravity throughout each hold.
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
py="$PWD/.venv-anny/bin/python"
b="$d/FreeOscillation"
export PREV="${PREV:-$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support}"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export CTRL="${CTRL:-$base/2026-12-18_04-31-53Z_SF7_Anny_S_Chest_Transfer_Control}"
cases=(pulse_1 pulse_5 pulse_9 pulse_11 slow_1 slow_9 fast_1 fast_2 fast_9)
reuse=
settings=
if [[ $# == 2 && $1 == --verify ]];then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
    if [[ -f "$reuse/settings.json" ]];then settings="$reuse/settings.json";fi
elif [[ $# == 2 && $1 == --settings ]];then
    settings=$(realpath -e "$2")
elif [[ $# != 0 ]];then
    echo "usage: $0 [--verify PREVIOUS_RUN | --settings ONE_CLIP.json]" >&2
    exit 2
fi
if [[ -n $settings ]];then
    trial=$("$py" "$b/settings.py" "$settings")
    cases=("$trial")
fi
fresh=()
for k in "${cases[@]}";do
    if [[ $k != pulse_1 ]];then fresh+=("$k");fi
done
out=$(trp_result_directory "$base" SF7_Anny_S_Free_Oscillation)
echo "$out"
cd "$out"
if [[ -n $settings ]];then cp "$settings" settings.json;fi
sha256sum "$P0/S/stand.npz" "$SF70/rig.npz" "$AC/S/Reserve.npz" "$PREV/series.npz" \
    "$CTRL"/damping_0.01/{trajectory.npz,audit.json,exit.json,telemetry.json} >inputs.sha256
"$py" "$b/excitation.py" >signals.log 2>&1
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$b/locations.cpp" -o contact.so >compile.log 2>&1
if [[ -n $reuse ]];then
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for k in "${fresh[@]}";do
        mkdir "$k"
        cp "$reuse/$k"/{trajectory.npz,field.npy,audit.json,exit.json,telemetry.json,progress.jsonl} "$k/"
    done
elif (( ${#fresh[@]} ));then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$b/batch.py" "${fresh[@]}" >solver.log 2>&1
    unset OCL_ICD_VENDORS
fi
"$py" "$b/metrics.py" "${cases[@]}" >metrics.log 2>&1
"$py" "$b/localize.py" "${cases[@]}" >localize.log 2>&1
"$py" "$b/viewer.py" "${cases[@]}" >viewer.log 2>&1
outputs=(inputs.sha256 *.csv SF7_Inertia.html)
if [[ -n $settings ]];then outputs+=(settings.json);fi
for k in "${fresh[@]}";do
    outputs+=("$k"/{trajectory.npz,field.npy,audit.json,exit.json,telemetry.json,progress.jsonl})
done
sha256sum "${outputs[@]}" >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]];then
    for file in *.csv;do cmp "$file" "$reuse/$file";done
fi
