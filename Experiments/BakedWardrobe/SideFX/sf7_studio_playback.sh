#!/usr/bin/env bash
# Export Studio vertices and solve the skirt against this fixed motion.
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
d="$PWD/Experiments/BakedWardrobe/SideFX"
export sp="$d/StudioPlayback"
export CONTACT="${CONTACT:-$base/2026-12-18_17-25-03Z_SF7_Anny_S_Inertia_Chambers_and_Garment_Retention}"
py="$PWD/.venv-anny/bin/python"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export mp="${MOVING:-$base/2026-12-18_18-26-32Z_SF7_Anny_S_Moving_Chambers_and_Reinforced_Skirt}"
node="${NODE:-$(command -v node || true)}"
if [[ -z "$node" ]]; then
    node=$(find "$HOME/.local/share/flatpak/app" -type f -path '*/cua_node/bin/node' -print -quit)
fi
test -x "$node"
[[ $# -le 1 ]]
preset=$(realpath -e "${1:-$HOME/Downloads/SF7_Anny_S_347.json}")
html=${STUDIO_HTML:-$PREVIOUS_MATERIAL/SF7_Studio.html}
cmp "$html" "$PREVIOUS_MATERIAL/SF7_Studio.html"
cmp "$preset" "$MATERIAL/preset.json"
out=$(trp_result_directory "$base" SF7_Anny_S_347_Studio_Playback)
echo "$out"
cd "$out"
cp "$preset" preset.json
ln -s "$CONTACT/targets.npz" .
sha256sum preset.json targets.npz "$PREVIOUS_MATERIAL/SF7_Studio.html" "$mp"/{direct/trajectory.npz,direct/audit.json,targets.npz} "$CONTACT"/tape/{garment.npz,audit.json} "$AC/S/Reserve.npz" "$DENSE/rig.npz" "$MATERIAL/motion.csv" >inputs.sha256
"$node" "$sp/preview.cjs" "$html" >preview.log 2>&1
mkdir icd
printf '%s\n' libnvidia-opencl.so.1 >icd/nvidia.icd
export OCL_ICD_VENDORS="$PWD/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
g++ -O3 -std=c++17 -shared -fopenmp -fPIC -I"$d/../../../Automation" -I"$d/../../GarmentRelease" \
    "$d/TissueMotion/contact.cpp" -o contact.so >compile.log 2>&1
for run in skirt substeps6;do
    python3 -u "$sp/launch.py" "$run" >"$run-solve.log" 2>&1
    "$py" "$sp/check.py" "$run" >"$run/validation.log" 2>&1
done
# Pick the run with fewer frames showing skin penetration, then fewer intersecting pairs.
STUDIO_GARMENT=$(awk -F, 'FNR>1 && $10>0 {n[FILENAME]++; pairs[FILENAME]+=$10}
END{
 a="skirt/contacts.csv"; b="substeps6/contacts.csv";
 print ((n[b]+0<n[a]+0 || (n[b]+0==n[a]+0 && pairs[b]+0<pairs[a]+0))?"substeps6":"skirt")
}' skirt/contacts.csv substeps6/contacts.csv)
export STUDIO_GARMENT
echo "$STUDIO_GARMENT" >selection.txt
bash "$sp/film.sh"
sha256sum skin_mm.f32 triangles.u32 {skirt,substeps6}/*.{npz,csv} *.csv selection.txt >SHA256SUMS
sha256sum --quiet -c inputs.sha256 SHA256SUMS video.sha256
