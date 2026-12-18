#!/usr/bin/env bash
# Full high-resolution Vellum pass or offline regeneration from a prior capture.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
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
export INERTIA="${INERTIA:-$base/2026-12-18_06-17-37Z_SF7_Anny_S_Free_Oscillation}"
export DENSE="${DENSE:-$base/2026-12-18_13-59-37Z_SF7_Anny_S_137100_Outer_Surface}"
export SF70_BASE=$SF70
h=$d/DenseMaterial
mode=${1:-}
case "$mode" in
    --solve) [[ $# == 1 ]] || exit 2 ;;
    --reuse) [[ $# == 2 ]] || exit 2; reuse=$(realpath -e "$2") ;;
    *) echo "usage: $0 --solve | --reuse PREVIOUS_CAPTURE" >&2; exit 2 ;;
esac
out=$(trp_result_directory "$base" SF7_Anny_S_Dense_Vellum_Material)
echo "$out"
cd "$out"
runs=(main stiff firm compress natural long gated)
sha256sum "$DENSE"/{surface,rig}.npz "$SF70"/rig.npz "$AC/S/Reserve.npz" "$PREV/series.npz" >inputs.sha256
"$py" "$h/prepare.py" >prepare.log 2>&1
export SF70=$DENSE
if [[ $mode == --solve ]]; then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$h/jobs.py" "${runs[@]}" >run.log 2>&1
else
    (cd "$reuse" && sha256sum --quiet -c inputs.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for run in "${runs[@]}"; do
        mkdir "$run"
        for file in trajectory.npz audit.json peak_accel.npy progress.jsonl; do
            ln -s "$(realpath -e "$reuse/$run/$file")" "$run/"
        done
        for file in exit.json telemetry.json monitor_interrupted.txt; do
            if [[ -e $reuse/$run/$file ]];then ln -s "$reuse/$run/$file" "$run/";fi
        done
    done
fi
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
    "$d/RepeatedMotion/contacts_by_area.cpp" -o areas.so >compile.log 2>&1
"$py" "$h/results.py" "${runs[@]}" >results.log 2>&1
"$py" "$h/summary.py" >summary.log 2>&1
"$py" "$h/pack.py" >pack.log 2>&1
sha256sum --quiet -c inputs.sha256
sha256sum SF7_Studio.html measurements_summary.csv targets.npz */{measurements.csv,contacts.csv,trajectory.npz} >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
