#!/usr/bin/env bash
# Continuous SF7 Vellum clip. Compare fixed and switched damping, then patch joint weights.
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
export PREV="${PREV:-$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support}"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
u="$d/RepeatedMotion"
reuse=
if [[ $# == 2 && $1 == --verify ]];then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
elif [[ $# != 0 ]];then
    echo "usage: $0 [--verify PREVIOUS_RUN]" >&2
    exit 2
fi
out=$(trp_result_directory "$base" SF7_Anny_S_Reversals_and_Joints)
echo "$out"
cd "$out"
sha256sum "$SF70/rig.npz" "$AC/S/Reserve.npz" "$PREV/series.npz" >inputs.sha256
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$u/contacts_by_area.cpp" -o areas.so >compile.log 2>&1
runs=(reference gated knees)
raw=(trajectory.npz audit.json exit.json telemetry.json progress.jsonl drive.npz actual.npz force.vfl)
if [[ -n $reuse ]];then
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for k in "${runs[@]}";do
        mkdir "$k"
        for file in "${raw[@]}";do cp "$reuse/$k/$file" "$k/";done
    done
else
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$u/jobs.py" "${runs[@]}" >solver.log 2>&1
fi
"$py" "$u/evaluate.py" "${runs[@]}" baked >metrics.log 2>&1
"$py" "$u/review.py" >view.log 2>&1
outputs=(inputs.sha256 *.csv SF7_Joints.html baked.npz)
for k in "${runs[@]}";do
    for file in "${raw[@]}";do outputs+=("$k/$file");done
done
sha256sum "${outputs[@]}" >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]];then
    for file in *.csv SF7_Joints.html baked.npz;do cmp "$file" "$reuse/$file";done
fi
