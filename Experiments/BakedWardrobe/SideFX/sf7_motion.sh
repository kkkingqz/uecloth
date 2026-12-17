#!/usr/bin/env bash
# Rebuild the motion inputs and measurements, or compute a fresh Vellum series.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
repo=$PWD
base=$PWD/Artifacts/BakedWardrobe
export P0="${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}"
export SF70="${SF70:-$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface}"
export SF71="${SF71:-$base/2026-12-17_16-58-20Z_SF7_1_Anny_S_Standing_Gravity_Pressure}"
export AC="${AC:-$base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T}"
d="$PWD/Experiments/BakedWardrobe/SideFX"
m="$d/TissueMotion"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
motion=(series_strong series_zero series_active kneel_active kneel_zero series_follow kneel_follow series_carry kneel_carry series_panel kneel_panel)
support=(kneel_shelf kneel_rail kneel_band)
cases=("${motion[@]}" "${support[@]}")
export MATCHED=kneel_follow
reuse=
if [[ $# == 2 && $1 == --verify ]]; then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify PREVIOUS_RUN]" >&2
    exit 2
fi
out=$(trp_result_directory "$base" SF7_Anny_S_Gravity_Motion_Support)
echo "$out"
cd "$out"
sha256sum "$P0"/S/{arms_up,stand,squat}.npz "$SF70/rig.npz" "$AC/S/Reserve.npz" "$SF71/strong_dense/trajectory.npz" >inputs.sha256
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$m/contact.cpp" -o contact.so >compile.log 2>&1
"$py" "$m/tracks.py" >tracks.log 2>&1
"$py" "$m/quadruped.py" >kneel.log 2>&1
if [[ -n $reuse ]]; then
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for name in series kneel; do cmp "$name.npz" "$reuse/$name.npz"; done
    for k in "${cases[@]}"; do
        mkdir "$k"
        cp "$reuse/$k"/{trajectory.npz,audit.json,exit.json,telemetry.json,progress.jsonl} "$k/"
        if [[ -e "$reuse/$k/tool.npz" ]]; then cp "$reuse/$k/tool.npz" "$k/";fi
    done
else
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$m/batch.py" "${motion[@]}" >motion.log 2>&1
    python3 "$m/batch.py" "${support[@]}" >support.log 2>&1
    unset OCL_ICD_VENDORS
fi
export m py
printf '%s\n' "${cases[@]}" | xargs -n1 -P2 bash -c '
    PYTHONPATH="$m" "$py" -c "from diagnose import run;import sys;run(sys.argv[1])" "$1" >"$1/metrics.log" 2>&1
' measure
"$py" "$m/report.py" "${cases[@]}" >report.log 2>&1
"$py" "$m/paired_motion.py" "${cases[@]}" >compare.log 2>&1
"$py" "$m/replay.py" "${support[@]}" >replay.log 2>&1
sha256sum inputs.sha256 *.csv *.npz {series,kneel}_*/*.{npz,json,jsonl,csv} >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]]; then
    for file in *.csv */*.csv;do cmp "$file" "$reuse/$file";done
fi
if [[ ${SF7_PREVIEW:-1} == 1 ]]; then
    "$py" "$m/chart.py"
    "$py" "$m/view.py" follow follow "${support[@]}" >views.log 2>&1
    "$b" -b -t 8 --factory-startup --python-exit-code 1 -P "$m/encode.py" -- views >encode.log 2>&1
fi
