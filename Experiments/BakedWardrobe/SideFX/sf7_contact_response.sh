#!/usr/bin/env bash
# Controlled comparisons against the unmodified 347 trajectory. No viewer or UE package.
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
x="$d/ContactResponse"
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
out=$(trp_result_directory "$base" SF7_Anny_S_Inertia_Chambers_and_Garment_Retention)
echo "$out"
cd "$out"
export SF7_PRESET=$out/preset.json
cp "$MATERIAL/preset.json" .
ln -s "$MATERIAL/targets.npz" .
runs=(split rim splitfront pulse weighted hip smooth waist wide band firm light tape)
for name in strip_fast front_fast; do
    mkdir "$name"
    ln -s "$MATERIAL/$name"/{trajectory.npz,garment.npz,pairs.csv} "$name/"
done
sha256sum preset.json targets.npz "$SF70/rig.npz" "$AC/S/Reserve.npz" "$MATERIAL"/{motion.csv,main/trajectory.npz,main/drive.npz,main/peak_accel.npy,display/main/trajectory.npz} {strip,front}_fast/{trajectory.npz,garment.npz,pairs.csv} >inputs.sha256
if [[ $1 == --solve ]]; then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 -u "$x/jobs.py" inertia "${runs[@]}" >run.log 2>&1
else
    (cd "$reuse" && sha256sum --quiet -c inputs.sha256 captures.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for name in inertia "${runs[@]}"; do
        mkdir "$name"
        for file in "$reuse/$name"/*.{npz,npy,json,jsonl}; do
            if [[ -e $file ]]; then ln -s "$(realpath -e "$file")" "$name/"; fi
        done
    done
fi
sha256sum */*.npz */*.npy >captures.sha256
for src in TissueMotion/contact CompressionSlip/project RepeatedMotion/contacts_by_area ContactResponse/lids; do
    target=${src##*/}
    if [[ $target == contacts_by_area ]]; then target=areas; fi
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
        "$d/$src.cpp" -o "$target.so" >>compile.log 2>&1
done
"$py" "$x/motion.py" >motion.log 2>&1
"$py" "$x/assess.py" strip_fast front_fast "${runs[@]}" >analysis.log 2>&1
"$py" "$d/DenseMaterial/studio_post.py" pulse >>analysis.log 2>&1
MATERIAL="$MATERIAL/display" "$py" "$d/DenseCompression/audit_press.py" display/pulse >>analysis.log 2>&1
"$py" "$x/summary.py"
"$py" "$x/sections.py"
sha256sum sections.svg display/pulse/pairs.csv */*.csv *.csv >SHA256SUMS
sha256sum --quiet -c inputs.sha256 captures.sha256 SHA256SUMS
