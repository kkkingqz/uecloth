#!/usr/bin/env bash
# Build a self-contained local viewer from the SF7 Vellum trajectories.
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
export JOINTS="${JOINTS:-$base/2026-12-18_07-11-51Z_SF7_Anny_S_Reversals_and_Joints}"
anchors="${ANCHORS:-$base/2026-12-18_13-40-49Z_SF7_Interactive_Body_Sections}"
if [[ $# -gt 1 || ( $# == 1 && $1 != --solve && $1 != --surface ) ]]; then
    echo "usage: $0 [--solve | --surface]" >&2
    exit 2
fi
out=$(trp_result_directory "$base" SF7_Anny_S_Body_Tuning)
echo "$out"
cd "$out"
if [[ ${1:-} == --solve ]]; then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
    (cd "$HOME/bin/sidefx/hfs22.0.508";set +u;source ./houdini_setup_bash -q || exit 1;hgpuinfo -c) >gpu.log 2>&1
    grep -Eq 'OpenCL Type +GPU' gpu.log
    python3 "$d/BodyTuning/solve.py" >solver.log 2>&1
else
    ln -s "$(realpath -e "$anchors/natural")" natural
    ln -s "$(realpath -e "$anchors/long")" long
fi
sha256sum "$SF70/rig.npz" "$AC/S/Reserve.npz" "$PREV/series.npz" \
    "$JOINTS"/{knees,gated}/{trajectory,actual}.npz {natural,long}/{trajectory,actual}.npz >inputs.sha256
"$py" "$d/BodyTuning/scene.py" >pack.log 2>&1
sha256sum --quiet -c inputs.sha256
outputs=(SF7_Studio.html)
if [[ ${1:-} == --surface ]]; then
    sha256sum "$JOINTS/baked.npz" >>inputs.sha256
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
        "$d/RepeatedMotion/contacts_by_area.cpp" -o areas.so >compile.log 2>&1
    "$py" "$d/BodyTuning/surface.py" >surface.log 2>&1
    "$py" "$d/BodyTuning/audit_surface.py" >audit.log 2>&1
    outputs+=(rig.npz surface.npz baked.npz surface_contacts.csv)
fi
sha256sum "${outputs[@]}" >SHA256SUMS
