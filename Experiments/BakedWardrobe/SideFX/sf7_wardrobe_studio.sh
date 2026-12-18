#!/usr/bin/env bash
# Fixed Tee-A01 and 800 mm tape skirt. Keep the S controls as an independent capture.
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
export JOINTS="${JOINTS:-$base/2026-12-18_07-11-51Z_SF7_Anny_S_Reversals_and_Joints}"
export PREVIOUS_MATERIAL="${PREVIOUS_MATERIAL:-$base/2026-12-18_14-10-21Z_SF7_Anny_S_Dense_Vellum_Material}"
export j="${PROFILES:-$base/2026-12-18_21-20-25Z_SF7_Anny_B_T_Regional_Tissue}"
export prev="${COUPLED:-$base/2026-12-18_20-29-31Z_SF7_Anny_S_Coupled_Skirt_and_Tee_Lift}"
export SF7_PRESET="$j/reference_347.json"
ui=$d/WardrobeStudio
cw=$d/CoupledWardrobe
case ${1:-} in
    --solve) [[ $# == 1 ]] || exit 2 ;;
    --reuse) [[ $# == 2 ]] || exit 2; reuse=$(realpath -e "$2") ;;
    *) echo "usage: $0 --solve | --reuse PREVIOUS_CAPTURE" >&2; exit 2 ;;
esac
out=$(trp_result_directory "$base" SF7_Studio_One_Size_Tee_and_Skirt_S_B_T)
echo "$out"
cd "$out"
sha256sum "$PREVIOUS_MATERIAL/SF7_Studio.html" "$DENSE/rig.npz" "$AC/S/Reserve.npz" "$SF7_PRESET" \
    "$P0"/{patterns/G1.npz,S/neutral.npz} "$P13"/{B,S,T}/input.npz "$CONTACT"/tape/{garment.npz,audit.json} \
    "$j"/{B,T}/{rig.npz,Reserve.npz,targets.npz,lift_targets.npz,skirt_targets.npz,free/trajectory.npz,free/exit.json,free/audit.json} \
    "$prev"/{targets,lift_targets}.npz "$prev"/{tee,skirt}/{garment.npz,trajectory.npz,exit.json,audit.json} >inputs.sha256
if [[ $1 == --reuse ]];then
    (cd "$reuse" && sha256sum --quiet -c captures.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
else
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
fi
for src in TissueMotion/contact ../Slide/points;do
    file=contact
    if [[ $src == ../Slide/points ]];then file=measure;fi
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
        "$d/$src.cpp" -o "$file.so" >>compile.log 2>&1
done
mkdir pack
"$py" "$ui/assemble.py" --extract
for k in S B T; do
    (
        mkdir "$k"
        cd "$k"
        ln -s ../{contact,measure}.so .
        if [[ $k == S ]];then
            ln -s "$prev"/{tee,skirt,targets.npz,lift_targets.npz} .
        else
            export SF70="$j/$k" AC="$j"
            ln -s "$j/$k/lift_targets.npz" .
            ln -s "$j/$k/skirt_targets.npz" targets.npz
            if [[ $1 == --solve ]];then
                "$py" -u "$cw/prepare.py" >prep.log 2>&1
                "$py" -u "$ui/place_skirt.py" >prep-skirt.log 2>&1
                for item in tee skirt;do
                    python3 -u "$cw/launch.py" "$item" >"$item.log" 2>&1
                done
            else
                ln -s "$reuse/$k"/{tee,skirt,opened.npz,opened_skirt.npy} .
            fi
            "$py" -u "$ui/capture.py" "$k" free >free.log 2>&1
        fi
        for item in tee skirt;do
            "$py" -u "$ui/capture.py" "$k" "$item" >"$item-pack.log" 2>&1
        done
    )
done
sha256sum {B,T}/{opened.npz,opened_skirt.npy,{tee,skirt}/{garment.npz,trajectory.npz,audit.json,exit.json}} >captures.sha256
"$py" "$ui/assemble.py"
"$py" "$ui/verify.py"
sha256sum SF7_Studio.html summary.csv pack/*.{csv,json} >SHA256SUMS
sha256sum --quiet -c inputs.sha256 captures.sha256 SHA256SUMS
