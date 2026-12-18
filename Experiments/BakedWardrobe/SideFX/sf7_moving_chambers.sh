#!/usr/bin/env bash
# Dynamic SF7 trials. Run from the project root.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base=$PWD/Artifacts/BakedWardrobe
export P0="${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}"
export AC="${AC:-$base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T}"
export DENSE="${DENSE:-$base/2026-12-18_13-59-37Z_SF7_Anny_S_137100_Outer_Surface}"
export SF70=$DENSE
export MATERIAL="${MATERIAL:-$base/2026-12-18_16-39-17Z_SF7_Anny_S_347_Motion_and_Compression}"
export PREVIOUS_MATERIAL="${PREVIOUS_MATERIAL:-$base/2026-12-18_14-10-21Z_SF7_Anny_S_Dense_Vellum_Material}"
export PREV="${PREV:-$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support}"
export INERTIA="${INERTIA:-$base/2026-12-18_06-17-37Z_SF7_Anny_S_Free_Oscillation}"
export JOINTS="${JOINTS:-$base/2026-12-18_07-11-51Z_SF7_Anny_S_Reversals_and_Joints}"
d="$PWD/Experiments/BakedWardrobe/SideFX"
export lab="$d/MovingChambers"
export CONTACT="${CONTACT:-$base/2026-12-18_17-25-03Z_SF7_Anny_S_Inertia_Chambers_and_Garment_Retention}"
export SF70_BASE="${SF70_BASE:-$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface}"
py="$PWD/.venv-anny/bin/python"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
case ${1:-} in
    --solve) [[ $# == 1 ]] || exit 2 ;;
    --reuse) [[ $# == 2 ]] || exit 2; reuse=$(realpath -e "$2") ;;
    *) echo "usage: $0 --solve | --reuse PREVIOUS_CAPTURE" >&2; exit 2 ;;
esac
out=$(trp_result_directory "$base" SF7_Anny_S_Moving_Chambers_and_Reinforced_Skirt)
echo "$out"
cd "$out"
export SF7_PRESET=$out/preset.json
cp "$CONTACT/preset.json" .
sha256sum preset.json "$P0"/S/{walk,squat,arms_up,stand}.npz "$SF70_BASE/rig.npz" "$DENSE"/{rig,surface}.npz "$AC/S/Reserve.npz" \
    "$CONTACT"/{tape/garment.npz,tape/audit.json,targets.npz,strip_fast/trajectory.npz,inertia/trajectory.npz} >inputs.sha256
runs=(body common combined direct)
if [[ $1 == --solve ]];then
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    "$py" "$lab/poses.py" >prepare.log 2>&1
    python3 -u "$lab/run_cases.py" "${runs[@]}" >solve.log 2>&1
else
    (cd "$reuse" && sha256sum --quiet -c inputs.sha256 captures.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    ln -s "$reuse/targets.npz" .
    for name in "${runs[@]}";do
        mkdir "$name"
        for file in "$reuse/$name"/*.{npz,npy,json,jsonl};do
            if [[ -e $file ]];then ln -s "$(realpath -e "$file")" "$name/";fi
        done
    done
fi
sha256sum targets.npz {body,common,combined,direct}/*.{npz,npy,json} >captures.sha256
for src in TissueMotion/contact CompressionSlip/project RepeatedMotion/contacts_by_area ContactResponse/lids;do
    file=${src##*/}
    if [[ $file == contacts_by_area ]]; then file=areas;fi
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
        "$d/$src.cpp" -o "$file.so" >>compile.log 2>&1
done
for name in "${runs[@]}";do
    "$py" -u "$lab/measure_motion.py" "$name" >"$name/metrics.log" 2>&1
done
"$py" "$lab/compare.py"
sha256sum {body,common,combined,direct}/*.csv *.csv >SHA256SUMS
sha256sum --quiet -c inputs.sha256 captures.sha256 SHA256SUMS
if [[ ${SF7_VIDEO:-0} == 1 ]];then bash "$lab/video.sh";fi
