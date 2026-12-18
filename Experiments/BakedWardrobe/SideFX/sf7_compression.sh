#!/usr/bin/env bash
# Offline Vellum trials, no viewer, UE package or updates to existing captures.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base=$PWD/Artifacts/BakedWardrobe
export P0="${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}"
export AC="${AC:-$base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T}"
export SF70="${DENSE:-$base/2026-12-18_13-59-37Z_SF7_Anny_S_137100_Outer_Surface}"
export MATERIAL="${MATERIAL:-$base/2026-12-18_14-10-21Z_SF7_Anny_S_Dense_Vellum_Material}"
d="$PWD/Experiments/BakedWardrobe/SideFX"
g="$d/DenseCompression"
py="$PWD/.venv-anny/bin/python"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mode=${1:-}
case "$mode" in
    --solve) [[ $# == 1 ]] || exit 2 ;;
    --reuse) [[ $# == 2 ]] || exit 2; reuse=$(realpath -e "$2") ;;
    *) echo "usage: $0 --solve | --reuse PREVIOUS_CAPTURE" >&2; exit 2 ;;
esac
out=$(trp_result_directory "$base" SF7_Anny_S_Dense_Compression)
echo "$out"
cd "$out"
runs=(strip_fast broad_fast front_fast local_fast belt_fast tight_fast fitted_fast capcheck_fast cap_fast single_fast)
sha256sum "$SF70/rig.npz" "$AC/S/Reserve.npz" "$MATERIAL/main/trajectory.npz" >inputs.sha256
if [[ $mode == --solve ]]; then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 -u "$g/jobs.py" "${runs[@]}" >run.log 2>&1
else
    (cd "$reuse" && sha256sum --quiet -c inputs.sha256 && sha256sum --quiet -c captures.sha256)
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for run in "${runs[@]}"; do
        mkdir "$run"
        for file in trajectory.npz garment.npz audit.json progress.jsonl exit.json telemetry.json; do
            ln -s "$(realpath -e "$reuse/$run/$file")" "$run/"
        done
    done
    for check in local_fast capcheck_fast cap_fast single_fast; do
        ln -s "$(realpath -e "$reuse/$check/chamber.npz")" "$check/"
    done
fi
sha256sum */{garment.npz,trajectory.npz} */chamber.npz >captures.sha256
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
    "$d/TissueMotion/contact.cpp" -o contact.so >compile.log 2>&1
g++ -O3 -std=c++17 -shared -fPIC "$d/CompressionSlip/project.cpp" -o project.so >>compile.log 2>&1
"$py" "$g/audit_press.py" "${runs[@]}" >contacts.log 2>&1
"$py" "$g/analyze.py" "${runs[@]}" >analysis.log 2>&1
"$py" "$g/plot.py"
sha256sum overview.csv profiles.svg chamber.csv */belt.csv */{pairs,profiles,shape}.csv >SHA256SUMS
sha256sum --quiet -c inputs.sha256 captures.sha256 SHA256SUMS
