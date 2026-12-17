#!/usr/bin/env bash
# SF7.1.1–5. A fresh run or a numerical replay from the original Houdini outputs.
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
export P0="${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}"
export SF70="${SF70:-$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface}"
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/AdaptiveCore"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cases=(S_plate S_roller B_both T_both S_final)
reuse=
if [[ $# == 2 && $1 == --verify ]]; then
    reuse=$(realpath -e "$2")
    (cd "$reuse" && sha256sum --quiet -c SHA256SUMS)
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify PREVIOUS_RUN]" >&2
    exit 2
fi
"$d/sf7_0.sh" --verify "$SF70"
out=$(trp_result_directory "$base" SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T)
echo "$out"
sha256sum "$P0"/{S,B,T}/*.npz "$SF70"/{rig.npz,smooth/stand_core.npz} >"$out/inputs.sha256"
for unit in audit pressure; do
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease \
        "$a/$unit.cpp" -o "$out/$unit.so" >>"$out/compile.log" 2>&1
done
cd "$out"
if [[ -n $reuse ]]; then
    cmp <(cut -c1-64 inputs.sha256) <(cut -c1-64 "$reuse/inputs.sha256")
    for k in S B T; do
        mkdir "$k"
        cp "$reuse/$k"/{Collider,Minimum,Unfiltered,maps}.npz "$k/"
    done
    for k in "${cases[@]}"; do
        mkdir "$k"
        cp "$reuse/$k"/*.{npz,json} "$k/"
    done
else
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    "$HOME/bin/sidefx/hython-trp" "$a/generate.py" S B T >generate.log 2>&1
fi
"$py" "$a/validate.py" S B T >validate.log 2>&1
"$py" "$a/fit.py" S B T >fit.log 2>&1
"$py" "$a/summary.py" >summary.log 2>&1
if [[ -z $reuse ]]; then
    "$HOME/bin/sidefx/hython-trp" "$a/playback.py" S B T >playback.log 2>&1
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$a/press_batch.py" "${cases[@]}" >press.log 2>&1
    unset OCL_ICD_VENDORS
fi
"$py" "$a/contact.py" "${cases[@]}" >contact.log 2>&1
sha256sum inputs.sha256 *.csv ?/*.npz ?/*.csv *_*/*.{npz,json,csv} >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ -n $reuse ]]; then
    for file in *.csv */*.csv; do cmp "$file" "$reuse/$file"; done
fi
if [[ ${SF715_PREVIEW:-1} == 1 ]]; then
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$a/preview.py" >preview.log 2>&1
fi
