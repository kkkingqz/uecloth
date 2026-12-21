#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
base="$PWD/Artifacts/BakedWardrobe"
ue="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
export PREV="$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support"
export SF7_PRESET="$PWD/Docs/Reports/BakedWardrobe/SF7_Preset_347/SF7_Anny_S_347.json"
export DENSE="$ue/S"
unset PYTHONPATH HFS DISPLAY WAYLAND_DISPLAY HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
out="$(realpath -e "$1")/body/$2"
here=$PWD/Experiments/VisualWardrobe/Gravity
mkdir -p "$out/icd"
printf '%s\n' libnvidia-opencl.so.1 >"$out/icd/nvidia.icd"
export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
py="$PWD/.venv-anny/bin/python"
libs="$ue/S/libs"

cd "$out"
export SF70="$PWD"
export P0="$out/.." AC="$out/.."
if [[ ${3:-} != resume ]]; then
    PYTHONPATH="$libs" "$py" "$here/../BodyExpansion/gravity.py" prepare "$OLDPWD/Artifacts/VisualWardrobe"
fi
for mode in gravity zero; do
    echo "$2 $mode $(date -u)"
    python3 -u - "$here" "$ue" "$mode" <<'INNER'
from pathlib import Path
import sys
here, ue = map(Path, sys.argv[1:3])
sys.path.insert(0, str(here.parents[1] / 'BakedWardrobe/SideFX/VellumCloth'))
import run
run.root = ue/'B/launcher-16'
run.run_job(sys.argv[3], [here/'solve.py', sys.argv[3]], timeout=0, allow_unattributed=True)
INNER
done
PYTHONPATH="$libs" "$py" "$here/../BodyExpansion/gravity.py" collect
