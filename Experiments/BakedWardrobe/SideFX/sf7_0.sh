#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
p0=$(realpath -e "${P0:-$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz}")
exp="$PWD/Experiments/BakedWardrobe"
d="$exp/SideFX"
a="$d/BodyRig"
py="$PWD/.venv-anny/bin/python"
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
if [[ $# == 2 && $1 == --verify ]]; then
    cd "$(realpath -e "$2")"
    sha256sum --quiet -c inputs.sha256
    sha256sum --quiet -c SHA256SUMS
    exit
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify OUTPUT_DIR]" >&2
    exit 2
fi
out=$(trp_result_directory "$base" SF7_0_Anny_S_Full_Body_Inner_Surface)
echo "$out"
sha256sum "$p0"/S/*.npz "$p0/surfaces.csv" >"$out/inputs.sha256"
g++ -O3 -shared -fPIC -std=c++17 -IAutomation -IExperiments/GarmentRelease \
    "$a/clearance.cpp" -o "$out/clearance.so" >"$out/compile.log" 2>&1
cd "$out"
PYTHONPATH="$exp" "$py" "$a/rig.py" "$p0/S" >rig.log 2>&1
PYTHONPATH="$exp" "$py" "$a/replay.py" "$p0/S" >replay.log 2>&1
"$HOME/bin/sidefx/hython-trp" "$a/houdini.py" >houdini.log 2>&1
"$HOME/bin/sidefx/hython-trp" "$a/smooth.py" >smooth.log 2>&1
blender_job() {
    "$b" -b -t 12 --factory-startup --python-exit-code 1 -P "$@"
}
blender_job "$a/check.py" -- "$p0" >check.log 2>&1
blender_job "$a/check.py" -- "$p0" --smooth >check_smooth.log 2>&1
blender_job "$a/preview.py" >preview.log 2>&1
sha256sum ./*.csv ./*.hiplc ./*.npz skin_cm.npy ./*.bgeo.sc smooth/*.{csv,npz,bgeo.sc} SF7_0_Anny_S.{png,mp4} >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
