#!/usr/bin/env bash
# Anny B and T. Per-body reserve, one pressure constraint, no garments.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base=$PWD/Artifacts/BakedWardrobe
export P0="${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}"
export AC="${AC:-$base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T}"
export DENSE="${DENSE:-$base/2026-12-18_13-59-37Z_SF7_Anny_S_137100_Outer_Surface}"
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
export S_DENSE="$DENSE"
profiles="$d/BodyProfiles"
case ${1:-} in
    --solve) [[ $# == 1 ]] || exit 2 ;;
    --reuse) [[ $# == 2 ]] || exit 2; reuse=$(realpath -e "$2") ;;
    *) echo "usage: $0 --solve | --reuse PREVIOUS_CAPTURE" >&2; exit 2 ;;
esac
out=$(trp_result_directory "$base" SF7_Anny_B_T_Regional_Tissue)
echo "$out"
cd "$out"
sha256sum "$S_DENSE"/{rig,surface}.npz "$CONTACT/preset.json" \
    "$P0"/{B,S,T}/{topology.npz,neutral.npz,profile.json} \
    "$P0"/{B,T}/{stand,walk,wide_step,bend,turn,arms_up,elbow,leg_out,squat,sit,bend_arms}.npz \
    "$CONTACT"/{targets.npz,inertia/trajectory.npz,inertia/audit.json,inertia/drive.npz} "$AC"/{B,S,T}/Reserve.npz >inputs.sha256
cp "$CONTACT/preset.json" reference_347.json
export SF7_PRESET="$out/reference_347.json"
if [[ $1 == --reuse ]];then
    (cd "$reuse" && sha256sum --quiet -c captures.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
else
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
fi
for src in AdaptiveCore/audit BodyProfiles/pairs;do
    file=audit
    if [[ $src == BodyProfiles/pairs ]];then file=areas;fi
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
        "$d/$src.cpp" -o "$file.so" >>compile.log 2>&1
done
"$py" -u "$profiles/build_profiles.py" >profiles.log 2>&1
for k in B T;do
    (
        cd "$k"
        cp "$AC/$k/Reserve.npz" "$P0/$k/profile.json" .
        export SF70="$PWD" AC="$out"
        ln -s ../areas.so .
        "$py" -u "$profiles/poses.py" >prepare.log 2>&1
        "$py" -u "$profiles/poses.py" --wardrobe >wardrobe.log 2>&1
        "$py" -u "$profiles/catalog.py" >catalog.log 2>&1
        if [[ $1 == --solve ]];then
            python3 -u "$profiles/launch.py" >solve.log 2>&1
        else
            "$py" "$profiles/compare.py" "$reuse/$k" >compare.log 2>&1
            ln -s "$reuse/$k/free" .
        fi
        "$py" -u "$profiles/measure_motion.py" >analysis.log 2>&1
        "$py" -u "$profiles/bone_pairs.py" >pairs.log 2>&1
    )
done
sha256sum reference_347.json {B,T}/{profile.json,Reserve.npz,rig.npz,surface.npz,targets.npz,lift_targets.npz,skirt_targets.npz,catalog.npz,free/trajectory.npz,free/drive.npz,free/exit.json,free/audit.json} >captures.sha256
"$py" "$profiles/standing.py" >standing.log 2>&1
sha256sum regions.csv standing.csv {B,T}/{geometry.json,catalog.csv,response.csv,motion.csv,bone_pairs.csv,core_detail.csv} >SHA256SUMS
sha256sum --quiet -c inputs.sha256 captures.sha256 SHA256SUMS
if [[ ${SF7_VIDEO:-0} == 1 ]];then bash "$profiles/render.sh";fi
