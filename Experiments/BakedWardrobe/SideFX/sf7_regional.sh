#!/usr/bin/env bash
# SF7 regional acceleration. Keep the earlier fast squat as a control.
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
z="$d/RegionalInertia"
export PREV="${PREV:-$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support}"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export INERTIA="${INERTIA:-$base/2026-12-18_06-17-37Z_SF7_Anny_S_Free_Oscillation}"
cases=(fast_base fast_global fast_all fast_body side_base side_chest side_body turn_base turn_body)
decay=0
label=SF7_Anny_S_Regional_Inertia
viewer=SF7_Regional.html
parser="$z/regional_settings.py"
if [[ ${1:-} == --decay ]];then
    shift
    decay=1
    label=SF7_Anny_S_Oscillation_Decay
    viewer=SF7_Decay.html
    w="$d/OscillationDecay"
    parser="$w/decay_config.py"
    export REGIONAL="${REGIONAL:-$base/2026-12-18_06-37-00Z_SF7_Anny_S_Regional_Inertia}"
    cases=(side_body side_0 side_0.06 fast_body fast_0 fast_0.06 turn_body turn_0 turn_0.06)
fi
reuse=
settings=
if [[ $# == 2 && $1 == --verify ]];then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
    if [[ -f "$reuse/settings.json" ]];then settings="$reuse/settings.json";fi
elif [[ $# == 2 && $1 == --settings ]];then
    settings=$(realpath -e "$2")
elif [[ $# != 0 ]];then
    echo "usage: $0 [--decay] [--verify PREVIOUS_RUN | --settings ONE_CLIP.json]" >&2
    exit 2
fi
if [[ -n $settings ]];then
    trial=$("$py" "$parser" "$settings")
    cases=("$trial")
fi
fresh=()
for k in "${cases[@]}";do
    if (( decay )) && [[ $k == *_body ]];then continue;fi
    if [[ $k != fast_base && $k != fast_global ]];then fresh+=("$k");fi
done
out=$(trp_result_directory "$base" "$label")
echo "$out"
cd "$out"
if [[ -n $settings ]];then cp "$settings" settings.json;fi
sha256sum "$P0/S/stand.npz" "$SF70/rig.npz" "$AC/S/Reserve.npz" "$PREV/series.npz" >inputs.sha256
if (( decay ));then
    if [[ -z $settings ]];then
        for k in side_body fast_body turn_body;do
            mkdir "$k"
            files=("$REGIONAL/$k"/{trajectory.npz,audit.json,exit.json,telemetry.json,drive.npz,actual.npz})
            sha256sum "${files[@]}" >>inputs.sha256
            cp "${files[@]}" "$k/"
        done
    fi
else
    sha256sum "$INERTIA"/fast_{1,9}/{trajectory.npz,audit.json,exit.json,telemetry.json} "$INERTIA/fast_9/field.npy" >>inputs.sha256
fi
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$b/locations.cpp" -o contact.so >compile.log 2>&1
if [[ -n $reuse ]];then
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for k in "${fresh[@]}";do
        mkdir "$k"
        cp "$reuse/$k"/{trajectory.npz,audit.json,exit.json,telemetry.json,progress.jsonl} "$k/"
        if [[ $k != *_base ]];then cp "$reuse/$k"/{force.vfl,drive.npz,actual.npz} "$k/";fi
    done
elif (( ${#fresh[@]} ));then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    if (( decay ));then
        "$py" "$w/jobs.py" "${fresh[@]}" >solver.log 2>&1
    else
        python3 "$z/batch.py" "${fresh[@]}" >solver.log 2>&1
    fi
    unset OCL_ICD_VENDORS
fi
if (( decay ));then
    "$py" "$w/report.py" "${cases[@]}" >metrics.log 2>&1
else
    "$py" "$z/analysis.py" "${cases[@]}" >metrics.log 2>&1
    "$py" "$z/details.py" "${cases[@]}" >localize.log 2>&1
    "$py" "$z/viewer.py" "${cases[@]}" >viewer.log 2>&1
fi
outputs=(inputs.sha256 *.csv "$viewer")
if [[ -n $settings ]];then outputs+=(settings.json);fi
for k in "${fresh[@]}";do
    outputs+=("$k"/{trajectory.npz,audit.json,exit.json,telemetry.json,progress.jsonl})
    if [[ $k != *_base ]];then outputs+=("$k"/{force.vfl,drive.npz,actual.npz});fi
done
sha256sum "${outputs[@]}" >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]];then
    for file in *.csv;do cmp "$file" "$reuse/$file";done
fi
