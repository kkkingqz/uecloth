#!/usr/bin/env bash
# Anny S, paired contact runs on the common SF7 pressure shell.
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
export INERTIA="${INERTIA:-$base/2026-12-18_06-17-37Z_SF7_Anny_S_Free_Oscillation}"
export PREV="${PREV:-$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support}"
d="$PWD/Experiments/BakedWardrobe/SideFX"
export CONTACT="${CONTACT:-$base/2026-12-18_17-25-03Z_SF7_Anny_S_Inertia_Chambers_and_Garment_Retention}"
py="$PWD/.venv-anny/bin/python"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export P13="${P13:-$base/2026-12-17_11-03-23Z_P1_3_ZOZO_PPF_Tee_A01_B_S_T}"
export SF64="${SF64:-$base/2026-12-17_15-46-59Z_SF6_4_Tee_A01_Arms_Up_Pressure_Anny_S_B}"
export mp="${MOVING:-$base/2026-12-18_18-26-32Z_SF7_Anny_S_Moving_Chambers_and_Reinforced_Skirt}"
cw="$d/CoupledWardrobe"
case ${1:-} in
    --solve) [[ $# == 1 ]] || exit 2 ;;
    --reuse) [[ $# == 2 ]] || exit 2; reuse=$(realpath -e "$2") ;;
    *) echo "usage: $0 --solve | --reuse PREVIOUS_CAPTURE" >&2; exit 2 ;;
esac
out=$(trp_result_directory "$base" SF7_Anny_S_Coupled_Skirt_and_Tee_Lift)
echo "$out"
cd "$out"
export SF7_PRESET="$CONTACT/preset.json"
ln -s "$CONTACT/targets.npz" .
sha256sum "$SF7_PRESET" targets.npz "$CONTACT"/{inertia/{trajectory,drive}.npz,tape/garment.npz,tape/audit.json} \
    "$mp/targets.npz" "$SF64/S_grip/trajectory.npz" "$P13/S/input.npz" "$P0"/{S/arms_up,patterns/G1}.npz \
    "$DENSE/rig.npz" "$AC/S/Reserve.npz" >inputs.sha256
for src in TissueMotion/contact RepeatedMotion/contacts_by_area ../Slide/points;do
    file=contact
    if [[ $src == RepeatedMotion/contacts_by_area ]];then file=areas;fi
    if [[ $src == ../Slide/points ]];then file=measure;fi
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
        "$d/$src.cpp" -o "$file.so" >>compile.log 2>&1
done
if [[ $1 == --solve ]];then
    "$py" -u "$cw/prepare.py" >prepare.log 2>&1
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    python3 -u "$cw/launch.py" skirt tee bare >solve.log 2>&1
else
    (cd "$reuse" && sha256sum --quiet -c inputs.sha256 captures.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    ln -s "$reuse"/{lift_targets,opened}.npz .
    for name in skirt tee bare;do
        mkdir "$name"
        ln -s "$reuse/$name"/*.{npz,json} "$name/"
    done
fi
sha256sum lift_targets.npz opened.npz {skirt,tee,bare}/*.{npz,json} >captures.sha256
for name in skirt tee;do
    "$py" -u "$cw/assess_pair.py" "$name" >"$name/analysis.log" 2>&1
    "$py" "$cw/areas.py" "$name" >"$name/areas.log" 2>&1
    "$py" "$cw/sweep.py" "$name" >"$name/sweep.log" 2>&1
    "$py" "$cw/arm_check.py" "$name" "$SF7_PRESET" >"$name/arm_check.log" 2>&1
    if [[ ${SF7_VIDEO:-0} == 1 ]];then bash "$cw/video.sh" "$name";fi
done
"$py" "$cw/stretch.py" >tee/stretch.log 2>&1
sha256sum {skirt,tee}/{frames,phases,sample,areas,arm_check,sweep}.csv tee/stretch.csv >SHA256SUMS
sha256sum --quiet -c inputs.sha256 captures.sha256 SHA256SUMS
